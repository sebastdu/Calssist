from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app import db as dbmod
from app.config import Settings, set_settings
from app.main import create_app


@pytest.fixture()
def site_client(tmp_path):
    site = tmp_path / "dist"
    (site / "app").mkdir(parents=True)
    (site / "assets").mkdir()
    (site / "index.html").write_text("<h1>landing</h1>")
    (site / "app" / "index.html").write_text("<h1>dashboard</h1>")
    (site / "assets" / "x.js").write_text("console.log(1)")
    (tmp_path / "segredo.txt").write_text("não devia sair")
    set_settings(Settings(data_dir=tmp_path, static_dir=site, public_origin="http://testserver"))
    dbmod.init_engine(f"sqlite:///{(tmp_path / 't.db').as_posix()}")
    with TestClient(create_app(init_db=False)) as c:
        yield c


def test_landing_and_assets(site_client):
    assert "landing" in site_client.get("/").text
    assert site_client.get("/assets/x.js").status_code == 200


def test_spa_fallback(site_client):
    for path in ["/app/", "/app/sessao/t12", "/app/dia/2026-11-13"]:
        r = site_client.get(path)
        assert r.status_code == 200 and "dashboard" in r.text


def test_no_path_traversal(site_client):
    for path in ["/app/../../segredo.txt", "/app/..%2f..%2fsegredo.txt", "/../segredo.txt", "/%2e%2e/segredo.txt"]:
        r = site_client.get(path)
        assert "não devia sair" not in r.text


def test_api_not_swallowed_by_site(site_client):
    assert site_client.get("/api/nada").status_code == 404
    assert site_client.get("/api/health").json() == {"status": "ok"}
