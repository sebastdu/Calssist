"""Dependências comuns: IP do cliente, utilizador autenticado, admin, CSRF."""
from __future__ import annotations

import ipaddress
from typing import Annotated

from fastapi import Depends, HTTPException, Path, Request
from sqlalchemy.orm import Session

from .config import get_settings
from .db import get_db
from .models import AuditLog, AuthSession, User
from .security.csrf import check_csrf
from .security.sessions import resolve_session


def client_ip(request: Request) -> str:
    """IP real do cliente. Só confia no X-Forwarded-For quando a API está atrás do proxy (CALSSIST_TRUST_PROXY)."""
    ip = request.client.host if request.client else "0.0.0.0"
    if get_settings().trust_proxy:
        fwd = request.headers.get("x-forwarded-for", "")
        if fwd:
            # o proxy da VM acrescenta o IP de quem lhe ligou no fim da lista
            ip = fwd.split(",")[-1].strip()
    try:
        return str(ipaddress.ip_address(ip))
    except ValueError:
        return "0.0.0.0"


def audit(db: Session, event: str, *, user_id: int | None = None, ip: str | None = None, detail: str | None = None) -> None:
    db.add(AuditLog(event=event, user_id=user_id, ip=ip, detail=detail))


def csrf(request: Request) -> None:
    check_csrf(request)


def current_session(request: Request, db: Session = Depends(get_db)) -> AuthSession:
    token = request.cookies.get(get_settings().session_cookie)
    sess = resolve_session(db, token)
    if sess is None:
        raise HTTPException(401, "Sessão expirada ou inválida. Entra outra vez.")
    return sess


def current_user(sess: AuthSession = Depends(current_session)) -> User:
    return sess.user


def require_admin(user: User = Depends(current_user)) -> User:
    if not user.is_admin:
        # 404 em vez de 403: não revela que a rota existe
        raise HTTPException(404, "Não encontrado.")
    return user


# id de uma linha da BD vindo do URL: de 1 até ao maior inteiro do SQLite (2^63 - 1).
# Sem isto, um id gigante (ex.: 99999999999999999999) rebentava com erro 500 ao chegar ao SQLite.
DbId = Annotated[int, Path(ge=1, le=2**63 - 1)]
