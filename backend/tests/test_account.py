from __future__ import annotations

from app.models import AuditLog, AuthSession, Profile, User
from app.security.passwords import hash_password

from .conftest import PASSWORD, csrf_headers, login


# ---------- perfil ----------

def test_profile_starts_empty(client, user):
    login(client)
    r = client.get("/api/account/profile")
    assert r.status_code == 200
    j = r.json()
    assert j["position"] is None and j["weight_kg"] is None and j["member_since"]


def test_profile_save_and_read(client, user, db):
    login(client)
    body = {"card_name": "  sebas ", "position": "MC", "foot": "direito", "weight_kg": 70.5, "height_cm": 175, "birth_year": 2000}
    r = client.put("/api/account/profile", json=body, headers=csrf_headers(client))
    assert r.status_code == 200
    assert r.json()["card_name"] == "SEBAS" and r.json()["position"] == "MC"
    # gravar outra vez atualiza a mesma linha
    r = client.put("/api/account/profile", json={**body, "position": "MD"}, headers=csrf_headers(client))
    assert r.json()["position"] == "MD"
    assert db.query(Profile).count() == 1
    assert client.get("/api/account/profile").json()["weight_kg"] == 70.5


def test_profile_rejects_bad_values(client, user):
    login(client)
    h = csrf_headers(client)
    for bad in ({"position": "GR"}, {"weight_kg": 500}, {"height_cm": 20}, {"birth_year": 1800}, {"card_name": "<script>"}, {"foot": "x"}, {"extra": 1}):
        assert client.put("/api/account/profile", json=bad, headers=h).status_code == 422, bad


def test_profile_needs_login_and_csrf(client, user):
    assert client.get("/api/account/profile").status_code == 401
    login(client)
    assert client.put("/api/account/profile", json={"position": "MC"}).status_code == 403


# ---------- segurança ----------

def test_security_summary_counts_failures_and_sessions(client, user):
    login(client, password="errada errada errada")
    login(client)
    j = client.get("/api/account/security").json()
    assert j["failed_logins_30d"] == 1
    assert j["open_sessions"] == 1
    assert j["two_factor"] is False


# ---------- exportar ----------

def test_export_has_no_secrets(client, user):
    login(client)
    r = client.get("/api/account/export")
    assert r.status_code == 200
    assert "attachment" in r.headers["content-disposition"]
    text = r.text
    j = r.json()
    assert j["account"]["email"] == "sebas@exemplo.pt"
    assert "password_hash" not in text and "token_hash" not in text and "$argon2" not in text
    assert len(j["sessions"]) == 1


# ---------- apagar ----------

def _second_admin(db):
    db.add(User(email="outro@exemplo.pt", name="Outro", password_hash=hash_password(PASSWORD), is_admin=True))
    db.commit()


def test_delete_needs_password_and_confirmation(client, user, db):
    _second_admin(db)
    login(client)
    h = csrf_headers(client)
    assert client.post("/api/account/delete", json={"password": PASSWORD, "confirm": "sim"}, headers=h).status_code == 422
    assert client.post("/api/account/delete", json={"password": "errada errada errada", "confirm": "APAGAR"}, headers=h).status_code == 400
    assert db.query(User).filter_by(email="sebas@exemplo.pt").count() == 1


def test_last_admin_cannot_delete_itself(client, user, db):
    login(client)
    r = client.post("/api/account/delete", json={"password": PASSWORD, "confirm": "APAGAR"}, headers=csrf_headers(client))
    assert r.status_code == 409
    assert db.query(User).count() == 1


def test_delete_removes_user_sessions_and_profile(client, user, db):
    _second_admin(db)
    login(client)
    h = csrf_headers(client)
    client.put("/api/account/profile", json={"position": "MC"}, headers=h)
    uid = user.id
    r = client.post("/api/account/delete", json={"password": PASSWORD, "confirm": "APAGAR"}, headers=h)
    assert r.status_code == 204
    db.expire_all()
    assert db.get(User, uid) is None
    assert db.query(AuthSession).filter_by(user_id=uid).count() == 0
    assert db.query(Profile).filter_by(user_id=uid).count() == 0
    # o registo de auditoria fica, sem ligação à conta
    assert db.query(AuditLog).filter_by(event="account_deleted").count() == 1
    assert db.query(AuditLog).filter_by(user_id=uid).count() == 0
    assert client.get("/api/auth/me").status_code == 401
