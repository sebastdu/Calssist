"""Cartão: escalas, semanas na hora de Portugal, média de 4 semanas, níveis, posição e resistência."""
from __future__ import annotations

from datetime import date, datetime, timezone

import pytest

from app import card as C
from app.models import Profile, Training

from .conftest import csrf_headers, login
from .helpers import upload_synth
from .test_uploads import Tracker


# ---------- escala ----------

def test_score_follows_anchors():
    a = [(20, 40), (26, 70), (30, 85), (33, 95), (35, 99)]
    assert [C.score(x, a) for x in (20, 26, 30, 33, 35)] == [40, 70, 85, 95, 99]
    assert C.score(23, a) == 55                 # a meio entre 20 (40) e 26 (70)
    assert C.score(40, a) == 99                 # nunca passa de 99
    assert C.score(5, a) == 30 and C.score(18, a) < 40   # abaixo do primeiro ponto desce devagar até 30
    assert C.score(None, a) is None


def test_parse_tracker_timestamps():
    assert C.parse_utc("2026-12-14T18:00:00.00Z") == datetime(2026, 12, 14, 18, 0, tzinfo=timezone.utc)
    assert C.parse_utc("2026-12-14T18:00:00.5Z").microsecond == 500000
    assert C.parse_utc("2026-12-14T18:00:00Z").hour == 18
    assert C.parse_utc("") is None and C.parse_utc("lixo") is None


def test_day_is_counted_in_lisbon_time():
    t = Training(start_utc="2026-07-14T23:30:00.00Z", created_at=datetime(2026, 7, 14, tzinfo=timezone.utc))
    assert C.local_day(t) == date(2026, 7, 15)          # verão: 00:30 em Lisboa já é dia 15
    t = Training(start_utc="2026-12-14T23:30:00.00Z", created_at=datetime(2026, 12, 14, tzinfo=timezone.utc))
    assert C.local_day(t) == date(2026, 12, 14)         # inverno: Lisboa = UTC


# ---------- cartão completo com treinos simulados ----------

def _upload(client, db, user, tmp_path, n, day, minutes=40, seed=None):
    tr = getattr(_upload, "tr", None)
    if tr is None or tr.c is not client:
        tr = _upload.tr = Tracker(client, db, user)
    t, truth = upload_synth(client, db, tr, tmp_path / f"s{n}", number=n, minutes=minutes, seed=seed or n,
                            start=datetime(day.year, day.month, day.day, 18, 0, tzinfo=timezone.utc))
    return t, truth


def test_card_weeks_smoothing_and_regularity(client, db, user, tmp_path):
    # semana de 30/11: 2 treinos; semana de 7/12: nenhum; semana de 14/12: 1 treino
    _upload(client, db, user, tmp_path, 1, date(2026, 12, 1))
    _upload(client, db, user, tmp_path, 2, date(2026, 12, 3))
    _upload(client, db, user, tmp_path, 3, date(2026, 12, 15))
    c = C.build(db, user.id, today=date(2026, 12, 16))
    weeks = c["weeks"]
    assert [w["from"] for w in weeks] == ["2026-11-30", "2026-12-07", "2026-12-14"]
    assert [w["sessions"] for w in weeks] == [2, 0, 1]
    assert [w["streak"] for w in weeks] == [1, 0, 1]
    w0, w1, w2 = weeks
    for w in weeks:
        assert all(v is None or 30 <= v <= 99 for v in w["attrs"].values())
    # semana sem treinos: o volume e a regularidade descem; o ritmo mantém (não há dados novos)
    assert w1["weekly"]["VOL"] < w0["weekly"]["VOL"] and w1["weekly"]["REG"] < w0["weekly"]["REG"]
    assert w1["weekly"]["RIT"] is None and w1["attrs"]["RIT"] == w0["attrs"]["RIT"]
    # média de 4 semanas: o volume mostrado na semana vazia fica entre a semana boa e a vazia
    assert w1["weekly"]["VOL"] < w1["attrs"]["VOL"] < w0["weekly"]["VOL"] or w0["weekly"]["VOL"] == w1["weekly"]["VOL"]
    assert w2["delta"] == w2["overall"] - w1["overall"]


def test_card_keeps_going_until_today(client, db, user, tmp_path):
    """Parar de treinar baixa o cartão: as semanas que já acabaram entram, vazias.
    A semana atual só entra quando tiver treinos (à segunda-feira o cartão não cai)."""
    _upload(client, db, user, tmp_path, 1, date(2026, 12, 1))
    c = C.build(db, user.id, today=date(2026, 12, 29))        # terça da semana de 28/12, ainda sem treinos
    assert [w["from"] for w in c["weeks"]][-1] == "2026-12-21" and len(c["weeks"]) == 4
    assert c["weeks"][-1]["sessions"] == 0
    assert c["weeks"][-1]["attrs"]["REG"] < c["weeks"][0]["attrs"]["REG"]
    _upload(client, db, user, tmp_path, 2, date(2026, 12, 29))
    assert C.build(db, user.id, today=date(2026, 12, 29))["weeks"][-1]["from"] == "2026-12-28"


def test_levels_and_position(client, db, user, tmp_path):
    _upload(client, db, user, tmp_path, 1, date(2026, 12, 15), minutes=60)
    db.add(Profile(user_id=user.id, level="amador"))
    db.commit()
    am = C.build(db, user.id, today=date(2026, 12, 15))["weeks"][-1]
    p = db.get(Profile, user.id)
    p.level = "profissional"
    db.commit()
    pro = C.build(db, user.id, today=date(2026, 12, 15))["weeks"][-1]
    # os mesmos dados valem menos na escala profissional
    assert pro["attrs"]["RIT"] <= am["attrs"]["RIT"] and pro["attrs"]["INT"] <= am["attrs"]["INT"]
    assert pro["overall"] < am["overall"]
    # a posição muda a média geral, não os atributos
    p.position = "EE"
    db.commit()
    ext = C.build(db, user.id, today=date(2026, 12, 15))["weeks"][-1]
    p.position = "DC"
    db.commit()
    dc = C.build(db, user.id, today=date(2026, 12, 15))["weeks"][-1]
    assert ext["attrs"] == dc["attrs"]
    assert C.build(db, user.id, today=date(2026, 12, 15))["weights"]["INT"] == 1.3


def test_res_only_with_marked_peladinha_of_20_min(client, db, user, tmp_path):
    t, truth = _upload(client, db, user, tmp_path, 1, date(2026, 12, 15), minutes=75)
    assert C.build(db, user.id, today=date(2026, 12, 15))["weeks"][-1]["attrs"]["RES"] is None
    pel = next(p for p in truth["phases"] if p["name"] == "peladinha")
    login(client)
    h = csrf_headers(client)
    # 10 min: marcada, mas curta demais para o RES
    client.patch(f"/api/trainings/{t.id}", json={"peladinha": {"start_s": pel["start_s"], "end_s": pel["start_s"] + 600}}, headers=h)
    db.expire_all()
    assert C.build(db, user.id, today=date(2026, 12, 15))["weeks"][-1]["attrs"]["RES"] is None
    # a peladinha inteira (30 min)
    client.patch(f"/api/trainings/{t.id}", json={"peladinha": {"start_s": pel["start_s"], "end_s": pel["end_s"]}}, headers=h)
    db.expire_all()
    w = C.build(db, user.id, today=date(2026, 12, 15))["weeks"][-1]
    assert w["raw"]["res_ratio"] is not None and 30 <= w["attrs"]["RES"] <= 99


def test_card_endpoint(client, db, user, tmp_path):
    assert client.get("/api/card").status_code == 401
    login(client)
    empty = client.get("/api/card").json()
    assert empty["weeks"] == [] and empty["level"] == "amador"
    _upload(client, db, user, tmp_path, 1, datetime.now(timezone.utc).date())
    c = client.get("/api/card").json()
    assert c["weeks"][-1]["sessions"] == 1 and set(c["weeks"][-1]["attrs"]) == set(C.CODES)
    assert c["anchors"]["vmax"][0] == [16, 40]   # o site usa isto para explicar cada número


def test_profile_level_roundtrip(client, db, user):
    login(client)
    h = csrf_headers(client)
    assert client.get("/api/account/profile").json()["level"] == "amador"
    r = client.put("/api/account/profile", json={"card_name": "SEBAS", "level": "profissional"}, headers=h)
    assert r.json()["level"] == "profissional"
    # um site antigo que não manda o nível não o apaga
    r = client.put("/api/account/profile", json={"card_name": "SEBAS", "weight_kg": 70}, headers=h)
    assert r.json()["level"] == "profissional"
    assert client.put("/api/account/profile", json={"level": "lenda"}, headers=h).status_code == 422
