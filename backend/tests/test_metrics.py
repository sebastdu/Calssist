"""Métricas: validadas contra treinos simulados (onde se sabe o que foi "feito") e contra casos com resposta conhecida."""
from __future__ import annotations

import math
import sys
from pathlib import Path

import pytest

from app import metrics as M

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import synth_session  # noqa: E402

HEADER = "t_ms,utc,lat,lon,speed_kmh,sats,hdop\n"
LAT0, LON0 = 39.6, -8.41


def write_gps(path: Path, rows: list[tuple]) -> Path:
    """rows = (t_s, x_m, y_m, speed_kmh[, sats, hdop]) em metros a partir de (LAT0, LON0)."""
    lines = [HEADER]
    for r in rows:
        t, x, y, v = r[:4]
        sats, hdop = (r[4], r[5]) if len(r) > 4 else (10, 0.9)
        lat = LAT0 + y / 111_035.0
        lon = LON0 + x / (111_320.0 * math.cos(math.radians(LAT0)))
        lines.append(f"{int(round(t * 1000))},2026-12-15T18:00:00.00Z,{lat:.7f},{lon:.7f},{v:.2f},{sats},{hdop}\n")
    path.write_text("".join(lines))
    return path


def straight_run(seconds: float, kmh: float, hz: int = 5, t0: float = 0.0, x0: float = 0.0) -> list[tuple]:
    v = kmh / 3.6
    return [(t0 + i / hz, x0 + v * i / hz, 0.0, kmh) for i in range(int(seconds * hz))]


# ---------- treinos simulados ----------

@pytest.mark.parametrize("seed", [1, 2, 3, 4, 5])
def test_simulated_sessions_match_truth(tmp_path, seed):
    truth = synth_session.generate(tmp_path, number=1, minutes=75, seed=seed)
    m = M.compute(tmp_path / "gps.csv", tmp_path / "imu.csv", weight_kg=72)
    assert abs(m["distance_m"] / truth["distance_m"] - 1) < 0.03          # distância a menos de 3%
    assert abs(m["vmax_kmh"] - truth["vmax_kmh"]) < 1.5                   # a suavização de 1 s corta um pouco os picos
    assert abs(m["hsr_efforts"]["count"] - truth["sprints"]) <= max(3, 0.2 * truth["sprints"])
    zones = m["zones"]["distance_m"]
    assert abs(sum(zones.values()) - m["distance_m"]) <= 5                # as zonas somam a distância total
    assert abs(zones["andar"] + zones["trote"] - truth["zones_m"]["andar"] - truth["zones_m"]["trote"]) < 0.05 * truth["distance_m"]
    assert m["energy"]["check"] == "ok"                                     # calorias dentro do intervalo MET
    assert m["imu"]["player_load"] > 0


# ---------- casos com resposta conhecida ----------

def test_constant_run_distance_and_energy(tmp_path):
    """10 min a 10,8 km/h (3 m/s) em linha reta: 1800 m; sem aceleração, custo = 3,6 × 1,29 J/kg/m."""
    gps = write_gps(tmp_path / "gps.csv", straight_run(600, 10.8))
    m = M.compute(gps, weight_kg=70)
    assert abs(m["distance_m"] - 1800) <= 5
    assert m["vmax_kmh"] == pytest.approx(10.8, abs=0.05)
    assert m["zones"]["distance_m"]["trote"] == pytest.approx(1800, abs=5)
    assert m["energy"]["metabolic_kj_per_kg"] == pytest.approx(3.6 * 1.29 * 1800 / 1000, rel=0.01)
    assert m["sprints"]["count"] == 0


def test_standing_still_noise_is_not_distance(tmp_path):
    """Parado 30 min com velocidades de ruído (0,2–0,6 km/h): não pode dar centenas de metros."""
    rows = [(i / 5, 0.0, 0.0, 0.2 + 0.4 * ((i * 7) % 10) / 10) for i in range(30 * 60 * 5)]
    m = M.compute(write_gps(tmp_path / "gps.csv", rows))
    assert m["distance_m"] < 5


def test_bad_points_are_removed(tmp_path):
    rows = straight_run(60, 10.8)
    rows[100] = (*rows[100][:3], 10.8, 3, 0.9)        # poucos satélites
    rows[150] = (*rows[150][:3], 10.8, 10, 6.0)       # HDOP mau
    rows[200] = (rows[200][0], rows[200][1], 0.0, 70.0)  # velocidade impossível
    rows[250] = (rows[250][0], rows[250][1] + 80, 0.0, 10.8)  # posição que salta 80 m
    m = M.compute(write_gps(tmp_path / "gps.csv", rows))
    c = m["cleaning"]
    assert (c["bad_quality"], c["impossible_speed"], c["jump"]) == (2, 1, 1)
    assert m["vmax_kmh"] < 12   # o 70 km/h não chega às métricas


def test_gap_is_not_counted(tmp_path):
    """Sem sinal 60 s a meio: não se inventa distância nesse bocado."""
    rows = straight_run(60, 10.8) + straight_run(60, 10.8, t0=120, x0=500)
    m = M.compute(write_gps(tmp_path / "gps.csv", rows))
    assert m["gap_s"] == pytest.approx(60, abs=1)
    assert abs(m["distance_m"] - 360) <= 5   # 2 × 60 s × 3 m/s


def test_sprint_needs_one_second(tmp_path):
    """Picos de 0,6 s acima de 25,2 km/h não contam; um de 3 s conta (uma vez, mesmo a oscilar)."""
    rows = []
    t = 0.0
    def block(sec, kmh):
        nonlocal t
        for _ in range(int(sec * 5)):
            rows.append((t, t * 3, 0.0, kmh))
            t += 0.2
    block(10, 10)
    for _ in range(3):
        block(0.6, 28); block(5, 10)        # picos curtos
    block(1.4, 28); block(0.2, 24); block(1.4, 28)   # 3 s de sprint com uma oscilação curta
    block(10, 10)
    m = M.compute(write_gps(tmp_path / "gps.csv", rows))
    assert m["sprints"]["count"] == 1


def test_personal_zones(tmp_path):
    gps = write_gps(tmp_path / "gps.csv", straight_run(60, 20.0))
    m = M.compute(gps, personal_vmax_kmh=25.0)
    # pessoal: sprint > 80% de 25 = 20 km/h → limite em 20 (a referência chama "corrida" a 20 km/h)
    assert m["personal"]["zones"]["limits_kmh"] == [6.2, 12.5, 17.5, 20.0]
    assert m["zones"]["distance_m"]["alta"] > 0 and m["personal"]["zones"]["distance_m"]["sprint"] >= 0


def test_local_projection_is_accurate():
    """100 m para norte e para este num campo em Portugal: o plano local acerta ao centímetro."""
    lat0, lon0 = 39.6, -8.41
    x, y = M.local_xy(lat0 + 100 / 111_028.0, lon0, lat0, lon0)
    assert abs(y - 100) < 0.05 and abs(x) < 1e-9
    # comparação com a Haversine numa diagonal de ~120 m: diferença bem abaixo de 0,5%
    lat1, lon1 = lat0 + 0.0008, lon0 + 0.0009
    x, y = M.local_xy(lat1, lon1, lat0, lon0)
    r = 6_371_008.8
    p1, p2 = math.radians(lat0), math.radians(lat1)
    h = math.sin((p2 - p1) / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(math.radians(lon1 - lon0) / 2) ** 2
    hav = 2 * r * math.asin(math.sqrt(h))
    assert abs(math.hypot(x, y) / hav - 1) < 0.005


def test_energy_cost_formula():
    """Polinómio de Osgnach et al. (2010): sem aceleração dá 3,6 × KT; a acelerar custa mais, a travar menos."""
    assert M.energy_cost(3.0, 0.0) == pytest.approx(3.6 * 1.29)
    assert M.energy_cost(3.0, 2.0) > M.energy_cost(3.0, 0.0) > M.energy_cost(3.0, -1.0)
    # acelerações absurdas (ruído) ficam limitadas a ES = ±0,45, na inclinação e na massa equivalente
    assert M.energy_cost(3.0, 50.0) == pytest.approx(M.energy_cost(3.0, 0.45 * 9.81))
    assert M.energy_cost(3.0, -50.0) == pytest.approx(M.energy_cost(3.0, -0.45 * 9.81))


def test_broken_lines_are_skipped(tmp_path):
    p = write_gps(tmp_path / "gps.csv", straight_run(10, 10.8))
    p.write_text(p.read_text() + "12000,2026-12-15T18:00:12.00Z,39.60\n")   # linha cortada (falta de energia)
    assert M.compute(p)["distance_m"] > 0


def test_old_imu_without_playerload(tmp_path):
    gps = write_gps(tmp_path / "gps.csv", straight_run(10, 10.8))
    (tmp_path / "imu.csv").write_text("t_s,g_peak,g_mean\n0,1.2,1.0\n1,4.5,1.1\n")
    m = M.compute(gps, tmp_path / "imu.csv")
    assert m["imu"]["impacts"] == 1 and "player_load" not in m["imu"]


def test_duplicate_gps_rows_are_ignored(tmp_path):
    """Firmware ≤ 0.4.4 gravava cada posição 2 vezes (GGA e RMC). O resultado tem de ser igual ao sem repetidos."""
    import csv as _csv
    from app import metrics

    rows = []
    for i in range(300):                                   # 60 s a 5 Hz, a correr a 3 m/s para norte
        t = i * 200
        utc = f"2026-12-15T19:{41 + (i // 300):02d}:{(i // 5) % 60:02d}.{(i % 5) * 2}0Z"
        rows.append([t, utc, f"{39.6 + i * 0.6 / 111_000:.7f}", "-8.4", "10.80", 9, 0.9])
    clean = tmp_path / "clean.csv"
    dup = tmp_path / "dup.csv"
    for path, rs in ((clean, rows), (dup, [r for row in rows for r in (row, [row[0] + 31] + row[1:])])):
        with path.open("w", newline="") as f:
            w = _csv.writer(f)
            w.writerow(["t_ms", "utc", "lat", "lon", "speed_kmh", "sats", "hdop"])
            w.writerows(rs)
    a, b = metrics.read_gps(clean), metrics.read_gps(dup)
    assert len(a) == len(b) == 300
    assert metrics.compute(clean)["distance_m"] == metrics.compute(dup)["distance_m"]


def test_close_but_different_epochs_are_kept(tmp_path):
    """Duas épocas diferentes (horas UTC diferentes) a 65 ms uma da outra não são repetidas (visto na sessão 3)."""
    from app import metrics

    p = tmp_path / "g.csv"
    p.write_text(HEADER
                 + "13,2026-12-15T19:56:42.80Z,39.6000228,-8.4100117,0.00,9,0.9\n"
                 + "78,2026-12-15T19:56:43.00Z,39.6000230,-8.4100117,0.00,9,0.9\n"
                 + "278,2026-12-15T19:56:43.20Z,39.6000230,-8.4100117,0.00,9,0.9\n"
                 + "309,2026-12-15T19:56:43.20Z,39.6000230,-8.4100117,0.00,9,0.9\n")
    assert [round(x.t, 3) for x in metrics.read_gps(p)] == [0.013, 0.078, 0.309]
