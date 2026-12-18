from __future__ import annotations

from fastapi.testclient import TestClient

from app import db as dbmod
from app.config import Settings, set_settings
from app.main import create_app
from app.models import User
from app.security.passwords import hash_password

from .conftest import PASSWORD


def test_production_cookies_and_no_docs(tmp_path):
    set_settings(Settings(data_dir=tmp_path, production=True, public_origin="https://testserver"))
    dbmod.init_engine(f"sqlite:///{(tmp_path / 'p.db').as_posix()}")
    s = dbmod.session_scope()
    s.add(User(email="sebas@exemplo.pt", name="Sebas", password_hash=hash_password(PASSWORD)))
    s.commit()
    with TestClient(create_app(init_db=False), base_url="https://testserver") as c:
        assert c.get("/api/docs").status_code == 404
        assert c.get("/api/openapi.json").status_code == 404
        r = c.get("/api/auth/csrf")
        csrf = c.cookies.get("__Host-calssist_csrf")
        assert csrf and "Secure" in r.headers["set-cookie"]
        r = c.post("/api/auth/login", json={"email": "sebas@exemplo.pt", "password": PASSWORD},
                   headers={"X-CSRF-Token": csrf, "Origin": "https://testserver"})
        assert r.status_code == 200
        sess = next(h for h in r.headers.get_list("set-cookie") if h.startswith("__Host-calssist_session="))
        assert "Secure" in sess and "HttpOnly" in sess and "Domain" not in sess and "Path=/" in sess
        assert "max-age=31536000" in r.headers["strict-transport-security"]


def test_trust_proxy_uses_rightmost_forwarded_ip(tmp_path):
    from app.deps import client_ip
    from starlette.requests import Request

    set_settings(Settings(data_dir=tmp_path, trust_proxy=True))
    scope = {"type": "http", "headers": [(b"x-forwarded-for", b"6.6.6.6, 203.0.113.20")], "client": ("172.17.0.1", 1234)}
    # o cliente pode inventar o primeiro IP; o último é o que o proxy acrescentou
    assert client_ip(Request(scope)) == "203.0.113.20"
    set_settings(Settings(data_dir=tmp_path, trust_proxy=False))
    assert client_ip(Request(scope)) == "172.17.0.1"
