"""Upload dos treinos pelo tracker: retomável, sem duplicados nem buracos (ideia do protocolo tus).

Todas as rotas do tracker são assinadas (HMAC, ver devices.signed_device):

    POST /api/devices/{id}/sessions/{n}                 cria a sessão com o meta.json (repetir não duplica)
    HEAD /api/devices/{id}/sessions/{n}/files/{nome}    quantos bytes já chegaram (header X-Offset)
    PUT  /api/devices/{id}/sessions/{n}/files/{nome}    um bloco (header X-Offset = onde começa); responde o novo X-Offset
    POST /api/devices/{id}/sessions/{n}/complete        tamanho + SHA-256 de cada ficheiro; fecha a sessão

Regras:
- Um PUT só é aceite se o X-Offset for igual ao que a API já tem. Senão: 409 com o X-Offset certo,
  e o tracker continua dali (bloco repetido porque a resposta se perdeu, ou desfasado). Nunca há
  dados duplicados nem buracos.
- O "complete" só fecha se o tamanho e o SHA-256 baterem certo. Se não baterem (ficheiro estragado),
  a API apaga esses ficheiros e responde 409 "mismatch": o tracker volta a enviá-los do início.
- Só se aceitam os ficheiros gps.csv e imu.csv (nomes fixos: nada de caminhos vindos de fora).

Rota do site (sessão):
    GET  /api/trainings                                 os meus treinos (sem as partes juntadas; ?all=true mostra-as)
    GET/PATCH /api/trainings/{id}                       detalhe; nome e peladinha
    POST /api/trainings/{id}/split | /join              separar uma parte juntada / voltar a juntar
"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Path as PathParam, Request, Response
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..config import get_settings
from ..db import get_db
from ..deps import DbId, csrf, current_user
from ..models import Device, Training, TrainingMetrics, User, utcnow
from ..schemas import CompleteIn, TrainingOut, TrainingPatchIn
from ..security.sessions import aware
from .devices import signed_device

router = APIRouter(prefix="/api/devices", tags=["uploads"])
site_router = APIRouter(prefix="/api/trainings", tags=["trainings"])

FILES = ("gps.csv", "imu.csv")
CHUNK_MAX = 32 * 1024                 # um bloco (o pedido inteiro tem o limite de 40 KB)
SESSION_MAX = 10 * 1024 * 1024        # um treino de 2 h tem ~2,5 MB
META_MAX = 4 * 1024

SessionNo = Annotated[int, PathParam(ge=1, le=999_999)]


def sessions_root() -> Path:
    return get_settings().data_dir / "sessions"


def user_sessions_dir(user_id: int) -> Path:
    return sessions_root() / str(user_id)


def _dir(t: Training) -> Path:
    return user_sessions_dir(t.user_id) / t.device_id / f"{t.number:06d}"


def _size(p: Path) -> int:
    try:
        return p.stat().st_size
    except FileNotFoundError:
        return 0


def _err(status: int, error: str, message: str, **extra) -> HTTPException:  # noqa: ANN003
    return HTTPException(status, {"error": error, "message": message, **extra})


def _training(db: Session, dev: Device, number: int) -> Training:
    t = db.scalar(select(Training).where(Training.device_id == dev.id, Training.number == number))
    if t is None:
        raise _err(404, "unknown_session", "Esta sessão ainda não foi criada (falta o POST da sessão).")
    return t


def _file(name: str) -> str:
    if name not in FILES:
        raise _err(404, "unknown_file", f"Só se aceitam {', '.join(FILES)}.")
    return name


def _offsets(t: Training) -> dict[str, int]:
    d = _dir(t)
    return {f: _size(d / f) for f in FILES}


def _sha256(p: Path) -> str:
    h = hashlib.sha256()
    if p.exists():
        with p.open("rb") as f:
            for chunk in iter(lambda: f.read(65536), b""):
                h.update(chunk)
    return h.hexdigest()


# ---------- tracker ----------

@router.post("/{device_id}/sessions/{number}")
async def create_session(number: SessionNo, request: Request, response: Response,
                         dev: Device = Depends(signed_device), db: Session = Depends(get_db)) -> dict:
    body = await request.body()
    if len(body) > META_MAX:
        raise _err(413, "meta_too_large", "O meta.json é demasiado grande.")
    try:
        meta = json.loads(body or b"{}")
    except ValueError:
        raise _err(422, "bad_meta", "O meta.json não é JSON válido.") from None
    if not isinstance(meta, dict):
        raise _err(422, "bad_meta", "O meta.json tem de ser um objeto JSON.")
    if "session" in meta and meta["session"] != number:
        raise _err(422, "bad_meta", "O número da sessão no meta.json não é igual ao do caminho.")

    t = db.scalar(select(Training).where(Training.device_id == dev.id, Training.number == number))
    created = False
    if t is None:
        t = Training(user_id=dev.user_id, device_id=dev.id, number=number, meta=json.dumps(meta, ensure_ascii=False),
                     start_utc=str(meta.get("start_utc") or "")[:40] or None, end_utc=str(meta.get("end_utc") or "")[:40] or None)
        db.add(t)
        try:
            db.commit()
            created = True
        except IntegrityError:   # dois pedidos iguais ao mesmo tempo: fica o primeiro
            db.rollback()
            t = _training(db, dev, number)
    elif t.state == "uploading":
        # repetir a criação atualiza o meta (ex.: o tracker fechou a sessão depois de um envio parcial)
        t.meta = json.dumps(meta, ensure_ascii=False)
        t.end_utc = str(meta.get("end_utc") or "")[:40] or t.end_utc
        db.commit()
    _dir(t).mkdir(parents=True, exist_ok=True)
    response.status_code = 201 if created else 200
    return {"session": number, "state": t.state, "offsets": _offsets(t)}


@router.api_route("/{device_id}/sessions/{number}/files/{name}", methods=["HEAD"])
async def file_offset(number: SessionNo, name: str, dev: Device = Depends(signed_device), db: Session = Depends(get_db)) -> Response:
    t = _training(db, dev, number)
    off = _size(_dir(t) / _file(name))
    return Response(status_code=200, headers={"X-Offset": str(off), "X-Session-State": t.state})


@router.put("/{device_id}/sessions/{number}/files/{name}")
async def put_chunk(number: SessionNo, name: str, request: Request, response: Response,
                    dev: Device = Depends(signed_device), db: Session = Depends(get_db)) -> dict:
    t = _training(db, dev, number)
    path = _dir(t) / _file(name)
    if t.state != "uploading":
        raise _err(409, "session_complete", "Esta sessão já está fechada (já foi toda recebida).")

    raw = request.headers.get("x-offset", "")
    if not raw.isdigit():
        raise _err(400, "bad_offset", "Falta o header X-Offset (onde começa este bloco).")
    offset = int(raw)
    current = _size(path)
    if offset != current:
        raise HTTPException(409, {"error": "offset_mismatch", "message": f"A API tem {current} bytes; continua daí.",
                                  "offset": current}, headers={"X-Offset": str(current)})

    chunk = await request.body()
    if not chunk:
        raise _err(400, "empty_chunk", "Bloco vazio.")
    if len(chunk) > CHUNK_MAX:
        raise _err(413, "chunk_too_large", f"Cada bloco tem no máximo {CHUNK_MAX // 1024} KB.")
    if sum(_offsets(t).values()) + len(chunk) > SESSION_MAX:
        raise _err(413, "session_too_large", f"Uma sessão tem no máximo {SESSION_MAX // (1024 * 1024)} MB.")

    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("ab") as f:
        f.write(chunk)
        f.flush()
        os.fsync(f.fileno())   # só responde depois de estar mesmo no disco
    new = current + len(chunk)
    response.headers["X-Offset"] = str(new)
    return {"offset": new}


@router.post("/{device_id}/sessions/{number}/complete")
async def complete(number: SessionNo, request: Request, dev: Device = Depends(signed_device), db: Session = Depends(get_db)) -> dict:
    try:
        body = CompleteIn.model_validate_json(await request.body())
    except ValueError:
        raise _err(422, "bad_complete", 'Formato: {"files": {"gps.csv": {"size": N, "sha256": "..."}, ...}}') from None
    for name in body.files:
        _file(name)
    t = _training(db, dev, number)
    d = _dir(t)

    problems: dict[str, dict] = {}
    for name in FILES:
        p = d / name
        got = {"size": _size(p), "sha256": _sha256(p)}
        want = body.files.get(name)
        if want is None:
            if got["size"]:   # ficheiro com dados que o tracker não declarou
                problems[name] = {"expected": None, "got": got}
            continue
        if want.size != got["size"] or want.sha256.lower() != got["sha256"]:
            problems[name] = {"expected": want.model_dump(), "got": got}

    if problems:
        if t.state == "complete":
            raise _err(409, "complete_mismatch", "A sessão já estava fechada com outros ficheiros.", files=problems)
        # ficheiros estragados: apagam-se e o tracker envia-os outra vez do início
        for name in problems:
            (d / name).unlink(missing_ok=True)
        raise _err(409, "mismatch", "Tamanho ou SHA-256 diferentes. Esses ficheiros foram apagados: envia-os outra vez.",
                   files=problems)

    if t.state != "complete":
        t.state = "complete"
        t.completed_at = utcnow()
        t.bytes_total = sum(_size(d / f) for f in FILES)
        db.commit()
        from ..training_metrics import safe_compute   # import aqui: training_metrics importa este módulo

        safe_compute(db, t)
    return {"session": number, "state": "complete", "bytes": t.bytes_total}


# ---------- site ----------

def _own(db: Session, user: User, training_id: int) -> Training:
    t = db.get(Training, training_id)
    if t is None or t.user_id != user.id:
        raise HTTPException(404, "Treino não encontrado.")
    return t


def _out(t: Training, m: TrainingMetrics | None, full: bool) -> TrainingOut:
    data = json.loads(m.data) if m else None
    summary = None
    if data:
        summary = {k: data[k] for k in ("distance_m", "vmax_kmh", "duration_s", "m_per_min")}
        summary["sprints"] = data["sprints"]["count"]
        summary["kcal"] = data["energy"].get("kcal")
    pel = None
    if t.pel_start_s is not None and t.pel_end_s is not None:
        pel = {"start_s": t.pel_start_s, "end_s": t.pel_end_s, "stats": json.loads(t.pel_stats) if t.pel_stats else None}
    return TrainingOut(id=t.id, device_id=t.device_id, number=t.number, start_utc=t.start_utc, end_utc=t.end_utc,
                       state=t.state, bytes_total=t.bytes_total, created_at=aware(t.created_at),
                       completed_at=aware(t.completed_at) if t.completed_at else None,
                       summary=summary, metrics=data if full else None, label=t.label, peladinha=pel,
                       merged_into=t.merged_into, parts=_parts(t))


def _parts(t: Training) -> list[dict] | None:
    from ..days import parts_of

    return parts_of(t) if t.merged_into is None else None


@site_router.get("", response_model=list[TrainingOut])
def list_trainings(all: bool = False, user: User = Depends(current_user), db: Session = Depends(get_db)) -> list[TrainingOut]:
    """Os treinos; as partes juntadas a outro treino só aparecem com ?all=true."""
    q = select(Training, TrainingMetrics).outerjoin(TrainingMetrics, TrainingMetrics.training_id == Training.id) \
        .where(Training.user_id == user.id)
    if not all:
        q = q.where(Training.merged_into.is_(None))
    rows = db.execute(q.order_by(Training.created_at.desc())).all()
    return [_out(t, m, full=False) for t, m in rows]


@site_router.get("/{training_id}", response_model=TrainingOut)
def get_training(training_id: DbId, user: User = Depends(current_user), db: Session = Depends(get_db)) -> TrainingOut:
    t = db.get(Training, training_id)
    if t is None or t.user_id != user.id:
        raise HTTPException(404, "Treino não encontrado.")
    return _out(t, db.get(TrainingMetrics, t.id), full=True)


@site_router.get("/{training_id}/series")
def get_series(training_id: DbId, user: User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    """O percurso a 5 Hz (campo, rasto, calor, replay) e as fases (a peladinha marcada e as partes juntadas)."""
    from .. import metrics
    from ..days import files_dir, parts_of

    t = _own(db, user, training_id)
    if t.merged_into is not None:
        raise HTTPException(409, "Esta sessão faz parte de outro treino.")
    gps = files_dir(t) / "gps.csv"
    if not gps.exists():
        raise HTTPException(409, "Este treino ainda não tem os dados de GPS.")
    out = metrics.track(gps)
    end = out["t"][-1] / 10 if out["t"] else 0
    phases: list[dict] = []
    if t.pel_start_s is not None and t.pel_end_s is not None:
        if t.pel_start_s > 0:
            phases.append({"name": "Treino", "a": 0, "b": t.pel_start_s, "desc": ""})
        phases.append({"name": "Peladinha", "a": t.pel_start_s, "b": t.pel_end_s, "desc": "", "kind": "peladinha"})
        if end > t.pel_end_s + 30:
            phases.append({"name": "Fim", "a": t.pel_end_s, "b": end, "desc": ""})
    else:
        phases.append({"name": "Treino", "a": 0, "b": end, "desc": ""})
    out["phases"] = phases
    out["parts"] = parts_of(t)
    return out


PEL_MIN_S = 5 * 60   # uma peladinha marcada tem pelo menos 5 min (o RES só conta a partir de ~20 min)


@site_router.patch("/{training_id}", response_model=TrainingOut, dependencies=[Depends(csrf)])
def patch_training(training_id: DbId, body: TrainingPatchIn, user: User = Depends(current_user), db: Session = Depends(get_db)) -> TrainingOut:
    """Etiqueta (treino/jogo) e onde está a peladinha dentro da sessão."""
    from .. import metrics   # import aqui: evita carregar o módulo de métricas em todas as rotas

    t = db.get(Training, training_id)
    if t is None or t.user_id != user.id:
        raise HTTPException(404, "Treino não encontrado.")
    sent = body.model_dump(exclude_unset=True)
    if "label" in sent:
        t.label = body.label
    if "peladinha" in sent:
        p = body.peladinha
        if p is None:
            t.pel_start_s = t.pel_end_s = t.pel_stats = None
        else:
            m = db.get(TrainingMetrics, t.id)
            duration = json.loads(m.data)["duration_s"] if m else None
            if p.end_s - p.start_s < PEL_MIN_S:
                raise HTTPException(422, f"A peladinha tem de ter pelo menos {PEL_MIN_S // 60} minutos.")
            if duration is not None and p.end_s > duration + 1:
                raise HTTPException(422, "O fim da peladinha passa o fim do treino.")
            from ..days import files_dir

            gps = files_dir(t) / "gps.csv"
            if not gps.exists():
                raise HTTPException(409, "Este treino ainda não tem os dados de GPS.")
            t.pel_start_s, t.pel_end_s = p.start_s, p.end_s
            t.pel_stats = json.dumps(metrics.halves(gps, p.start_s, p.end_s))
    db.commit()
    return _out(t, db.get(TrainingMetrics, t.id), full=False)


@site_router.post("/{training_id}/split", response_model=TrainingOut, dependencies=[Depends(csrf)])
def split_training(training_id: DbId, user: User = Depends(current_user), db: Session = Depends(get_db)) -> TrainingOut:
    """Esta parte não é do treino anterior: passa a contar sozinha (e não volta a ser juntada)."""
    from ..card import local_day
    from ..days import regroup_day

    t = _own(db, user, training_id)
    if t.merged_into is None:
        raise HTTPException(409, "Esta sessão não está juntada a outra.")
    t.no_merge = True
    db.commit()
    regroup_day(db, user.id, local_day(t))
    db.refresh(t)
    return _out(t, db.get(TrainingMetrics, t.id), full=False)


@site_router.post("/{training_id}/join", response_model=TrainingOut, dependencies=[Depends(csrf)])
def join_training(training_id: DbId, user: User = Depends(current_user), db: Session = Depends(get_db)) -> TrainingOut:
    """Desfaz o "separar": volta a juntar à sessão anterior do mesmo dia, se estiver a menos de 30 min."""
    from ..card import local_day
    from ..days import regroup_day

    t = _own(db, user, training_id)
    t.no_merge = False
    db.commit()
    regroup_day(db, user.id, local_day(t))
    db.refresh(t)
    return _out(t, db.get(TrainingMetrics, t.id), full=False)


def delete_user_files(user_id: int) -> None:
    """Chamado ao apagar a conta: os CSV saem do disco, não só da base de dados."""
    shutil.rmtree(user_sessions_dir(user_id), ignore_errors=True)
