from __future__ import annotations

import time
from datetime import timedelta

from app.models import AuditLog, AuthSession, Invite, User, utcnow
from app.security.passwords import password_problems
from app.security.tokens import sha256_hex

from .conftest import PASSWORD, csrf_headers, login, make_invite


# ---------- login ----------

def test_login_ok_sets_httponly_session_cookie(client, user):
    r = login(client)
    assert r.status_code == 200
    assert r.json()["email"] == "sebas@exemplo.pt"
    sc = r.headers.get_list("set-cookie")
    sess = next(c for c in sc if c.startswith("calssist_session="))
    assert "HttpOnly" in sess and "SameSite=strict" in sess and "Path=/" in sess
    assert client.get("/api/auth/me").status_code == 200


def test_session_token_not_stored_in_clear(client, user, db):
    login(client)
    token = client.cookies.get("calssist_session")
    rows = db.query(AuthSession).all()
    assert len(rows) == 1
    assert rows[0].token_hash == sha256_hex(token) and token not in rows[0].token_hash


def test_wrong_password_and_unknown_email_same_answer(client, user):
    a = login(client, password="errada errada errada")
    b = login(client, email="ninguem@exemplo.pt", password="errada errada errada")
    assert a.status_code == b.status_code == 401
    assert a.json() == b.json()


def test_unknown_email_takes_similar_time(client, user):
    # o Argon2 corre sempre; a diferença entre "conta existe" e "não existe" não pode ser óbvia
    def t(email):
        t0 = time.perf_counter()
        login(client, email=email, password="errada errada errada")
        return time.perf_counter() - t0

    existing = min(t("sebas@exemplo.pt") for _ in range(2))
    missing = min(t("ninguem@exemplo.pt") for _ in range(2))
    assert missing > existing * 0.5


def test_email_is_case_insensitive(client, user):
    assert login(client, email="SEBAS@Exemplo.PT").status_code == 200


def test_lockout_after_failures(client, user):
    for _ in range(5):
        assert login(client, password="errada errada errada").status_code == 401
    r = login(client)  # palavra-passe certa, mas a conta está bloqueada
    assert r.status_code == 429


def test_ip_lockout_across_accounts(client, user, settings):
    for i in range(20):
        login(client, email=f"x{i}@exemplo.pt", password="errada errada errada")
    assert login(client).status_code == 429


def test_success_clears_failures(client, user):
    for _ in range(4):
        login(client, password="errada errada errada")
    assert login(client).status_code == 200
    client.post("/api/auth/logout", headers=csrf_headers(client))
    for _ in range(4):
        login(client, password="errada errada errada")
    assert login(client).status_code == 200


def test_inactive_user_cannot_login(client, user, db):
    user.is_active = False
    db.commit()
    assert login(client).status_code == 401


def test_extra_fields_rejected(client, user):
    r = client.post("/api/auth/login", json={"email": "sebas@exemplo.pt", "password": PASSWORD, "is_admin": True}, headers=csrf_headers(client))
    assert r.status_code == 422


# ---------- CSRF ----------

def test_login_without_csrf_rejected(client, user):
    r = client.post("/api/auth/login", json={"email": "sebas@exemplo.pt", "password": PASSWORD})
    assert r.status_code == 403


def test_wrong_origin_rejected(client, user):
    h = csrf_headers(client)
    h["Origin"] = "https://site-mau.example"
    r = client.post("/api/auth/login", json={"email": "sebas@exemplo.pt", "password": PASSWORD}, headers=h)
    assert r.status_code == 403


def test_logout_requires_csrf(client, user):
    login(client)
    assert client.post("/api/auth/logout").status_code == 403
    assert client.get("/api/auth/me").status_code == 200


# ---------- sessão ----------

def test_logout_revokes_server_side(client, user, db):
    login(client)
    token = client.cookies.get("calssist_session")
    assert client.post("/api/auth/logout", headers=csrf_headers(client)).status_code == 204
    # mesmo que alguém tenha copiado o cookie, já não serve
    client.cookies.set("calssist_session", token)
    assert client.get("/api/auth/me").status_code == 401


def test_new_session_on_each_login(client, user):
    login(client)
    t1 = client.cookies.get("calssist_session")
    login(client)
    t2 = client.cookies.get("calssist_session")
    assert t1 != t2
    client.cookies.set("calssist_session", t1)
    assert client.get("/api/auth/me").status_code == 401  # a antiga foi terminada


def test_idle_expiry(client, user, db, settings):
    login(client)
    s = db.query(AuthSession).one()
    s.last_seen_at = utcnow() - timedelta(hours=settings.session_idle_hours + 1)
    db.commit()
    assert client.get("/api/auth/me").status_code == 401


def test_absolute_expiry(client, user, db):
    login(client)
    s = db.query(AuthSession).one()
    s.expires_at = utcnow() - timedelta(seconds=1)
    db.commit()
    assert client.get("/api/auth/me").status_code == 401


def test_garbage_cookie(client, user):
    client.cookies.set("calssist_session", "x" * 5000)
    assert client.get("/api/auth/me").status_code == 401


def test_list_and_revoke_sessions(client, user, app):
    from fastapi.testclient import TestClient

    login(client)
    with TestClient(app, base_url="http://testserver") as other:
        assert login(other).status_code == 200
        sessions = client.get("/api/auth/sessions").json()
        assert len(sessions) == 2 and sum(s["current"] for s in sessions) == 1
        other_id = next(s["id"] for s in sessions if not s["current"])
        assert client.delete(f"/api/auth/sessions/{other_id}", headers=csrf_headers(client)).status_code == 204
        assert other.get("/api/auth/me").status_code == 401
        assert client.get("/api/auth/me").status_code == 200


def test_cannot_revoke_someone_elses_session(client, user, db, app):
    from fastapi.testclient import TestClient

    from app.security.passwords import hash_password

    db.add(User(email="outro@exemplo.pt", name="Outro", password_hash=hash_password(PASSWORD)))
    db.commit()
    with TestClient(app, base_url="http://testserver") as other:
        login(other, email="outro@exemplo.pt")
        their_id = other.get("/api/auth/sessions").json()[0]["id"]
    login(client)
    assert client.delete(f"/api/auth/sessions/{their_id}", headers=csrf_headers(client)).status_code == 404


# ---------- palavra-passe ----------

def test_password_policy():
    assert password_problems("curta")
    assert password_problems("benfica1904!!")  # comum + números
    assert password_problems("aaaaaaaaaaaaaaa")
    assert password_problems("sebas-o-melhor-2026", email="sebas@x.pt")
    assert not password_problems("cavalo bateria agrafo correto")


def test_change_password_revokes_other_sessions(client, user, app):
    from fastapi.testclient import TestClient

    login(client)
    with TestClient(app, base_url="http://testserver") as other:
        login(other)
        new = "outra frase bem comprida 42"
        r = client.post("/api/auth/password", json={"current": PASSWORD, "new": new}, headers=csrf_headers(client))
        assert r.status_code == 204
        assert other.get("/api/auth/me").status_code == 401
        assert client.get("/api/auth/me").status_code == 200
    client.post("/api/auth/logout", headers=csrf_headers(client))
    assert login(client).status_code == 401
    assert login(client, password=new).status_code == 200


def test_change_password_wrong_current(client, user):
    login(client)
    r = client.post("/api/auth/password", json={"current": "errada errada", "new": "outra frase bem comprida 42"}, headers=csrf_headers(client))
    assert r.status_code == 400


def test_change_password_weak_new(client, user):
    login(client)
    r = client.post("/api/auth/password", json={"current": PASSWORD, "new": "password123"}, headers=csrf_headers(client))
    assert r.status_code == 422 and r.json()["detail"]["problems"]


# ---------- registo por convite ----------

def reg(client, invite, email="novo@exemplo.pt", password="uma frase longa e segura"):
    return client.post("/api/auth/register", json={"invite": invite, "email": email, "name": "Novo", "password": password}, headers=csrf_headers(client))


def test_register_with_invite_once(client, db):
    code = make_invite(db)
    r = reg(client, code.lower().replace("-", " "))  # aceita minúsculas e sem hífens
    assert r.status_code == 201
    assert client.get("/api/auth/me").json()["email"] == "novo@exemplo.pt"
    assert reg(client, code, email="segundo@exemplo.pt").status_code == 400


def test_register_without_valid_invite(client):
    assert reg(client, "AAAA-BBBB-CCCC-DDDD").status_code == 400


def test_invite_bound_to_email(client, db):
    code = make_invite(db, email="certo@exemplo.pt")
    assert reg(client, code, email="errado@exemplo.pt").status_code == 400
    assert reg(client, code, email="certo@exemplo.pt").status_code == 201


def test_expired_invite(client, db):
    code = make_invite(db)
    inv = db.query(Invite).one()
    inv.expires_at = utcnow() - timedelta(minutes=1)
    db.commit()
    assert reg(client, code).status_code == 400


def test_register_weak_password_keeps_invite(client, db):
    code = make_invite(db)
    assert reg(client, code, password="password1").status_code == 422
    assert reg(client, code).status_code == 201


def test_invite_guessing_is_rate_limited(client):
    for _ in range(20):
        reg(client, "AAAA-BBBB-CCCC-DDDD")
    assert reg(client, "AAAA-BBBB-CCCC-DDDD").status_code == 429


def test_new_user_is_not_admin(client, db):
    reg(client, make_invite(db))
    assert client.get("/api/auth/me").json()["is_admin"] is False
    assert client.get("/api/admin/invites").status_code == 404


def test_invite_code_not_stored_in_clear(db):
    code = make_invite(db)
    inv = db.query(Invite).one()
    assert code not in inv.code_hash


# ---------- admin ----------

def test_admin_creates_and_cancels_invite(client, user):
    login(client)
    r = client.post("/api/admin/invites", json={"note": "Amigo"}, headers=csrf_headers(client))
    assert r.status_code == 201
    code = r.json()["code"]
    assert len(code) == 19
    lst = client.get("/api/admin/invites").json()
    assert "code" not in lst[0] and lst[0]["status"] == "ativo"
    assert client.delete(f"/api/admin/invites/{lst[0]['id']}", headers=csrf_headers(client)).status_code == 204
    client.post("/api/auth/logout", headers=csrf_headers(client))
    assert reg(client, code).status_code == 400


def test_admin_routes_require_login(client):
    assert client.get("/api/admin/invites").status_code == 401


# ---------- geral ----------

def test_security_headers(client):
    r = client.get("/api/health")
    assert "frame-ancestors 'none'" in r.headers["content-security-policy"]
    assert r.headers["x-content-type-options"] == "nosniff"
    assert r.headers["cache-control"] == "no-store"


def test_body_limit(client):
    r = client.post("/api/auth/login", content=b"x" * (70 * 1024), headers={"content-type": "application/json"})
    assert r.status_code == 413


def test_unknown_api_route_404(client):
    assert client.get("/api/nada").status_code == 404


def test_audit_log_records_events(client, user, db):
    login(client, password="errada errada errada")
    login(client)
    events = [a.event for a in db.query(AuditLog).order_by(AuditLog.id).all()]
    assert events == ["login_failed", "login"]


def test_status_for_landing(client, user):
    assert client.get("/api/auth/status").json() == {"authenticated": False}
    login(client)
    assert client.get("/api/auth/status").json() == {"authenticated": True, "name": "Sebas"}
    client.post("/api/auth/logout", headers=csrf_headers(client))
    assert client.get("/api/auth/status").json() == {"authenticated": False}
