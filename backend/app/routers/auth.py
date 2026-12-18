"""Login, logout, registo por convite, palavra-passe e sessões."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import get_settings
from ..db import get_db
from ..deps import audit, client_ip, csrf, current_session, current_user, DbId
from ..models import AuthSession, Invite, User, utcnow
from ..schemas import LoginIn, PasswordChangeIn, RegisterIn, SessionOut, UserOut
from ..security import ratelimit
from ..security.csrf import ensure_csrf_cookie
from ..security.passwords import hash_password, needs_rehash, password_problems, verify_password
from ..security.sessions import (
    aware,
    clear_session_cookie,
    create_session,
    resolve_session,
    revoke_all,
    revoke_session,
    set_session_cookie,
)
from ..security.tokens import new_token, normalize_invite, sha256_hex

router = APIRouter(prefix="/api/auth", tags=["auth"])

BAD_LOGIN = "Email ou palavra-passe errados."
TOO_MANY = "Demasiadas tentativas. Espera 15 minutos e tenta outra vez."


def _user_out(u: User) -> UserOut:
    return UserOut(id=u.id, email=u.email, name=u.name, is_admin=u.is_admin)


def _rotate_csrf(resp: Response) -> None:
    """Novo token CSRF a cada login/registo."""
    s = get_settings()
    resp.set_cookie(s.csrf_cookie, new_token(24), path="/", secure=s.cookie_secure, httponly=False, samesite="strict")


@router.get("/csrf")
def get_csrf(request: Request, response: Response) -> dict[str, bool]:
    """O site chama isto ao abrir: garante que existe o cookie CSRF."""
    ensure_csrf_cookie(request, response)
    return {"ok": True}


@router.post("/login", response_model=UserOut, dependencies=[Depends(csrf)])
def login(body: LoginIn, request: Request, response: Response, db: Session = Depends(get_db)) -> UserOut:
    ip = client_ip(request)
    if ratelimit.is_blocked(db, body.email, ip):
        audit(db, "login_blocked", ip=ip, detail=body.email)
        db.commit()
        raise HTTPException(429, TOO_MANY)

    user = db.scalar(select(User).where(User.email == body.email))
    usable = user is not None and user.is_active
    # corre sempre o Argon2 (mesmo sem conta) para o tempo de resposta não revelar que emails existem
    ok = verify_password(user.password_hash if usable and user else None, body.password)
    if not ok or not user:
        ratelimit.record_failure(db, body.email, ip)
        audit(db, "login_failed", user_id=user.id if user else None, ip=ip, detail=body.email)
        db.commit()
        raise HTTPException(401, BAD_LOGIN)

    ratelimit.clear_failures(db, body.email)
    if needs_rehash(user.password_hash):
        user.password_hash = hash_password(body.password)
    # se já havia uma sessão neste browser, termina-a: o login cria sempre uma nova
    old = resolve_session(db, request.cookies.get(get_settings().session_cookie))
    if old is not None:
        revoke_session(db, old)
    token = create_session(db, user, ip=ip, user_agent=request.headers.get("user-agent"))
    audit(db, "login", user_id=user.id, ip=ip)
    db.commit()
    set_session_cookie(response, token)
    _rotate_csrf(response)
    return _user_out(user)


@router.post("/logout", status_code=204, dependencies=[Depends(csrf)])
def logout(request: Request, response: Response, db: Session = Depends(get_db)) -> Response:
    sess = resolve_session(db, request.cookies.get(get_settings().session_cookie))
    if sess is not None:
        revoke_session(db, sess)
        audit(db, "logout", user_id=sess.user_id, ip=client_ip(request))
        db.commit()
    response.status_code = 204
    clear_session_cookie(response)
    return response


@router.get("/status")
def status(request: Request, db: Session = Depends(get_db)) -> dict[str, object]:
    """Para a landing: diz só se há sessão e o primeiro nome (sem email nem id), e responde sempre 200
    (assim a página pública não enche a consola de 401 a quem não tem conta)."""
    sess = resolve_session(db, request.cookies.get(get_settings().session_cookie))
    if sess is None:
        return {"authenticated": False}
    return {"authenticated": True, "name": sess.user.name.split()[0]}


@router.get("/me", response_model=UserOut)
def me(user: User = Depends(current_user)) -> UserOut:
    return _user_out(user)


@router.post("/register", response_model=UserOut, status_code=201, dependencies=[Depends(csrf)])
def register(body: RegisterIn, request: Request, response: Response, db: Session = Depends(get_db)) -> UserOut:
    ip = client_ip(request)
    key = f"invite@{ip}"  # limita tentativas de adivinhar convites, por IP
    if ratelimit.is_blocked(db, key, ip):
        raise HTTPException(429, TOO_MANY)

    inv = db.scalar(select(Invite).where(Invite.code_hash == sha256_hex(normalize_invite(body.invite))))
    now = utcnow()
    valid = (
        inv is not None
        and inv.used_at is None
        and inv.revoked_at is None
        and aware(inv.expires_at) > now
        and (inv.email is None or inv.email == body.email)
    )
    if not valid or inv is None:
        ratelimit.record_failure(db, key, ip)
        audit(db, "register_bad_invite", ip=ip, detail=body.email)
        db.commit()
        raise HTTPException(400, "Convite inválido, expirado ou já usado.")

    if db.scalar(select(User.id).where(User.email == body.email)) is not None:
        raise HTTPException(409, "Já existe uma conta com este email.")

    problems = password_problems(body.password, email=body.email, name=body.name)
    if problems:
        raise HTTPException(422, {"message": "A palavra-passe não serve.", "problems": problems})

    user = User(email=body.email, name=body.name, password_hash=hash_password(body.password))
    db.add(user)
    db.flush()
    inv.used_at = now
    inv.used_by = user.id
    token = create_session(db, user, ip=ip, user_agent=request.headers.get("user-agent"))
    audit(db, "register", user_id=user.id, ip=ip, detail=f"invite {inv.id}")
    db.commit()
    set_session_cookie(response, token)
    _rotate_csrf(response)
    return _user_out(user)


@router.post("/password", status_code=204, dependencies=[Depends(csrf)])
def change_password(
    body: PasswordChangeIn,
    request: Request,
    response: Response,
    sess: AuthSession = Depends(current_session),
    db: Session = Depends(get_db),
) -> Response:
    user = sess.user
    ip = client_ip(request)
    if ratelimit.is_blocked(db, user.email, ip):
        raise HTTPException(429, TOO_MANY)
    if not verify_password(user.password_hash, body.current):
        ratelimit.record_failure(db, user.email, ip)
        audit(db, "password_change_failed", user_id=user.id, ip=ip)
        db.commit()
        raise HTTPException(400, "A palavra-passe atual está errada.")
    problems = password_problems(body.new, email=user.email, name=user.name)
    if verify_password(user.password_hash, body.new):
        problems.append("Tem de ser diferente da atual.")
    if problems:
        raise HTTPException(422, {"message": "A palavra-passe nova não serve.", "problems": problems})

    user.password_hash = hash_password(body.new)
    user.password_changed_at = utcnow()
    n = revoke_all(db, user.id, except_id=sess.id)  # quem tivesse a palavra-passe antiga deixa de estar ligado
    audit(db, "password_changed", user_id=user.id, ip=ip, detail=f"{n} outras sessões terminadas")
    db.commit()
    response.status_code = 204
    return response


@router.get("/sessions", response_model=list[SessionOut])
def list_sessions(sess: AuthSession = Depends(current_session), db: Session = Depends(get_db)) -> list[SessionOut]:
    rows = db.scalars(
        select(AuthSession)
        .where(AuthSession.user_id == sess.user_id, AuthSession.revoked_at.is_(None), AuthSession.expires_at > utcnow())
        .order_by(AuthSession.last_seen_at.desc())
    ).all()
    return [
        SessionOut(id=r.id, created_at=aware(r.created_at), last_seen_at=aware(r.last_seen_at), ip=r.ip, user_agent=r.user_agent, current=r.id == sess.id)
        for r in rows
    ]


@router.delete("/sessions/{session_id}", status_code=204, dependencies=[Depends(csrf)])
def end_session(session_id: DbId, request: Request, response: Response, sess: AuthSession = Depends(current_session), db: Session = Depends(get_db)) -> Response:
    target = db.get(AuthSession, session_id)
    if target is None or target.user_id != sess.user_id:
        raise HTTPException(404, "Sessão não encontrada.")
    revoke_session(db, target)
    audit(db, "session_revoked", user_id=sess.user_id, ip=client_ip(request), detail=str(session_id))
    db.commit()
    if target.id == sess.id:
        clear_session_cookie(response)
    response.status_code = 204
    return response


@router.post("/sessions/revoke-others", status_code=204, dependencies=[Depends(csrf)])
def end_other_sessions(request: Request, response: Response, sess: AuthSession = Depends(current_session), db: Session = Depends(get_db)) -> Response:
    n = revoke_all(db, sess.user_id, except_id=sess.id)
    audit(db, "sessions_revoked", user_id=sess.user_id, ip=client_ip(request), detail=f"{n}")
    db.commit()
    response.status_code = 204
    return response
