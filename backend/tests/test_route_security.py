"""Auditoria das rotas: o que um script com uma wordlist (gobuster, ffuf, dirsearch) conseguiria fazer.

Ideia: saber que uma rota existe não pode chegar para a usar. Por isso:
  1. TODAS as rotas /api/... (incluindo as que se criarem no futuro) são chamadas sem sessão;
     só as da lista PUBLIC podem responder 2xx. Uma rota nova sem proteção faz este teste falhar.
  2. As rotas de administração, com sessão de um utilizador normal, respondem 404 (nem revelam que existem).
  3. Caminhos típicos de wordlists (.env, .git, base de dados, /docs, ../) não devolvem nada sensível.
"""
from __future__ import annotations

import re
import secrets

import pytest
from fastapi.routing import APIRoute
from fastapi.testclient import TestClient

from app import db as dbmod
from app.config import Settings, set_settings
from app.main import create_app
from app.models import Base, User
from app.security.passwords import hash_password

PASSWORD = "cavalo bateria agrafo correto"
ORIGIN = "https://calssist.test"

# as únicas rotas que respondem sem sessão (e cada uma tem a sua proteção própria)
PUBLIC = {
    ("GET", "/api/health"),            # só {"status":"ok"}
    ("GET", "/api/auth/csrf"),         # dá o cookie CSRF
    ("GET", "/api/auth/status"),       # só diz se há sessão (sem email nem id)
    ("POST", "/api/auth/login"),       # palavra-passe + bloqueio por falhas
    ("POST", "/api/auth/register"),    # só com convite válido
    ("POST", "/api/auth/logout"),      # sem sessão não há nada para terminar: só limpa cookies (e exige CSRF)
    ("GET", "/api/devices/time"),      # hora do servidor
    ("POST", "/api/devices/pair"),     # só com código de 6 dígitos válido + bloqueio por IP
}

SECRET = "NAO-DEVIA-APARECER-" + secrets.token_hex(8)


@pytest.fixture()
def prod(tmp_path):
    """App como em produção: HTTPS, cookies __Host-, sem /docs, com o site servido pelo FastAPI."""
    site = tmp_path / "site"
    (site / "app").mkdir(parents=True)
    (site / "index.html").write_text("<html>landing</html>")
    (site / "app" / "index.html").write_text("<html>dashboard</html>")
    data = tmp_path / "data"
    data.mkdir()
    (data / "calssist.db").write_text(SECRET)          # "base de dados" fora da pasta do site
    (tmp_path / "secret.txt").write_text(SECRET)        # ficheiro ao lado do site, para testar ../
    (tmp_path / ".env").write_text("CALSSIST_MASTER_KEY=" + SECRET)

    s = Settings(data_dir=data, production=True, public_origin=ORIGIN, static_dir=site,
                 master_key="A" * 43)
    set_settings(s)
    engine = dbmod.init_engine(f"sqlite:///{(tmp_path / 'test.db').as_posix()}")
    Base.metadata.create_all(engine)
    db = dbmod.session_scope()
    db.add_all([
        User(email="admin@exemplo.pt", name="Admin", password_hash=hash_password(PASSWORD), is_admin=True),
        User(email="normal@exemplo.pt", name="Normal", password_hash=hash_password(PASSWORD), is_admin=False),
    ])
    db.commit()
    app = create_app(init_db=False)
    yield app
    db.close()
    engine.dispose()


def _client(app) -> TestClient:
    return TestClient(app, base_url=ORIGIN)


def _csrf(c: TestClient) -> dict[str, str]:
    c.get("/api/auth/csrf")
    token = c.cookies.get("__Host-calssist_csrf") or c.cookies.get("calssist_csrf")
    assert token
    return {"X-CSRF-Token": token, "Origin": ORIGIN}


def _login(c: TestClient, email: str) -> dict[str, str]:
    h = _csrf(c)
    r = c.post("/api/auth/login", json={"email": email, "password": PASSWORD}, headers=h)
    assert r.status_code == 200, r.text
    return _csrf(c)


def _flat_routes(routes):
    """As versões recentes do FastAPI guardam cada include_router como um objeto à parte
    (_IncludedRouter); as rotas verdadeiras estão em original_router.routes."""
    for r in routes:
        inner = getattr(r, "original_router", None)
        if inner is not None:
            yield from _flat_routes(inner.routes)
        else:
            yield r


def _api_routes(app):
    """Todas as rotas da API, com os parâmetros do caminho preenchidos com valores plausíveis."""
    for r in _flat_routes(app.routes):
        if not isinstance(r, APIRoute) or not r.path.startswith("/api/") or "{rest:path}" in r.path:
            continue
        path = re.sub(r"\{device_id\}", "trk-AAAAAAAA", r.path)
        path = re.sub(r"\{[^}]+\}", "1", path)
        methods = r.methods - {"OPTIONS"}
        if "GET" in methods:
            methods = methods - {"HEAD"}   # o HEAD automático de um GET é o mesmo que o GET
        for m in sorted(methods):
            yield m, r.path, path


def test_route_inventory_is_known(prod):
    """Lista o que existe. Se aparecer uma rota nova, este teste lembra de a rever."""
    routes = {(m, p) for m, p, _ in _api_routes(prod)}
    assert len(routes) >= 20
    for pub in PUBLIC:
        assert pub in routes, f"rota pública desaparecida: {pub}"


@pytest.mark.parametrize("with_csrf", [False, True])
def test_every_protected_route_refuses_without_session(prod, with_csrf):
    c = _client(prod)
    h = _csrf(c) if with_csrf else {}
    leaks = []
    for method, template, path in _api_routes(prod):
        if (method, template) in PUBLIC:
            continue
        r = c.request(method, path, json={}, headers=h)
        if r.status_code < 400 or r.status_code >= 500:
            leaks.append(f"{method} {template} -> {r.status_code}")
        # sem CSRF, as escritas têm de ser recusadas por CSRF ou sessão; com CSRF, pela sessão/assinatura
        assert r.status_code in (401, 403, 404, 405), f"{method} {template} -> {r.status_code} {r.text[:120]}"
    assert not leaks, leaks


def test_admin_routes_hidden_from_normal_user(prod):
    c = _client(prod)
    h = _login(c, "normal@exemplo.pt")
    for method, template, path in _api_routes(prod):
        if not template.startswith("/api/admin/"):
            continue
        r = c.request(method, path, json={"days": 7}, headers=h)
        assert r.status_code == 404, f"{method} {template} -> {r.status_code}"


def test_admin_routes_work_for_admin(prod):
    c = _client(prod)
    h = _login(c, "admin@exemplo.pt")
    assert c.get("/api/admin/invites", headers=h).status_code == 200


def test_device_routes_need_signature_even_with_session(prod):
    """Ter sessão no site não chega para fingir ser um tracker."""
    c = _client(prod)
    h = _login(c, "admin@exemplo.pt")
    r = c.post("/api/devices/trk-AAAAAAAA/ping", json={}, headers=h)
    assert r.status_code == 401 and r.json()["detail"]["error"] == "unauthorized"   # em produção: erro genérico


WORDLIST = [
    "/api/docs", "/api/openapi.json", "/docs", "/openapi.json", "/redoc", "/api/redoc",
    "/.env", "/.git/config", "/.git/HEAD", "/calssist.db", "/data/calssist.db", "/app.db", "/backup.zip",
    "/admin", "/api/admin", "/api/admin/users", "/api/users", "/api/debug", "/server-status", "/phpmyadmin",
    "/app/../secret.txt", "/app/..%2fsecret.txt", "/app/%2e%2e/secret.txt", "/app/%2e%2e%2fsecret.txt",
    "/app/..%2f..%2fdata/calssist.db", "/..%2fsecret.txt", "/%2e%2e/secret.txt", "/app/....//secret.txt",
    "/app/%252e%252e/secret.txt", "/app//etc/passwd", "/app/..\\secret.txt", "/static/../secret.txt",
    "/app/../.env", "/app/%2e%2e/.env", "/api/../secret.txt", "/api/%2e%2e/secret.txt",
]


@pytest.mark.parametrize("path", WORDLIST)
def test_wordlist_paths_leak_nothing(prod, path):
    c = _client(prod)
    r = c.get(path)
    assert SECRET not in r.text, f"{path} devolveu conteúdo privado"
    assert "openapi" not in r.text.lower() and "swagger" not in r.text.lower(), f"{path} mostra o mapa da API"
    # ou não existe, ou é a página do site (o React trata das rotas /app/...)
    assert r.status_code in (200, 400, 404, 405) and (r.status_code != 200 or "<html>" in r.text), (path, r.status_code)


def test_other_users_data_is_unreachable(prod):
    """IDOR: com sessão, mexer em ids de outra pessoa dá 404 (como se não existissem)."""
    from app.models import AuthSession  # noqa: F401  (só para garantir que o modelo existe)

    a = _client(prod)
    ha = _login(a, "admin@exemplo.pt")
    a.post("/api/trackers/pairing-code", headers=ha)
    sessions_a = a.get("/api/auth/sessions").json()

    b = _client(prod)
    hb = _login(b, "normal@exemplo.pt")
    for s in sessions_a:
        assert b.delete(f"/api/auth/sessions/{s['id']}", headers=hb).status_code == 404
    assert a.get("/api/auth/me").status_code == 200   # a sessão do admin continua viva


# ---------- páginas fora do /api ----------

@pytest.mark.parametrize("path", ["/qualquercoisa", "/.env", "/admin", "/wp-login.php", "/%2e%2e/secret.txt", "/pasta/inexistente.html"])
def test_unknown_pages_redirect_home(prod, path):
    r = _client(prod).get(path, follow_redirects=False)
    assert r.status_code == 302 and r.headers["location"] == "/"


def test_real_pages_still_served(prod):
    c = _client(prod)
    assert c.get("/", follow_redirects=False).text == "<html>landing</html>"
    assert c.get("/app/dia/2026-12-14", follow_redirects=False).text == "<html>dashboard</html>"   # rotas do React


def test_api_keeps_real_errors(prod):
    """O /api não redireciona: o site e o tracker precisam dos códigos de erro."""
    c = _client(prod)
    r = c.get("/api/naoexiste", follow_redirects=False)
    assert r.status_code == 404 and r.headers["content-type"].startswith("application/json")
    assert c.get("/api/auth/me", follow_redirects=False).status_code == 401


def test_unknown_page_post_is_not_redirected(prod):
    """Só GET/HEAD vão para a página inicial; outros métodos fora do /api são recusados."""
    r = _client(prod).post("/qualquercoisa", follow_redirects=False)
    assert r.status_code in (404, 405)


def test_chunked_body_cannot_bypass_size_limit(prod):
    """Sem Content-Length ("Transfer-Encoding: chunked") o limite também conta (antes lia 20 MB para a memória)."""
    def gen(kb):
        for _ in range(kb):
            yield b"x" * 1024
    c = _client(prod)
    r = c.post("/api/auth/login", content=gen(200), headers={"Content-Type": "application/json"})
    assert r.status_code == 413
    r2 = c.post("/api/auth/login", content=gen(1), headers={"Content-Type": "application/json"})
    assert r2.status_code != 413   # pequeno passa o limite (e falha por outro motivo)


# ---------- valores manipulados nos pedidos ----------

def test_cannot_make_yourself_admin(prod):
    """Mass assignment: campos a mais no corpo (is_admin, user_id, email) são recusados, não ignorados em silêncio."""
    c = _client(prod)
    h = _login(c, "normal@exemplo.pt")
    for extra in ({"is_admin": True}, {"user_id": 1}, {"email": "admin@exemplo.pt"}, {"id": 1}):
        r = c.put("/api/account/profile", json={"card_name": "X", **extra}, headers=h)
        assert r.status_code == 422, (extra, r.status_code)
    assert c.get("/api/auth/me").json()["is_admin"] is False
    assert c.get("/api/admin/invites").status_code == 404


def test_identity_comes_only_from_the_session(prod):
    """Pôr o id ou o email de outra pessoa na query ou nos headers não muda quem és."""
    c = _client(prod)
    _login(c, "normal@exemplo.pt")
    for q in ("?user_id=1", "?id=1", "?email=admin@exemplo.pt", "?is_admin=true"):
        assert c.get("/api/auth/me" + q).json()["email"] == "normal@exemplo.pt"
    r = c.get("/api/auth/me", headers={"X-User-Id": "1", "X-Forwarded-User": "admin@exemplo.pt"})
    assert r.json()["email"] == "normal@exemplo.pt"


def test_guessing_ids_gives_nothing(prod):
    """Percorrer ids (1, 2, 3…, enormes, negativos, texto) em rotas com id: só 404/422, nunca dados nem erro 500."""
    other = _client(prod)
    _login(other, "admin@exemplo.pt")   # a sessão do admin fica com o id 1
    c = _client(prod)
    h = _login(c, "normal@exemplo.pt")
    mine = {str(x["id"]) for x in c.get("/api/auth/sessions").json()}
    for i in ("1", "2", "3", "999999", "-1", "0", "99999999999999999999999", "abc", "1;DROP TABLE users", "' OR '1'='1"):
        if i not in mine:   # apagar a própria sessão é só fazer logout (legítimo)
            assert c.delete(f"/api/auth/sessions/{i}", headers=h).status_code in (404, 422), i
        assert c.delete(f"/api/admin/invites/{i}", headers=h).status_code in (404, 422), i
        assert c.patch(f"/api/trackers/{i}", json={"name": "x"}, headers=h).status_code in (404, 422), i
    assert c.get("/api/auth/me").status_code == 200       # a sessão continua válida
    assert other.get("/api/auth/me").status_code == 200   # e a do admin também (não foi apagada)


@pytest.mark.parametrize("value", [
    "' OR '1'='1", "admin@exemplo.pt'--", "\"; DROP TABLE users; --", "${7*7}", "{{7*7}}", "<script>alert(1)</script>",
    "../../etc/passwd", "\x00", "a" * 5000, "😀" * 100,
])
def test_hostile_values_are_rejected_cleanly(prod, value):
    """Injeção (SQL, templates, scripts, caminhos): nunca entra, nunca dá erro 500, nunca devolve dados."""
    c = _client(prod)
    h = _csrf(c)
    r = c.post("/api/auth/login", json={"email": value, "password": value}, headers=h)
    assert r.status_code in (401, 422, 429), r.status_code
    r = c.post("/api/devices/pair", json={"code": value, "key": value})
    assert r.status_code in (401, 422, 429), r.status_code
    from urllib.parse import quote
    r = c.post(f"/api/devices/{quote(value[:40], safe='')}/ping", json={})
    assert r.status_code in (401, 404, 405, 422), r.status_code


def test_forged_session_cookie_is_useless(prod):
    """Inventar ou alterar o cookie de sessão não dá acesso."""
    c = _client(prod)
    _login(c, "normal@exemplo.pt")
    real = c.cookies.get("__Host-calssist_session")
    for fake in ("1", "admin", real[:-1] + ("A" if real[-1] != "A" else "B"), real + "x", "' OR 1=1 --"):
        d = _client(prod)
        d.cookies.set("__Host-calssist_session", fake)
        assert d.get("/api/auth/me").status_code == 401, fake
