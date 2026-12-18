"""A minha conta: perfil de jogador, estado da segurança, exportar dados e apagar a conta."""
from __future__ import annotations

import json
from datetime import timedelta

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..db import get_db
from ..deps import audit, client_ip, csrf, current_session, current_user
from ..models import AuditLog, AuthSession, Profile, Training, User, utcnow
from ..schemas import DeleteAccountIn, ProfileIn, ProfileOut, SecurityOut
from ..security import ratelimit
from ..security.passwords import verify_password
from ..security.sessions import aware, clear_session_cookie
from . import uploads

router = APIRouter(prefix="/api/account", tags=["account"])


def _profile_out(u: User) -> ProfileOut:
    p = u.profile
    return ProfileOut(
        card_name=p.card_name if p else None,
        position=p.position if p else None,
        foot=p.foot if p else None,
        weight_kg=p.weight_kg if p else None,
        height_cm=p.height_cm if p else None,
        birth_year=p.birth_year if p else None,
        level=(p.level or "amador") if p else "amador",
        member_since=aware(u.created_at),
    )


@router.get("/profile", response_model=ProfileOut)
def get_profile(user: User = Depends(current_user)) -> ProfileOut:
    return _profile_out(user)


@router.put("/profile", response_model=ProfileOut, dependencies=[Depends(csrf)])
def put_profile(body: ProfileIn, request: Request, user: User = Depends(current_user), db: Session = Depends(get_db)) -> ProfileOut:
    p = user.profile or Profile(user_id=user.id)
    # só os campos enviados (um site antigo que não manda o "level" não o apaga)
    for k, v in body.model_dump(exclude_unset=True).items():
        setattr(p, k, v)
    if user.profile is None:
        db.add(p)
        user.profile = p
    audit(db, "profile_updated", user_id=user.id, ip=client_ip(request))
    db.commit()
    return _profile_out(user)


@router.get("/security", response_model=SecurityOut)
def security(sess: AuthSession = Depends(current_session), db: Session = Depends(get_db)) -> SecurityOut:
    user = sess.user
    since = utcnow() - timedelta(days=30)
    # as falhas no login ficam no registo de auditoria (a tabela das tentativas limpa-se ao entrar)
    failed = db.scalar(
        select(func.count()).select_from(AuditLog).where(
            AuditLog.user_id == user.id, AuditLog.event.in_(("login_failed", "password_change_failed")), AuditLog.at > since
        )
    ) or 0
    open_ = db.scalar(
        select(func.count()).select_from(AuthSession).where(
            AuthSession.user_id == user.id, AuthSession.revoked_at.is_(None), AuthSession.expires_at > utcnow()
        )
    ) or 0
    return SecurityOut(
        password_changed_at=aware(user.password_changed_at), failed_logins_30d=failed, open_sessions=open_, two_factor=user.totp_secret_enc is not None
    )


@router.get("/export")
def export(request: Request, user: User = Depends(current_user), db: Session = Depends(get_db)) -> Response:
    """Tudo o que está guardado sobre a conta, num JSON (sem hashes nem segredos)."""
    sessions = db.scalars(select(AuthSession).where(AuthSession.user_id == user.id).order_by(AuthSession.created_at)).all()
    events = db.scalars(select(AuditLog).where(AuditLog.user_id == user.id).order_by(AuditLog.at)).all()
    data = {
        "exported_at": utcnow().isoformat(),
        "account": {"email": user.email, "name": user.name, "is_admin": user.is_admin, "created_at": aware(user.created_at).isoformat(),
                    "password_changed_at": aware(user.password_changed_at).isoformat()},
        "profile": _profile_out(user).model_dump(mode="json"),
        "sessions": [{"created_at": aware(s.created_at).isoformat(), "last_seen_at": aware(s.last_seen_at).isoformat(), "ip": s.ip,
                      "user_agent": s.user_agent, "revoked_at": aware(s.revoked_at).isoformat() if s.revoked_at else None} for s in sessions],
        "events": [{"at": aware(e.at).isoformat(), "event": e.event, "ip": e.ip} for e in events],
        # os treinos (o meta.json de cada sessão; os CSV em bruto ficam no servidor e saem com a conta apagada)
        "trainings": [{"device": t.device_id, "session": t.number, "start_utc": t.start_utc, "end_utc": t.end_utc,
                       "state": t.state, "bytes": t.bytes_total, "meta": json.loads(t.meta or "{}")}
                      for t in db.scalars(select(Training).where(Training.user_id == user.id).order_by(Training.created_at)).all()],
    }
    audit(db, "data_exported", user_id=user.id, ip=client_ip(request))
    db.commit()
    return Response(
        json.dumps(data, ensure_ascii=False, indent=2),
        media_type="application/json",
        headers={"Content-Disposition": 'attachment; filename="calssist_os_meus_dados.json"', "Cache-Control": "no-store"},
    )


@router.post("/delete", status_code=204, dependencies=[Depends(csrf)])
def delete_account(body: DeleteAccountIn, request: Request, response: Response, sess: AuthSession = Depends(current_session), db: Session = Depends(get_db)) -> Response:
    user = sess.user
    ip = client_ip(request)
    if ratelimit.is_blocked(db, user.email, ip):
        raise HTTPException(429, "Demasiadas tentativas. Espera 15 minutos e tenta outra vez.")
    if not verify_password(user.password_hash, body.password):
        ratelimit.record_failure(db, user.email, ip)
        audit(db, "account_delete_failed", user_id=user.id, ip=ip)
        db.commit()
        raise HTTPException(400, "A palavra-passe está errada.")
    if user.is_admin:
        admins = db.scalar(select(func.count()).select_from(User).where(User.is_admin.is_(True), User.is_active.is_(True))) or 0
        if admins <= 1:
            raise HTTPException(409, "És o único administrador: cria outro administrador antes de apagar esta conta.")
    # o registo fica (com user_id a NULL), para se saber que a conta foi apagada
    audit(db, "account_deleted", ip=ip, detail=f"user {user.id}")
    user_id = user.id
    db.delete(user)
    db.commit()
    uploads.delete_user_files(user_id)   # os CSV dos treinos também saem do disco
    clear_session_cookie(response)
    response.status_code = 204
    return response
