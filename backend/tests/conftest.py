from __future__ import annotations

import os
import tempfile
from collections.abc import Iterator

import pytest

# antes de importar a app: base de dados temporária
os.environ.setdefault("CALSSIST_DATA_DIR", tempfile.mkdtemp(prefix="calssist-test-"))
os.environ["CALSSIST_PUBLIC_ORIGIN"] = "http://testserver"

from fastapi.testclient import TestClient  # noqa: E402

from app import db as dbmod  # noqa: E402
from app.config import Settings, set_settings  # noqa: E402
from app.main import create_app  # noqa: E402
from app.models import Base, User  # noqa: E402
from app.routers.admin import create_invite  # noqa: E402
from app.security.passwords import hash_password  # noqa: E402

PASSWORD = "cavalo bateria agrafo correto"


@pytest.fixture()
def settings(tmp_path) -> Settings:
    s = Settings(data_dir=tmp_path, public_origin="http://testserver")
    set_settings(s)
    return s


@pytest.fixture()
def app(settings):
    engine = dbmod.init_engine(f"sqlite:///{tmp_path_db(settings)}")
    Base.metadata.create_all(engine)
    yield create_app(init_db=False)
    engine.dispose()


def tmp_path_db(s: Settings) -> str:
    return (s.data_dir / "test.db").as_posix()


@pytest.fixture()
def db(app):
    s = dbmod.session_scope()
    yield s
    s.close()


@pytest.fixture()
def client(app) -> Iterator[TestClient]:
    with TestClient(app, base_url="http://testserver") as c:
        yield c


@pytest.fixture()
def user(db) -> User:
    u = User(email="sebas@exemplo.pt", name="Sebas", password_hash=hash_password(PASSWORD), is_admin=True)
    db.add(u)
    db.commit()
    return u


def csrf_headers(client: TestClient) -> dict[str, str]:
    """Faz o que o site faz: pede o cookie CSRF e devolve-o no header."""
    client.get("/api/auth/csrf")
    token = client.cookies.get("calssist_csrf")
    assert token
    return {"X-CSRF-Token": token, "Origin": "http://testserver"}


def login(client: TestClient, email: str = "sebas@exemplo.pt", password: str = PASSWORD):
    return client.post("/api/auth/login", json={"email": email, "password": password}, headers=csrf_headers(client))


def make_invite(db, email: str | None = None) -> str:
    _, code = create_invite(db, created_by=None, email=email, note=None, days=7)
    db.commit()
    return code
