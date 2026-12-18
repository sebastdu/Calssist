"""Trackers: emparelhamento, pedidos assinados e gestão no site.

Rotas do tracker (sem sessão; autenticadas por HMAC, ver app/security/device_auth.py):
    GET  /api/devices/time                 hora do servidor (para acertar o relógio se o NTP falhar)
    POST /api/devices/pair                 emparelhar com o código de 6 dígitos
    POST /api/devices/{device_id}/ping     teste de ponta a ponta de um pedido assinado

Rotas do site (sessão + CSRF):
    GET    /api/trackers                   os meus trackers
    POST   /api/trackers/pairing-code      gerar código de emparelhamento
    PATCH  /api/trackers/{id}              mudar o nome
    DELETE /api/trackers/{id}              revogar (se o perderes)

Os erros do tracker vêm em JSON com um código fixo, para o firmware saber o que fazer:
    {"detail": {"error": "bad_signature", "message": "...", "server_time": 1797206400, "debug": {...}}}
O bloco "debug" (texto canónico que a API calculou, SHA-256 do corpo) só aparece fora de produção.
Em produção, os erros de quem não tem a chave (tracker desconhecido, revogado, assinatura ou headers errados)
são todos "unauthorized", para não dar pistas. O log do servidor guarda sempre o motivo verdadeiro.
"""
from __future__ import annotations

import time
from datetime import timedelta

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import delete, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..config import get_settings
from ..db import get_db
from ..deps import audit, client_ip, csrf, current_user
from ..models import Device, DeviceAuthFailure, DeviceNonce, PairingCode, User, utcnow
from ..schemas import PairIn, PairingCodeOut, PairOut, TrackerOut, TrackerRenameIn
from ..security import device_auth as da
from ..security.sessions import aware
from ..security.tokens import sha256_hex

device_router = APIRouter(prefix="/api/devices", tags=["devices"])
site_router = APIRouter(prefix="/api/trackers", tags=["trackers"])

WINDOW = timedelta(minutes=15)


def _now_unix() -> int:
    return int(time.time())


# ---------- limites e erros ----------

def _failures(db: Session, *, ip: str | None = None, kind: str | None = None) -> int:
    q = select(func.count()).select_from(DeviceAuthFailure).where(DeviceAuthFailure.at > utcnow() - WINDOW)
    if ip is not None:
        q = q.where(DeviceAuthFailure.ip == ip)
    if kind is not None:
        q = q.where(DeviceAuthFailure.kind == kind)
    return db.scalar(q) or 0


def _check_not_blocked(db: Session, ip: str) -> None:
    if _failures(db, ip=ip) >= get_settings().device_max_failures_per_ip:
        raise HTTPException(429, {"error": "too_many_failures", "message": "Demasiadas falhas deste IP. Espera 15 minutos.",
                                  "server_time": _now_unix()})


# erros que só alguém sem a chave pode ver: em produção ficam todos "unauthorized".
# bad_timestamp e replayed_nonce ficam como estão: só aparecem com a assinatura certa (ou seja, ao próprio
# tracker), e o firmware precisa do bad_timestamp para acertar o relógio sozinho.
_HIDDEN_IN_PRODUCTION = {"missing_headers", "bad_headers", "device_mismatch", "unknown_device", "bad_signature"}


def _fail(db: Session, ip: str, kind: str | None, status: int, error: str, message: str, debug: dict | None = None) -> HTTPException:
    """Regista a falha (se kind) e devolve a exceção para fazer raise."""
    if kind:
        db.add(DeviceAuthFailure(kind=kind, ip=ip))
        db.execute(delete(DeviceAuthFailure).where(DeviceAuthFailure.at < utcnow() - timedelta(days=1)))
        db.commit()
    da.log.info("device auth falhou: %s ip=%s", error, ip)   # o log do servidor fica sempre com o motivo verdadeiro
    production = get_settings().production
    if production and error in _HIDDEN_IN_PRODUCTION:
        # em produção, quem não tem a chave recebe sempre a mesma resposta:
        # não fica a saber se o tracker existe, se foi revogado ou se a assinatura é que está errada
        error, message = "unauthorized", "Pedido não autorizado."
    detail: dict = {"error": error, "message": message, "server_time": _now_unix()}
    if debug and not production:
        detail["debug"] = debug
    return HTTPException(status, detail)


# ---------- dependência: pedido assinado ----------

async def signed_device(request: Request, db: Session = Depends(get_db)) -> Device:
    s = get_settings()
    ip = client_ip(request)
    _check_not_blocked(db, ip)

    h = request.headers
    device_id, ts, nonce, sig = h.get("x-device-id"), h.get("x-timestamp"), h.get("x-nonce"), h.get("x-signature")
    missing = [n for n, v in (("X-Device-Id", device_id), ("X-Timestamp", ts), ("X-Nonce", nonce), ("X-Signature", sig)) if not v]
    if missing:
        raise _fail(db, ip, "sig", 401, "missing_headers", "Faltam headers: " + ", ".join(missing))
    assert device_id and ts and nonce and sig
    if not da.DEVICE_ID_RE.match(device_id) or not ts.isdigit() or not da.NONCE_RE.match(nonce) or not da.SIG_RE.match(sig.lower()):
        raise _fail(db, ip, "sig", 401, "bad_headers", "Formato inválido num dos headers X-Device-Id / X-Timestamp / X-Nonce / X-Signature.",
                    {"device_id": device_id, "timestamp": ts, "nonce": nonce, "signature": sig})

    path_id = request.path_params.get("device_id")
    if path_id is not None and path_id != device_id:
        raise _fail(db, ip, "sig", 401, "device_mismatch", "O id no caminho não é igual ao X-Device-Id.")

    dev = db.get(Device, device_id)
    if dev is None or dev.revoked_at is not None:
        raise _fail(db, ip, "sig", 401, "unknown_device", "Tracker desconhecido ou revogado. Emparelha outra vez.",
                    {"reason": "revogado" if dev else "não existe"})

    body = await request.body()
    path = request.url.path + (f"?{request.url.query}" if request.url.query else "")
    body_hash = da.body_sha256(body)
    canonical = da.canonical_string(request.method, path, device_id, ts, nonce, body_hash)
    if not da.signature_ok(da.decrypt_key(dev.id, dev.key_enc), canonical, sig):
        raise _fail(db, ip, "sig", 401, "bad_signature", "Assinatura não bate certo.",
                    {"canonical": canonical, "body_sha256": body_hash, "body_len": len(body)})

    # a assinatura está certa: a partir daqui os erros não contam para o bloqueio por IP
    skew = int(ts) - _now_unix()
    if abs(skew) > s.device_clock_skew_s:
        raise _fail(db, ip, None, 401, "bad_timestamp",
                    f"Relógio do tracker desfasado {skew:+d} s (máximo ±{s.device_clock_skew_s} s). Acerta a hora (NTP ou GET /api/devices/time).",
                    {"skew_s": skew})

    db.add(DeviceNonce(device_id=device_id, nonce=nonce))
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise _fail(db, ip, None, 401, "replayed_nonce", "Este X-Nonce já foi usado. Gera um novo em cada pedido.") from None
    # limpeza: nonces mais velhos do que a janela do timestamp (x2) já não são precisos
    db.execute(delete(DeviceNonce).where(DeviceNonce.at < utcnow() - timedelta(seconds=2 * s.device_clock_skew_s)))

    dev.last_seen_at = utcnow()
    dev.last_ip = ip
    db.commit()
    return dev


# ---------- rotas do tracker ----------

@device_router.get("/time")
def server_time() -> dict[str, int]:
    return {"unix": _now_unix()}


@device_router.post("/pair", response_model=PairOut, status_code=201)
def pair(body: PairIn, request: Request, db: Session = Depends(get_db)) -> PairOut:
    s = get_settings()
    ip = client_ip(request)
    _check_not_blocked(db, ip)
    if _failures(db, kind="pair") >= s.pairing_max_failures_global:
        raise HTTPException(429, {"error": "pairing_suspended", "message": "Emparelhamento suspenso por uns minutos (demasiadas tentativas).",
                                  "server_time": _now_unix()})

    now = utcnow()
    pc = next(
        (p for p in db.scalars(select(PairingCode).where(PairingCode.code_hash == sha256_hex(body.code), PairingCode.used_at.is_(None))).all()
         if aware(p.expires_at) > now),
        None,
    )
    if pc is None:
        raise _fail(db, ip, "pair", 401, "bad_code", "Código errado, expirado ou já usado. Gera outro no site.")
    owner = db.get(User, pc.user_id)
    if owner is None or not owner.is_active:
        raise _fail(db, ip, "pair", 401, "bad_code", "Código errado, expirado ou já usado. Gera outro no site.")

    device_id = da.new_device_id()
    while db.get(Device, device_id) is not None:
        device_id = da.new_device_id()
    n = db.scalar(select(func.count()).select_from(Device).where(Device.user_id == owner.id)) or 0
    dev = Device(
        id=device_id, user_id=owner.id, name=f"Tracker {n + 1}", hw=body.hw, fw=body.fw,
        key_enc=da.encrypt_key(device_id, bytes.fromhex(body.key)), paired_at=now, last_seen_at=now, last_ip=ip,
    )
    db.add(dev)
    pc.used_at = now
    pc.device_id = device_id
    audit(db, "device_paired", user_id=owner.id, ip=ip, detail=f"{device_id} hw={body.hw} fw={body.fw}")
    db.commit()
    return PairOut(device_id=device_id, name=dev.name, server_time=_now_unix())


@device_router.post("/{device_id}/ping")
async def ping(request: Request, dev: Device = Depends(signed_device)) -> dict:
    body = await request.body()
    return {"ok": True, "device_id": dev.id, "name": dev.name, "server_time": _now_unix(),
            "body_len": len(body), "body_sha256": da.body_sha256(body)}


# ---------- rotas do site ----------

def _tracker_out(d: Device) -> TrackerOut:
    return TrackerOut(id=d.id, name=d.name, hw=d.hw, fw=d.fw, paired_at=aware(d.paired_at),
                      last_seen_at=aware(d.last_seen_at) if d.last_seen_at else None, revoked=d.revoked_at is not None)


def _own_device(db: Session, user: User, device_id: str) -> Device:
    d = db.get(Device, device_id)
    if d is None or d.user_id != user.id:
        raise HTTPException(404, "Tracker não encontrado.")
    return d


def create_pairing_code(db: Session, user: User) -> tuple[str, PairingCode]:
    """Gera um código novo e invalida os que o utilizador ainda tinha por usar."""
    now = utcnow()
    for old in db.scalars(select(PairingCode).where(PairingCode.user_id == user.id, PairingCode.used_at.is_(None))).all():
        if aware(old.expires_at) > now:
            old.expires_at = now
    active = {p.code_hash for p in db.scalars(select(PairingCode).where(PairingCode.used_at.is_(None))).all() if aware(p.expires_at) > now}
    code = da.new_pairing_code()
    while sha256_hex(code) in active:
        code = da.new_pairing_code()
    pc = PairingCode(code_hash=sha256_hex(code), user_id=user.id, created_at=now,
                     expires_at=now + timedelta(minutes=get_settings().pairing_code_minutes))
    db.add(pc)
    db.flush()
    return code, pc


@site_router.get("", response_model=list[TrackerOut])
def list_trackers(user: User = Depends(current_user), db: Session = Depends(get_db)) -> list[TrackerOut]:
    rows = db.scalars(select(Device).where(Device.user_id == user.id).order_by(Device.paired_at)).all()
    return [_tracker_out(d) for d in rows]


@site_router.post("/pairing-code", response_model=PairingCodeOut, status_code=201, dependencies=[Depends(csrf)])
def new_pairing_code(request: Request, user: User = Depends(current_user), db: Session = Depends(get_db)) -> PairingCodeOut:
    code, pc = create_pairing_code(db, user)
    audit(db, "pairing_code_created", user_id=user.id, ip=client_ip(request))
    db.commit()
    return PairingCodeOut(code=code, expires_at=aware(pc.expires_at))


@site_router.patch("/{device_id}", response_model=TrackerOut, dependencies=[Depends(csrf)])
def rename_tracker(device_id: str, body: TrackerRenameIn, user: User = Depends(current_user), db: Session = Depends(get_db)) -> TrackerOut:
    d = _own_device(db, user, device_id)
    d.name = " ".join(body.name.split())
    db.commit()
    return _tracker_out(d)


@site_router.delete("/{device_id}", status_code=204, dependencies=[Depends(csrf)])
def revoke_tracker(device_id: str, request: Request, user: User = Depends(current_user), db: Session = Depends(get_db)) -> None:
    d = _own_device(db, user, device_id)
    if d.revoked_at is None:
        d.revoked_at = utcnow()
        audit(db, "device_revoked", user_id=user.id, ip=client_ip(request), detail=d.id)
        db.commit()
