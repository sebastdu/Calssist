from __future__ import annotations

import hashlib
import hmac
import json
import secrets
import time

import pytest

from app.models import Device, PairingCode
from app.routers.devices import create_pairing_code
from app.security import device_auth as da

from .conftest import csrf_headers, login


# ---------- ajudas: fazem o que o tracker faz ----------

def pair(client, db, user, key: bytes | None = None):
    code, _ = create_pairing_code(db, user)
    db.commit()
    key = key or secrets.token_bytes(32)
    r = client.post("/api/devices/pair", json={"code": code, "key": key.hex(), "hw": "XIAO-ESP32C3", "fw": "0.3"})
    assert r.status_code == 201, r.text
    return r.json()["device_id"], key


def signed(client, method, path, device_id, key, body=b"", *, ts=None, nonce=None, sig=None, send_body=None):
    ts = str(int(time.time()) if ts is None else ts)
    nonce = nonce or secrets.token_hex(16)
    canon = "\n".join(["CALSSIST-HMAC-SHA256", method, path, device_id, ts, nonce, hashlib.sha256(body).hexdigest()])
    sig = sig or hmac.new(key, canon.encode(), hashlib.sha256).hexdigest()
    headers = {"X-Device-Id": device_id, "X-Timestamp": ts, "X-Nonce": nonce, "X-Signature": sig}
    return client.request(method, path, content=body if send_body is None else send_body, headers=headers)


def err(r) -> str:
    return r.json()["detail"]["error"]


# ---------- vetor de teste (o ESP tem de dar o mesmo) ----------

def test_known_vector():
    key = bytes(range(32))
    canon = da.canonical_string("POST", "/api/devices/trk-TEST2345/ping", "trk-TEST2345", "1797206400", "0123456789abcdef",
                                da.body_sha256(b'{"hello":"calssist"}'))
    # valor fixo, também no README e no fake_tracker: se mudar, o firmware deixa de bater certo
    # (confirmado à parte com: openssl dgst -sha256 -mac HMAC -macopt hexkey:0001...1f)
    assert da.sign(key, canon) == "16771c80a9e7f650746351e0099e15d65905e04377035cbe6550976d8b29d3cc"


# ---------- emparelhar ----------

def test_pair_ok_and_key_encrypted(client, db, user):
    device_id, key = pair(client, db, user)
    dev = db.get(Device, device_id)
    assert dev.user_id == user.id and dev.hw == "XIAO-ESP32C3"
    assert key.hex() not in dev.key_enc and da.decrypt_key(device_id, dev.key_enc) == key


def test_pairing_code_single_use(client, db, user):
    code, _ = create_pairing_code(db, user)
    db.commit()
    body = {"code": code, "key": secrets.token_hex(32)}
    assert client.post("/api/devices/pair", json=body).status_code == 201
    r = client.post("/api/devices/pair", json={**body, "key": secrets.token_hex(32)})
    assert r.status_code == 401 and err(r) == "bad_code"


def test_pairing_code_expires(client, db, user):
    code, pc = create_pairing_code(db, user)
    pc.expires_at = pc.created_at
    db.commit()
    r = client.post("/api/devices/pair", json={"code": code, "key": secrets.token_hex(32)})
    assert r.status_code == 401 and err(r) == "bad_code"


def test_new_code_invalidates_old(client, db, user):
    old, _ = create_pairing_code(db, user)
    create_pairing_code(db, user)
    db.commit()
    r = client.post("/api/devices/pair", json={"code": old, "key": secrets.token_hex(32)})
    assert r.status_code == 401


def test_pair_rejects_bad_key(client, db, user):
    code, _ = create_pairing_code(db, user)
    db.commit()
    assert client.post("/api/devices/pair", json={"code": code, "key": "abc"}).status_code == 422


def test_pair_bruteforce_blocked_per_ip(client, db, user):
    for i in range(10):
        client.post("/api/devices/pair", json={"code": f"{i:06d}", "key": secrets.token_hex(32)})
    code, _ = create_pairing_code(db, user)
    db.commit()
    r = client.post("/api/devices/pair", json={"code": code, "key": secrets.token_hex(32)})
    assert r.status_code == 429 and err(r) == "too_many_failures"


# ---------- pedidos assinados ----------

def test_ping_ok(client, db, user):
    device_id, key = pair(client, db, user)
    body = json.dumps({"bat_mv": 3987}).encode()
    r = signed(client, "POST", f"/api/devices/{device_id}/ping", device_id, key, body)
    assert r.status_code == 200, r.text
    assert r.json()["ok"] is True and r.json()["body_sha256"] == hashlib.sha256(body).hexdigest()
    assert abs(int(r.headers["x-server-time"]) - time.time()) < 5


def test_ping_empty_body(client, db, user):
    device_id, key = pair(client, db, user)
    assert signed(client, "POST", f"/api/devices/{device_id}/ping", device_id, key).status_code == 200


def test_wrong_key(client, db, user):
    device_id, _ = pair(client, db, user)
    r = signed(client, "POST", f"/api/devices/{device_id}/ping", device_id, secrets.token_bytes(32), b"{}")
    assert r.status_code == 401 and err(r) == "bad_signature"
    # fora de produção mostra o texto canónico, para comparar com o Serial do ESP
    assert r.json()["detail"]["debug"]["canonical"].startswith("CALSSIST-HMAC-SHA256\nPOST\n")


def test_tampered_body(client, db, user):
    device_id, key = pair(client, db, user)
    r = signed(client, "POST", f"/api/devices/{device_id}/ping", device_id, key, b'{"a":1}', send_body=b'{"a":2}')
    assert r.status_code == 401 and err(r) == "bad_signature"


def test_clock_skew(client, db, user):
    device_id, key = pair(client, db, user)
    r = signed(client, "POST", f"/api/devices/{device_id}/ping", device_id, key, ts=int(time.time()) + 600)
    assert r.status_code == 401 and err(r) == "bad_timestamp"
    assert r.json()["detail"]["debug"]["skew_s"] >= 599


def test_replayed_nonce(client, db, user):
    device_id, key = pair(client, db, user)
    nonce = secrets.token_hex(16)
    assert signed(client, "POST", f"/api/devices/{device_id}/ping", device_id, key, nonce=nonce).status_code == 200
    r = signed(client, "POST", f"/api/devices/{device_id}/ping", device_id, key, nonce=nonce)
    assert r.status_code == 401 and err(r) == "replayed_nonce"


def test_missing_headers(client, db, user):
    device_id, _ = pair(client, db, user)
    r = client.post(f"/api/devices/{device_id}/ping", content=b"{}")
    assert r.status_code == 401 and err(r) == "missing_headers"


def test_device_id_must_match_path(client, db, user):
    a, key_a = pair(client, db, user)
    b, _ = pair(client, db, user)
    r = signed(client, "POST", f"/api/devices/{b}/ping", a, key_a)
    assert r.status_code == 401 and err(r) == "device_mismatch"


def test_revoked_device(client, db, user):
    device_id, key = pair(client, db, user)
    login(client)
    assert client.delete(f"/api/trackers/{device_id}", headers=csrf_headers(client)).status_code == 204
    r = signed(client, "POST", f"/api/devices/{device_id}/ping", device_id, key)
    assert r.status_code == 401 and err(r) == "unknown_device"


def test_bad_signatures_block_ip(client, db, user):
    device_id, key = pair(client, db, user)
    for _ in range(10):
        signed(client, "POST", f"/api/devices/{device_id}/ping", device_id, key, sig="0" * 64)
    r = signed(client, "POST", f"/api/devices/{device_id}/ping", device_id, key)
    assert r.status_code == 429


def test_device_body_limit(client, db, user):
    device_id, key = pair(client, db, user)
    big = b"x" * (41 * 1024)
    r = signed(client, "POST", f"/api/devices/{device_id}/ping", device_id, key, big)
    assert r.status_code == 413


# ---------- site ----------

def test_site_pairing_and_list(client, db, user):
    login(client)
    h = csrf_headers(client)
    r = client.post("/api/trackers/pairing-code", headers=h)
    assert r.status_code == 201 and len(r.json()["code"]) == 6
    r2 = client.post("/api/devices/pair", json={"code": r.json()["code"], "key": secrets.token_hex(32), "hw": "XIAO"})
    assert r2.status_code == 201
    lst = client.get("/api/trackers").json()
    assert [t["id"] for t in lst] == [r2.json()["device_id"]] and lst[0]["name"] == "Tracker 1"
    assert client.patch(f"/api/trackers/{lst[0]['id']}", json={"name": "Costas"}, headers=h).json()["name"] == "Costas"


def test_site_needs_login_and_csrf(client, db, user):
    assert client.get("/api/trackers").status_code == 401
    login(client)
    assert client.post("/api/trackers/pairing-code").status_code == 403


def test_other_users_tracker_is_404(client, db, user):
    from app.models import User
    from app.security.passwords import hash_password

    other = User(email="amigo@exemplo.pt", name="Amigo", password_hash=hash_password("outra frase muito longa"))
    db.add(other)
    db.commit()
    device_id, _ = pair(client, db, other)
    login(client)
    assert client.delete(f"/api/trackers/{device_id}", headers=csrf_headers(client)).status_code == 404


def test_production_hides_debug(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient

    from app import db as dbmod
    from app.config import Settings, set_settings
    from app.main import create_app
    from app.models import User

    set_settings(Settings(data_dir=tmp_path, production=True, public_origin="https://testserver",
                          master_key=da.base64.urlsafe_b64encode(bytes(32)).decode()))
    dbmod.init_engine(f"sqlite:///{(tmp_path / 'p.db').as_posix()}")
    s = dbmod.session_scope()
    u = User(email="a@b.pt", name="A", password_hash="x")
    s.add(u)
    s.commit()
    with TestClient(create_app(init_db=False), base_url="https://testserver") as c:
        device_id, key = pair(c, s, u)
        r = signed(c, "POST", f"/api/devices/{device_id}/ping", device_id, secrets.token_bytes(32))
        assert r.status_code == 401 and "debug" not in r.json()["detail"]
        # em produção, assinatura errada, tracker inexistente e headers em falta são indistinguíveis
        r2 = signed(c, "POST", "/api/devices/trk-ZZZZZZZZ/ping", "trk-ZZZZZZZZ", secrets.token_bytes(32))
        r3 = c.post(f"/api/devices/{device_id}/ping", content=b"{}")
        for x in (r, r2, r3):
            d = x.json()["detail"]
            assert x.status_code == 401 and d["error"] == "unauthorized" and d["message"] == "Pedido não autorizado."
        # mas o próprio tracker (com a chave certa) continua a receber bad_timestamp, para acertar o relógio
        r4 = signed(c, "POST", f"/api/devices/{device_id}/ping", device_id, key, ts=int(time.time()) + 900)
        assert r4.json()["detail"]["error"] == "bad_timestamp"


def test_production_without_master_key_refuses(tmp_path):
    from app.config import Settings, set_settings

    set_settings(Settings(data_dir=tmp_path, production=True, master_key=None))
    with pytest.raises(RuntimeError):
        da.encrypt_key("trk-AAAAAAAA", bytes(32))
