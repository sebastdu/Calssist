"""Junção automática (falha a meio do treino), separar/juntar, dias, recordes e evolução."""
from __future__ import annotations

from datetime import date, datetime, timezone

from app import card as C
from app import days as D
from app.models import Training, TrainingMetrics

from .conftest import csrf_headers, login
from .helpers import upload_synth
from .test_uploads import Tracker


def at(h: int, m: int = 0, day: int = 14) -> datetime:
    return datetime(2026, 12, day, h, m, tzinfo=timezone.utc)


def up(client, db, user, tmp_path, n, start, minutes=30, tr=None):
    tr = tr or Tracker(client, db, user)
    t, truth = upload_synth(client, db, tr, tmp_path / f"s{n}", number=n, minutes=minutes, seed=n, start=start)
    return t, truth, tr


def metrics_of(db, t):
    db.expire_all()
    return D.json.loads(db.get(TrainingMetrics, t.id).data)


def test_failure_mid_training_gives_one_training(client, db, user, tmp_path):
    t1, tr1, tr = up(client, db, user, tmp_path, 1, at(18, 0), 30)      # 18:00–18:30
    m1 = metrics_of(db, t1)
    t2, tr2, _ = up(client, db, user, tmp_path, 2, at(18, 40), 30, tr)  # 18:40–19:10: o tracker reiniciou
    db.expire_all()
    t1, t2 = db.get(Training, t1.id), db.get(Training, t2.id)
    assert t1.merged_into is None and t2.merged_into == t1.id
    m = metrics_of(db, t1)
    # um treino só: distância das duas partes, duração sem contar a pausa de 10 min
    assert abs(m["distance_m"] - (m1["distance_m"] + metrics_of(db, t2)["distance_m"])) < 0.03 * m["distance_m"]
    assert 59 * 60 <= m["duration_s"] <= 61 * 60
    parts = D.parts_of(t1)
    assert [p["training_id"] for p in parts] == [t1.id, t2.id] and parts[1]["pause_s"] == 600
    # o dia, a lista e o cartão veem 1 treino
    days = D.days(db, user.id)
    assert len(days) == 1 and days[0]["totals"]["trainings"] == 1
    login(client)
    assert [t["id"] for t in client.get("/api/trainings").json()] == [t1.id]
    assert len(client.get("/api/trainings?all=true").json()) == 2
    assert C.build(db, user.id, today=date(2026, 12, 14))["weeks"][-1]["sessions"] == 1


def test_far_apart_or_other_day_are_separate(client, db, user, tmp_path):
    t1, _, tr = up(client, db, user, tmp_path, 1, at(10, 0), 30)
    t2, _, _ = up(client, db, user, tmp_path, 2, at(18, 0), 30, tr)     # mesmo dia, 7 h depois
    t3, _, _ = up(client, db, user, tmp_path, 3, at(18, 0, 15), 30, tr)
    db.expire_all()
    assert all(db.get(Training, t.id).merged_into is None for t in (t1, t2, t3))
    days = D.days(db, user.id)
    assert [d["date"] for d in days] == ["2026-12-14", "2026-12-15"]
    assert days[0]["totals"]["trainings"] == 2
    assert days[0]["totals"]["distance_m"] == sum(i["distance_m"] for i in days[0]["trainings"])


def test_arrival_order_does_not_matter(client, db, user, tmp_path):
    tr = Tracker(client, db, user)
    t2, _, _ = up(client, db, user, tmp_path, 2, at(18, 40), 30, tr)    # a 2.ª parte chega primeiro
    t1, _, _ = up(client, db, user, tmp_path, 1, at(18, 0), 30, tr)
    db.expire_all()
    assert db.get(Training, t2.id).merged_into == t1.id and db.get(Training, t1.id).merged_into is None


def test_split_and_join(client, db, user, tmp_path):
    t1, _, tr = up(client, db, user, tmp_path, 1, at(18, 0), 30)
    alone = metrics_of(db, t1)["distance_m"]
    t2, _, _ = up(client, db, user, tmp_path, 2, at(18, 40), 30, tr)
    login(client)
    h = csrf_headers(client)
    assert client.post(f"/api/trainings/{t1.id}/split", headers=h).status_code == 409   # a principal não se separa
    r = client.post(f"/api/trainings/{t2.id}/split", headers=h)
    assert r.status_code == 200 and r.json()["merged_into"] is None
    db.expire_all()
    assert metrics_of(db, t1)["distance_m"] == alone and D.parts_of(db.get(Training, t1.id)) is None
    assert len(D.days(db, user.id)[0]["trainings"]) == 2
    # um novo upload no mesmo dia não volta a juntar o que foi separado
    D.regroup_day(db, user.id, date(2026, 12, 14))
    assert db.get(Training, t2.id).merged_into is None
    r = client.post(f"/api/trainings/{t2.id}/join", headers=h)
    assert r.json()["merged_into"] == t1.id
    # sem CSRF, ou o treino de outra pessoa: recusado
    assert client.post(f"/api/trainings/{t2.id}/split").status_code == 403
    assert client.post("/api/trainings/999999/split", headers=h).status_code == 404


def test_peladinha_across_the_failure(client, db, user, tmp_path):
    t1, _, tr = up(client, db, user, tmp_path, 1, at(18, 0), 30)
    up(client, db, user, tmp_path, 2, at(18, 40), 30, tr)
    login(client)
    h = csrf_headers(client)
    # peladinha dos 20 aos 50 min da linha do tempo juntada (passa pela falha)
    r = client.patch(f"/api/trainings/{t1.id}", json={"peladinha": {"start_s": 1200, "end_s": 3000}}, headers=h)
    assert r.status_code == 200 and r.json()["peladinha"]["stats"]["d2_m"] > 0
    # separar: a peladinha já não cabe nos 30 min da 1.ª parte e é tirada
    t2 = db.query(Training).filter_by(merged_into=t1.id).one()
    client.post(f"/api/trainings/{t2.id}/split", headers=h)
    db.expire_all()
    assert db.get(Training, t1.id).pel_start_s is None


def test_records_and_evolution(client, db, user, tmp_path):
    t1, _, tr = up(client, db, user, tmp_path, 1, at(18, 0, 1), 30)
    t2, _, _ = up(client, db, user, tmp_path, 2, at(18, 0, 3), 60, tr)
    t3, _, _ = up(client, db, user, tmp_path, 3, at(18, 0, 9), 20, tr)
    rec = {r["key"]: r for r in D.records(db, user.id)}
    dists = {t.id: metrics_of(db, t)["distance_m"] for t in (t1, t2, t3)}
    best = max(dists, key=dists.get)
    assert rec["distance_m"]["training_id"] == best and rec["distance_m"]["value"] == dists[best]
    assert rec["vmax_kmh"]["value"] == max(metrics_of(db, t)["vmax_kmh"] for t in (t1, t2, t3))
    weeks = D.evolution(db, user.id, "week")
    assert [w["from"] for w in weeks] == ["2026-11-30", "2026-12-07"] and [w["trainings"] for w in weeks] == [2, 1]
    assert weeks[0]["distance_m"] == dists[t1.id] + dists[t2.id]
    assert [m["trainings"] for m in D.evolution(db, user.id, "month")] == [3]
    assert len(D.evolution(db, user.id, "day")) == 3


def test_day_endpoints(client, db, user, tmp_path):
    assert client.get("/api/days").status_code == 401
    up(client, db, user, tmp_path, 1, at(18, 0), 30)
    login(client)
    assert len(client.get("/api/days").json()) == 1
    assert client.get("/api/days?frm=2026-12-15").json() == []
    d = client.get("/api/days/2026-12-14").json()
    assert d["trainings"][0]["metrics"]["distance_m"] == d["totals"]["distance_m"]
    assert client.get("/api/days/2026-12-13").status_code == 404
    assert client.get("/api/days/lixo").status_code == 422
    assert client.get("/api/evolution?group=ano").status_code == 422
    assert {r["key"] for r in client.get("/api/records").json()} == {k for k, _, _ in D.RECORDS}


def test_series_for_the_site(client, db, user, tmp_path):
    t1, truth, tr = up(client, db, user, tmp_path, 1, at(18, 0), 30)
    t2, _, _ = up(client, db, user, tmp_path, 2, at(18, 40), 30, tr)
    login(client)
    r = client.get(f"/api/trainings/{t1.id}/series", headers={"Accept-Encoding": "gzip"})
    assert r.status_code == 200 and r.headers.get("content-encoding") == "gzip"
    s = r.json()
    n = len(s["t"])
    assert n > 5 * 55 * 60 and len(s["x"]) == len(s["y"]) == len(s["v"]) == n      # as duas partes, a 5 Hz
    assert all(0 <= x <= 1050 for x in s["x"]) and all(0 <= y <= 680 for y in s["y"])   # dentro do campo
    assert s["calibrated"] is False and [p["training_id"] for p in s["parts"]] == [t1.id, t2.id]
    assert s["phases"][0]["name"] == "Treino"
    # a distância pela velocidade bate certo com a métrica do servidor
    m = metrics_of(db, t1)
    dist = sum(v / 36 * 0.2 for v in s["v"])
    assert abs(dist - m["distance_m"]) < 0.05 * m["distance_m"]
    # a parte juntada não tem percurso próprio; o treino de outra pessoa não existe
    assert client.get(f"/api/trainings/{t2.id}/series").status_code == 409
    assert client.get("/api/trainings/999999/series").status_code == 404
    # com a peladinha marcada, aparece nas fases
    client.patch(f"/api/trainings/{t1.id}", json={"peladinha": {"start_s": 1200, "end_s": 3000}}, headers=csrf_headers(client))
    names = [p["name"] for p in client.get(f"/api/trainings/{t1.id}/series").json()["phases"]]
    assert names[:2] == ["Treino", "Peladinha"]
    # o dia traz o tempo por zona (parado, andar, trote, corrida, sprint) e soma a duração
    item = client.get("/api/days").json()[0]["trainings"][0]
    assert len(item["zone_s"]) == 5 and abs(sum(item["zone_s"]) - item["duration_s"]) <= 5
