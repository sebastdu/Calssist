"""Upload dos treinos: retomável, sem duplicados nem buracos, e só com pedidos assinados."""
from __future__ import annotations

import hashlib
import hmac
import json
import secrets
import time

from app.models import Training
from app.routers.uploads import CHUNK_MAX, user_sessions_dir

from .conftest import csrf_headers, login
from .test_devices import pair


def call(client, method, path, device_id, key, body=b"", headers=None):
    """Pedido assinado, como o tracker o faz."""
    ts = str(int(time.time()))
    nonce = secrets.token_hex(16)
    canon = "\n".join(["CALSSIST-HMAC-SHA256", method, path, device_id, ts, nonce, hashlib.sha256(body).hexdigest()])
    sig = hmac.new(key, canon.encode(), hashlib.sha256).hexdigest()
    h = {"X-Device-Id": device_id, "X-Timestamp": ts, "X-Nonce": nonce, "X-Signature": sig, **(headers or {})}
    return client.request(method, path, content=body, headers=h)


def fake_csv(rows: int) -> bytes:
    lines = ["t_ms,utc,lat,lon,speed_kmh,sats,hdop"]
    for i in range(rows):
        lines.append(f"{i * 200},2026-12-15T18:00:{(i // 5) % 60:02d}.{(i % 5) * 20:02d}Z,39.6{i % 1000:06d},-8.4{i % 997:06d},{(i % 300) / 10:.2f},9,0.8")
    return ("\n".join(lines) + "\n").encode()


class Tracker:
    """Faz o mesmo que o firmware: cria a sessão, pergunta o offset, envia blocos, fecha."""

    def __init__(self, client, db, user):
        self.c = client
        self.id, self.key = pair(client, db, user)

    def base(self, n):
        return f"/api/devices/{self.id}/sessions/{n}"

    def create(self, n, meta=None):
        meta = meta or {"device": self.id, "session": n, "start_utc": "2026-12-15T18:00:00Z", "fw": "0.4"}
        return call(self.c, "POST", self.base(n), self.id, self.key, json.dumps(meta).encode())

    def head(self, n, name):
        return call(self.c, "HEAD", f"{self.base(n)}/files/{name}", self.id, self.key)

    def put(self, n, name, offset, chunk):
        return call(self.c, "PUT", f"{self.base(n)}/files/{name}", self.id, self.key, chunk,
                    {"X-Offset": str(offset), "Content-Type": "application/octet-stream"})

    def complete(self, n, files: dict[str, bytes]):
        body = {"files": {k: {"size": len(v), "sha256": hashlib.sha256(v).hexdigest()} for k, v in files.items()}}
        return call(self.c, "POST", f"{self.base(n)}/complete", self.id, self.key, json.dumps(body).encode())

    def upload(self, n, name, data, *, stop_after=None):
        """Envia a partir do offset que a API tiver. stop_after = número de blocos antes de "cair a ligação"."""
        off = int(self.head(n, name).headers["x-offset"])
        sent = 0
        while off < len(data):
            if stop_after is not None and sent >= stop_after:
                return off
            r = self.put(n, name, off, data[off:off + CHUNK_MAX])
            assert r.status_code in (200, 409), r.text
            off = int(r.headers["x-offset"])
            sent += 1
        return off


def stored(db, tracker, n, name):
    t = db.query(Training).filter_by(device_id=tracker.id, number=n).one()
    return (user_sessions_dir(t.user_id) / t.device_id / f"{n:06d}" / name).read_bytes()


# ---------- caminho normal ----------

def test_full_upload(client, db, user):
    tr = Tracker(client, db, user)
    gps, imu = fake_csv(12000), b"t_s,g_peak,g_mean\n" + b"1,1.20,1.01\n" * 7200
    assert len(gps) > 3 * CHUNK_MAX
    r = tr.create(1)
    assert r.status_code == 201 and r.json()["offsets"] == {"gps.csv": 0, "imu.csv": 0}
    tr.upload(1, "gps.csv", gps)
    tr.upload(1, "imu.csv", imu)
    r = tr.complete(1, {"gps.csv": gps, "imu.csv": imu})
    assert r.status_code == 200 and r.json()["state"] == "complete", r.text
    assert stored(db, tr, 1, "gps.csv") == gps and stored(db, tr, 1, "imu.csv") == imu
    t = db.query(Training).filter_by(device_id=tr.id, number=1).one()
    assert t.state == "complete" and t.bytes_total == len(gps) + len(imu) and t.start_utc == "2026-12-15T18:00:00Z"


def test_create_is_idempotent(client, db, user):
    tr = Tracker(client, db, user)
    assert tr.create(5).status_code == 201
    tr.put(5, "gps.csv", 0, b"abc")
    r = tr.create(5)
    assert r.status_code == 200 and r.json()["offsets"]["gps.csv"] == 3
    assert db.query(Training).filter_by(device_id=tr.id, number=5).count() == 1


# ---------- cortes e repetições ----------

def test_resume_after_connection_drop(client, db, user):
    tr = Tracker(client, db, user)
    data = fake_csv(20000)
    tr.create(2)
    off = tr.upload(2, "gps.csv", data, stop_after=3)           # a ligação cai depois de 3 blocos
    assert off == 3 * CHUNK_MAX
    assert int(tr.head(2, "gps.csv").headers["x-offset"]) == off  # a API sabe onde ficou
    tr.upload(2, "gps.csv", data)                                 # próxima sincronização: retoma
    assert tr.complete(2, {"gps.csv": data}).status_code == 200
    assert stored(db, tr, 2, "gps.csv") == data


def test_repeated_chunk_is_not_duplicated(client, db, user):
    """A resposta perdeu-se e o tracker reenvia o mesmo bloco: 409 com o offset certo, sem duplicar."""
    tr = Tracker(client, db, user)
    tr.create(3)
    assert tr.put(3, "gps.csv", 0, b"0123456789").status_code == 200
    r = tr.put(3, "gps.csv", 0, b"0123456789")
    assert r.status_code == 409 and r.headers["x-offset"] == "10" and r.json()["detail"]["error"] == "offset_mismatch"
    assert stored(db, tr, 3, "gps.csv") == b"0123456789"


def test_gap_is_refused(client, db, user):
    """Um bloco que deixaria um buraco é recusado."""
    tr = Tracker(client, db, user)
    tr.create(4)
    r = tr.put(4, "gps.csv", 100, b"x")
    assert r.status_code == 409 and r.headers["x-offset"] == "0"


def test_corrupted_file_is_reset(client, db, user):
    """O SHA-256 não bate: a API apaga o ficheiro e o tracker envia-o outra vez do início."""
    tr = Tracker(client, db, user)
    tr.create(6)
    tr.put(6, "gps.csv", 0, b"dados estragados")
    r = tr.complete(6, {"gps.csv": b"dados certinhos!"})
    assert r.status_code == 409 and r.json()["detail"]["error"] == "mismatch"
    assert tr.head(6, "gps.csv").headers["x-offset"] == "0"
    tr.put(6, "gps.csv", 0, b"dados certinhos!")
    assert tr.complete(6, {"gps.csv": b"dados certinhos!"}).status_code == 200


def test_complete_is_idempotent_and_closes(client, db, user):
    """O tracker não recebeu a resposta do complete e repete-o: 200 outra vez. Depois já não aceita blocos."""
    tr = Tracker(client, db, user)
    tr.create(7)
    tr.put(7, "gps.csv", 0, b"abc")
    assert tr.complete(7, {"gps.csv": b"abc"}).status_code == 200
    assert tr.complete(7, {"gps.csv": b"abc"}).status_code == 200
    r = tr.put(7, "gps.csv", 3, b"mais")
    assert r.status_code == 409 and r.json()["detail"]["error"] == "session_complete"
    assert tr.create(7).json()["state"] == "complete"


def test_undeclared_file_with_data_blocks_complete(client, db, user):
    tr = Tracker(client, db, user)
    tr.create(8)
    tr.put(8, "gps.csv", 0, b"abc")
    tr.put(8, "imu.csv", 0, b"xyz")
    r = tr.complete(8, {"gps.csv": b"abc"})
    assert r.status_code == 409 and "imu.csv" in r.json()["detail"]["files"]


# ---------- limites e segurança ----------

def test_only_known_file_names(client, db, user):
    tr = Tracker(client, db, user)
    tr.create(9)
    for name in ("meta.json", "x.csv", "..%2f..%2fcalssist.db", "gps.csv.bak", "GPS.CSV"):
        r = tr.put(9, name, 0, b"x")
        assert r.status_code in (401, 404), (name, r.status_code)
    r = call(client, "POST", f"/api/devices/{tr.id}/sessions/9/complete", tr.id, tr.key,
             json.dumps({"files": {"../../etc/passwd": {"size": 1, "sha256": "0" * 64}}}).encode())
    assert r.status_code == 404


def test_chunk_and_session_limits(client, db, user, monkeypatch):
    from app.routers import uploads

    tr = Tracker(client, db, user)
    tr.create(10)
    r = tr.put(10, "gps.csv", 0, b"x" * (CHUNK_MAX + 1))
    assert r.status_code == 413 and r.json()["detail"]["error"] == "chunk_too_large"
    monkeypatch.setattr(uploads, "SESSION_MAX", 100)
    assert tr.put(10, "gps.csv", 0, b"x" * 80).status_code == 200
    r = tr.put(10, "imu.csv", 0, b"y" * 30)
    assert r.status_code == 413 and r.json()["detail"]["error"] == "session_too_large"


def test_bad_session_numbers_and_meta(client, db, user):
    tr = Tracker(client, db, user)
    for n in ("0", "-1", "1000000", "abc"):
        r = call(client, "POST", f"/api/devices/{tr.id}/sessions/{n}", tr.id, tr.key, b"{}")
        assert r.status_code == 422, n
    assert tr.create(11, meta={"session": 12}).status_code == 422
    r = call(client, "POST", tr.base(11), tr.id, tr.key, b"[1,2]")
    assert r.status_code == 422
    r = call(client, "POST", tr.base(11), tr.id, tr.key, b"nao e json")
    assert r.status_code == 422


def test_needs_session_created_first(client, db, user):
    tr = Tracker(client, db, user)
    r = tr.put(99, "gps.csv", 0, b"x")
    assert r.status_code == 404 and r.json()["detail"]["error"] == "unknown_session"


def test_tracker_cannot_touch_another_trackers_session(client, db, user):
    a = Tracker(client, db, user)
    b = Tracker(client, db, user)
    a.create(1)
    a.put(1, "gps.csv", 0, b"do a")
    # b assina com a sua chave, mas pede a sessão do a no caminho
    r = call(client, "PUT", f"/api/devices/{a.id}/sessions/1/files/gps.csv", b.id, b.key, b"intruso", {"X-Offset": "4"})
    assert r.status_code == 401
    # e a sessão 1 do b é outra (não existe)
    assert b.put(1, "gps.csv", 4, b"intruso").status_code == 404
    assert stored(db, a, 1, "gps.csv") == b"do a"


def test_unsigned_or_tampered_requests_refused(client, db, user):
    tr = Tracker(client, db, user)
    tr.create(12)
    assert client.put(tr.base(12) + "/files/gps.csv", content=b"x", headers={"X-Offset": "0"}).status_code == 401
    # assinado para um corpo, enviado com outro
    ts, nonce = str(int(time.time())), secrets.token_hex(16)
    path = tr.base(12) + "/files/gps.csv"
    canon = "\n".join(["CALSSIST-HMAC-SHA256", "PUT", path, tr.id, ts, nonce, hashlib.sha256(b"bom").hexdigest()])
    sig = hmac.new(tr.key, canon.encode(), hashlib.sha256).hexdigest()
    r = client.put(path, content=b"mau", headers={"X-Device-Id": tr.id, "X-Timestamp": ts, "X-Nonce": nonce,
                                                  "X-Signature": sig, "X-Offset": "0"})
    assert r.status_code == 401


def test_revoked_tracker_cannot_upload(client, db, user):
    tr = Tracker(client, db, user)
    tr.create(13)
    login(client)
    assert client.delete(f"/api/trackers/{tr.id}", headers=csrf_headers(client)).status_code == 204
    assert tr.put(13, "gps.csv", 0, b"x").status_code == 401


# ---------- site ----------

def test_site_lists_own_trainings(client, db, user):
    tr = Tracker(client, db, user)
    tr.create(1)
    tr.put(1, "gps.csv", 0, b"abc")
    tr.complete(1, {"gps.csv": b"abc"})
    assert client.get("/api/trainings").status_code == 401
    login(client)
    lst = client.get("/api/trainings").json()
    assert [(t["number"], t["state"], t["bytes_total"]) for t in lst] == [(1, "complete", 3)]


def test_delete_account_removes_files(client, db, user):
    tr = Tracker(client, db, user)
    tr.create(1)
    tr.put(1, "gps.csv", 0, b"onde andei")
    folder = user_sessions_dir(user.id)
    assert folder.exists()
    user.is_admin = False   # o único admin não pode apagar a conta; aqui testa-se um utilizador normal
    db.commit()
    login(client)
    from .conftest import PASSWORD

    r = client.post("/api/account/delete", json={"password": PASSWORD, "confirm": "APAGAR"}, headers=csrf_headers(client))
    assert r.status_code == 204, r.text
    assert not folder.exists()                      # os CSV saíram do disco
    db.expire_all()
    assert db.query(Training).count() == 0          # e da base de dados


# ---------- métricas no fim do upload ----------

def test_metrics_computed_on_complete(client, db, user, tmp_path):
    import sys
    from pathlib import Path

    from app.models import Profile, TrainingMetrics

    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
    import synth_session

    db.add(Profile(user_id=user.id, weight_kg=72.0))
    db.commit()
    truth = synth_session.generate(tmp_path, number=1, minutes=30, seed=7)
    gps, imu = (tmp_path / "gps.csv").read_bytes(), (tmp_path / "imu.csv").read_bytes()

    tr = Tracker(client, db, user)
    tr.create(1, json.loads((tmp_path / "meta.json").read_text()))
    tr.upload(1, "gps.csv", gps)
    tr.upload(1, "imu.csv", imu)
    assert tr.complete(1, {"gps.csv": gps, "imu.csv": imu}).status_code == 200

    t = db.query(Training).filter_by(device_id=tr.id, number=1).one()
    row = db.get(TrainingMetrics, t.id)
    assert row is not None and abs(row.distance_m / truth["distance_m"] - 1) < 0.03

    login(client)
    lst = client.get("/api/trainings").json()
    assert lst[0]["summary"]["distance_m"] == row.distance_m and lst[0]["summary"]["kcal"] > 0
    assert lst[0]["metrics"] is None                       # a lista é leve; o detalhe tem tudo
    full = client.get(f"/api/trainings/{t.id}").json()
    assert full["metrics"]["zones"]["limits_kmh"] == [7.2, 14.4, 19.8, 25.2]


def test_other_user_cannot_read_training(client, db, user):
    from app.models import User
    from app.security.passwords import hash_password

    from .conftest import PASSWORD

    other = User(email="outro@exemplo.pt", name="Outro", password_hash=hash_password(PASSWORD))
    db.add(other)
    db.commit()
    tr = Tracker(client, db, other)
    tr.create(1)
    tr.put(1, "gps.csv", 0, b"t_ms,utc,lat,lon,speed_kmh,sats,hdop\n")
    tr.complete(1, {"gps.csv": b"t_ms,utc,lat,lon,speed_kmh,sats,hdop\n"})
    t = db.query(Training).filter_by(device_id=tr.id, number=1).one()
    login(client)   # sessão do sebas
    assert client.get(f"/api/trainings/{t.id}").status_code == 404
    assert client.get("/api/trainings").json() == []


def test_bad_gps_does_not_break_upload(client, db, user):
    """Ficheiro estragado: o upload fecha na mesma (as métricas ficam por calcular)."""
    tr = Tracker(client, db, user)
    tr.create(1)
    junk = b"isto nao e um csv\x00\xff"
    tr.put(1, "gps.csv", 0, junk)
    assert tr.complete(1, {"gps.csv": junk}).status_code == 200


# ---------- etiqueta e peladinha ----------

def test_mark_label_and_peladinha(client, db, user, tmp_path):
    from .helpers import upload_synth

    tr = Tracker(client, db, user)
    t, truth = upload_synth(client, db, tr, tmp_path, number=1, minutes=60, seed=3)
    pel = next(p for p in truth["phases"] if p["name"] == "peladinha")
    login(client)
    h = csrf_headers(client)
    r = client.patch(f"/api/trainings/{t.id}", json={"label": "jogo", "peladinha": {"start_s": pel["start_s"], "end_s": pel["end_s"]}}, headers=h)
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["label"] == "jogo" and d["peladinha"]["start_s"] == pel["start_s"]
    st = d["peladinha"]["stats"]
    assert st["d1_m"] > 0 and st["d2_m"] > 0 and st["ratio"] is not None and 0.3 < st["ratio"] < 3
    # mudar só a etiqueta não mexe na peladinha
    r = client.patch(f"/api/trainings/{t.id}", json={"label": "treino"}, headers=h)
    assert r.json()["label"] == "treino" and r.json()["peladinha"]["start_s"] == pel["start_s"]
    # tirar a marcação
    r = client.patch(f"/api/trainings/{t.id}", json={"peladinha": None}, headers=h)
    assert r.json()["peladinha"] is None


def test_peladinha_validation(client, db, user, tmp_path):
    from .helpers import upload_synth

    tr = Tracker(client, db, user)
    t, _ = upload_synth(client, db, tr, tmp_path, number=1, minutes=30, seed=4)
    login(client)
    h = csrf_headers(client)
    assert client.patch(f"/api/trainings/{t.id}", json={"peladinha": {"start_s": 100, "end_s": 200}}, headers=h).status_code == 422
    assert client.patch(f"/api/trainings/{t.id}", json={"peladinha": {"start_s": 600, "end_s": 9999}}, headers=h).status_code == 422
    assert client.patch(f"/api/trainings/{t.id}", json={"label": "corrida"}, headers=h).status_code == 422
    assert client.patch(f"/api/trainings/{t.id}", json={"label": "jogo"}).status_code == 403          # sem CSRF
    assert client.patch(f"/api/trainings/999999", json={"label": "jogo"}, headers=h).status_code == 404
