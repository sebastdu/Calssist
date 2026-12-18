"""Sessões de login no servidor.

- O cookie leva um token opaco de 256 bits; a BD guarda só o SHA-256 dele.
- Cookie HttpOnly (o JavaScript não lhe toca), Secure (só HTTPS), SameSite=Strict, prefixo __Host-.
- Expira por inatividade (CALSSIST_SESSION_IDLE_HOURS) e tem um limite absoluto (CALSSIST_SESSION_MAX_DAYS).
- No login cria-se sempre uma sessão nova (evita "session fixation").
- Mudar a palavra-passe termina as outras sessões; dá para ver e terminar sessões no site.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

from fastapi import Response
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from ..config import get_settings
from ..models import AuthSession, User, utcnow
from .tokens import new_token, sha256_hex

# só se atualiza last_seen_at de X em X minutos, para não escrever na BD em todos os pedidos
_TOUCH_EVERY = timedelta(minutes=5)


def aware(dt: datetime) -> datetime:
    """O SQLite devolve datas sem fuso; todas as datas guardadas são UTC."""
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def create_session(db: Session, user: User, *, ip: str | None, user_agent: str | None) -> str:
    s = get_settings()
    token = new_token()
    now = utcnow()
    db.add(
        AuthSession(
            user_id=user.id,
            token_hash=sha256_hex(token),
            created_at=now,
            last_seen_at=now,
            expires_at=now + timedelta(days=s.session_max_days),
            ip=ip,
            user_agent=(user_agent or "")[:255] or None,
        )
    )
    return token


def resolve_session(db: Session, token: str | None) -> AuthSession | None:
    """Devolve a sessão válida para o token, ou None. Atualiza o 'visto por último'."""
    if not token or len(token) > 100:
        return None
    s = get_settings()
    sess = db.scalar(select(AuthSession).where(AuthSession.token_hash == sha256_hex(token)))
    if sess is None or sess.revoked_at is not None:
        return None
    now = utcnow()
    if aware(sess.expires_at) <= now or aware(sess.last_seen_at) + timedelta(hours=s.session_idle_hours) <= now:
        sess.revoked_at = now
        db.commit()
        return None
    if not sess.user.is_active:
        return None
    if now - aware(sess.last_seen_at) > _TOUCH_EVERY:
        sess.last_seen_at = now
        db.commit()
    return sess


def revoke_session(db: Session, sess: AuthSession) -> None:
    if sess.revoked_at is None:
        sess.revoked_at = utcnow()


def revoke_all(db: Session, user_id: int, *, except_id: int | None = None) -> int:
    q = update(AuthSession).where(AuthSession.user_id == user_id, AuthSession.revoked_at.is_(None))
    if except_id is not None:
        q = q.where(AuthSession.id != except_id)
    return db.execute(q.values(revoked_at=utcnow())).rowcount or 0


def set_session_cookie(resp: Response, token: str) -> None:
    s = get_settings()
    resp.set_cookie(
        s.session_cookie,
        token,
        max_age=s.session_max_days * 86400,
        path="/",
        secure=s.cookie_secure,
        httponly=True,
        samesite="strict",
    )


def clear_session_cookie(resp: Response) -> None:
    s = get_settings()
    resp.delete_cookie(s.session_cookie, path="/", secure=s.cookie_secure, httponly=True, samesite="strict")
