"""Métricas de uma sessão de treino, a partir do gps.csv e do imu.csv que o tracker envia.

Os métodos e as fontes estão no README principal ("Cálculo das métricas"). Resumo:
- velocidade = a Doppler do GPS (mais exata do que derivar das posições), suavizada com média de 1 s;
- distância = soma de velocidade × tempo (não distância entre posições, que acumula o ruído);
- zonas de referência 7,2 / 14,4 / 19,8 / 25,2 km/h e zonas pessoais em % da velocidade máxima pessoal;
- esforços (sprints, alta velocidade, acelerações) com duração mínima fixa: filtragem e durações mínimas
  mudam muito as contagens (Varley et al., 2017), por isso ficam constantes e documentadas aqui;
- calorias pela potência metabólica (di Prampero 2005 / Osgnach 2010), verificadas com o MET (Compendium 2024).

Python puro (sem numpy/pandas): uma sessão de 2 h tem ~36 000 pontos, é rápido, e a VM tem pouca RAM.
Uso direto (compara com o truth.json dos treinos simulados, se existir):
    python -m app.metrics tools/fake_sessions/000001 --kg 72
"""
from __future__ import annotations

import csv
import json
import math
from dataclasses import dataclass
from pathlib import Path

VERSION = 2   # sobe quando o cálculo muda (as sessões antigas podem ser recalculadas)

# ---------- limpeza (a afinar com dados reais do L76K) ----------
MIN_SATS = 6
MAX_HDOP = 2.5
MAX_SPEED_KMH = 40.0          # ninguém corre mais do que isto num campo
MAX_JUMP_MS = 12.0            # posição que "salta" mais do que 12 m/s (43 km/h) entre pontos: descartada
JUMP_NOISE_M = 5.0            # ...mais esta folga: a 5 Hz, o ruído normal da posição (~1–2 m) já passava os 2,4 m
STILL_KMH = 0.8               # abaixo disto é ruído de estar parado → 0
GAP_S = 1.0                   # sem pontos válidos durante mais do que isto = buraco (não se soma distância)
SMOOTH_S = 1.0                # média móvel da velocidade

# ---------- zonas e esforços ----------
REF_ZONES_KMH = (7.2, 14.4, 19.8, 25.2)          # andar | trote | corrida | alta velocidade | sprint
ZONE_NAMES = ("andar", "trote", "corrida", "alta", "sprint")
PERSONAL_PCT = (0.25, 0.50, 0.70, 0.80)          # as mesmas zonas em % da velocidade máxima pessoal
ACTIVE_KMH = 3.0
CONTINUOUS_KMH = 7.2
CONTINUOUS_PAUSE_S = 10.0
EFFORT_MIN_S = 1.0            # sprints e alta velocidade: pelo menos 1 s acima do limiar
EFFORT_MERGE_S = 0.5          # quedas abaixo do limiar mais curtas do que isto não partem o esforço
ACC_THRESHOLD = 3.0           # m/s² (contagens marcadas como aproximadas a 5 Hz)
ACC_MIN_S = 0.5
IMPACT_G = 4.0

# ---------- energia ----------
G = 9.81
KT = 1.29                     # terreno: relva (Osgnach et al., 2010)
ES_MAX = 0.45                 # a regressão de custo energético só é válida até ~±45% de inclinação
MET_CASUAL, MET_COMPETITIVE = 7.0, 9.5   # Compendium 2024: soccer casual (15610) / competitive (15605)

# ---------- elipsoide WGS84 ----------
WGS84_A = 6378137.0
WGS84_E2 = 6.69437999014e-3


@dataclass
class Point:
    t: float      # segundos desde o início
    lat: float
    lon: float
    v: float      # m/s (Doppler)
    sats: int
    hdop: float


# =====================================================================
# leitura
# =====================================================================

def read_gps(path: Path) -> list[Point]:
    """Lê o gps.csv. Ignora linhas estragadas e posições repetidas: até ao firmware 0.4.4 cada posição era
    gravada 2 vezes (a biblioteca avisa uma vez pela frase GGA e outra pela RMC), ~30 ms uma da outra e com
    a mesma hora UTC. Repetida = mesma hora UTC (ou sem hora) E menos de 0,1 s depois da anterior; fica a
    segunda (a da RMC, com a velocidade dessa época). Duas épocas diferentes podem chegar a menos de 0,1 s
    uma da outra (atrasos no tracker), por isso a hora UTC também tem de ser igual."""
    rows: list[tuple[Point, str]] = []
    with path.open(newline="") as f:
        for row in csv.DictReader(f):
            try:
                rows.append((Point(int(row["t_ms"]) / 1000, float(row["lat"]), float(row["lon"]),
                                   float(row["speed_kmh"]) / 3.6, int(row["sats"]), float(row["hdop"])),
                             (row.get("utc") or "").strip()))
            except (KeyError, ValueError, TypeError):
                continue   # linha estragada (ex.: corte de energia a meio de uma escrita)
    rows.sort(key=lambda r: r[0].t)
    out: list[Point] = []
    last_utc = None
    for p, utc in rows:
        if out and p.t - out[-1].t < 0.1 and (not utc or utc == last_utc):
            out[-1] = p
        else:
            out.append(p)
        last_utc = utc
    return out


def read_imu(path: Path) -> list[dict]:
    if not path.exists():
        return []
    rows = []
    with path.open(newline="") as f:
        for row in csv.DictReader(f):
            try:
                rows.append({"t": int(row["t_s"]), "peak": float(row["g_peak"]), "mean": float(row["g_mean"]),
                             "pl": float(row["pl"]) if row.get("pl") not in (None, "") else None})
            except (KeyError, ValueError, TypeError):
                continue
    return rows


# =====================================================================
# geometria: plano local sobre o elipsoide (para < 500 km é mais exato do que a Haversine)
# =====================================================================

def local_xy(lat: float, lon: float, lat0: float, lon0: float) -> tuple[float, float]:
    """Metros a este (x) e a norte (y) de (lat0, lon0), com os raios de curvatura do WGS84 nessa latitude."""
    phi = math.radians(lat0)
    s2 = math.sin(phi) ** 2
    n = WGS84_A / math.sqrt(1 - WGS84_E2 * s2)                    # raio na direção este-oeste
    m = WGS84_A * (1 - WGS84_E2) / (1 - WGS84_E2 * s2) ** 1.5     # raio na direção norte-sul
    return math.radians(lon - lon0) * n * math.cos(phi), math.radians(lat - lat0) * m


# =====================================================================
# limpeza e suavização
# =====================================================================

def clean(pts: list[Point]) -> tuple[list[Point], dict]:
    """Tira pontos maus. Devolve os pontos bons e um resumo do que foi descartado."""
    stats = {"total": len(pts), "bad_quality": 0, "impossible_speed": 0, "jump": 0}
    good: list[Point] = []
    for p in pts:
        if p.sats < MIN_SATS or p.hdop > MAX_HDOP:
            stats["bad_quality"] += 1
            continue
        if p.v * 3.6 > MAX_SPEED_KMH:
            stats["impossible_speed"] += 1
            continue
        if good:
            q = good[-1]
            dt = p.t - q.t
            if dt > 0:
                x, y = local_xy(p.lat, p.lon, q.lat, q.lon)
                if math.hypot(x, y) > MAX_JUMP_MS * dt + JUMP_NOISE_M and dt <= GAP_S:
                    stats["jump"] += 1
                    continue
        good.append(p)
    stats["kept"] = len(good)
    return good, stats


def segments(pts: list[Point]) -> list[list[Point]]:
    """Parte a sessão nos buracos (sem pontos válidos durante mais de GAP_S)."""
    segs: list[list[Point]] = []
    for p in pts:
        if segs and p.t - segs[-1][-1].t <= GAP_S:
            segs[-1].append(p)
        else:
            segs.append([p])
    return segs


def smooth(seg: list[Point]) -> list[float]:
    """Média móvel centrada de SMOOTH_S segundos da velocidade (m/s); ruído de estar parado → 0."""
    n = len(seg)
    if n == 0:
        return []
    hz = max(1.0, (n - 1) / (seg[-1].t - seg[0].t)) if n > 1 and seg[-1].t > seg[0].t else 5.0
    half = max(0, int(round(SMOOTH_S * hz)) // 2)
    pref = [0.0]
    for p in seg:
        pref.append(pref[-1] + p.v)
    out = []
    for i in range(n):
        a, b = max(0, i - half), min(n, i + half + 1)
        v = (pref[b] - pref[a]) / (b - a)
        out.append(0.0 if v * 3.6 < STILL_KMH else v)
    return out


# =====================================================================
# esforços (sprints, alta velocidade, acelerações)
# =====================================================================

def efforts(ts: list[float], above: list[bool], dts: list[float], min_s: float, merge_s: float = EFFORT_MERGE_S) -> list[tuple[int, int]]:
    """Intervalos [i, j] em que `above` é verdade durante pelo menos min_s, juntando quedas curtas (< merge_s)."""
    runs: list[list[int]] = []
    for i, a in enumerate(above):
        if not a:
            continue
        if runs and ts[i] - ts[runs[-1][1]] - dts[runs[-1][1]] < merge_s + 1e-9:
            runs[-1][1] = i
        else:
            runs.append([i, i])
    return [(i, j) for i, j in runs if ts[j] + dts[j] - ts[i] >= min_s - 1e-9]


# =====================================================================
# energia: potência metabólica (di Prampero 2005 / Osgnach 2010)
# =====================================================================

def energy_cost(v: float, a: float) -> float:
    """Custo energético de correr (J/kg/m) a uma velocidade v (m/s) com aceleração a (m/s²).
    Acelerar em plano = correr a subir uma "inclinação equivalente" ES = a/g, com uma "massa equivalente" EM."""
    # a regressão só vale até ±45% de inclinação; acelerações maiores são ruído do GPS, por isso o limite
    # aplica-se à aceleração (e não só ao ES), senão a "massa equivalente" inflacionava as calorias
    es = max(-ES_MAX, min(ES_MAX, a / G))
    em = math.sqrt(es**2 + 1)
    fn = 155.4 * es**5 - 30.4 * es**4 - 43.3 * es**3 + 46.3 * es**2 + 19.5 * es + 3.6
    return max(0.0, fn) * em * KT


# =====================================================================
# séries limpas (usadas pela sessão inteira e pela peladinha)
# =====================================================================

@dataclass
class Series:
    raw: list[Point]
    cleaning: dict
    ts: list[float]       # instante de cada ponto válido (s)
    vs: list[float]       # velocidade suavizada (m/s)
    dts: list[float]      # tempo até ao ponto seguinte do mesmo segmento (0 no fim de um segmento)
    accs: list[float]     # aceleração (m/s²)
    gap_s: float


def series(gps_path: Path) -> Series:
    raw = read_gps(gps_path)
    pts, cleaning = clean(raw)
    ts: list[float] = []
    vs: list[float] = []
    dts: list[float] = []
    accs: list[float] = []
    gap_s = 0.0
    segs = segments(pts)
    for k, seg in enumerate(segs):
        sv = smooth(seg)
        for i, p in enumerate(seg):
            ts.append(p.t)
            vs.append(sv[i])
            dts.append(seg[i + 1].t - p.t if i + 1 < len(seg) else 0.0)
            # aceleração por diferença centrada na velocidade suavizada
            a0, a1 = max(0, i - 1), min(len(seg) - 1, i + 1)
            span = seg[a1].t - seg[a0].t
            accs.append((sv[a1] - sv[a0]) / span if span > 0 else 0.0)
        if k + 1 < len(segs):
            gap_s += segs[k + 1][0].t - seg[-1].t
    return Series(raw, cleaning, ts, vs, dts, accs, gap_s)


HIGH_KMH = 14.4   # "alta intensidade" para a resistência (corrida e acima: amadores raramente passam os 19,8)


def halves(gps_path: Path, start_s: float, end_s: float) -> dict:
    """Peladinha [start_s, end_s[ partida a meio: distância total e a alta intensidade em cada metade.
    ratio = alta intensidade da 2.ª metade ÷ 1.ª (se a 1.ª tiver pouca, usa a distância total)."""
    sr = series(gps_path)
    t0 = sr.raw[0].t if sr.raw else 0.0
    mid = (start_s + end_s) / 2
    d = [0.0, 0.0]
    hi = [0.0, 0.0]
    for t, v, dt in zip(sr.ts, sr.vs, sr.dts):
        rel = t - t0
        if not (start_s <= rel < end_s):
            continue
        h = 0 if rel < mid else 1
        d[h] += v * dt
        if v * 3.6 > HIGH_KMH:
            hi[h] += v * dt
    if hi[0] >= 50:
        ratio = hi[1] / hi[0]
    elif d[0] > 0:
        ratio = d[1] / d[0]
    else:
        ratio = None
    return {"start_s": start_s, "end_s": end_s, "d1_m": round(d[0]), "d2_m": round(d[1]),
            "hi1_m": round(hi[0]), "hi2_m": round(hi[1]), "ratio": round(ratio, 3) if ratio is not None else None,
            "high_kmh": HIGH_KMH}


# =====================================================================
# percurso para o site (campo, rasto, calor, replay)
# =====================================================================

PITCH_W, PITCH_H = 105.0, 68.0


def track(gps_path: Path) -> dict:
    """Pontos limpos a 5 Hz no referencial do campo (105 × 68 m), para o site desenhar.

    Ainda sem calibração do campo: roda-se o percurso para o eixo mais comprido ficar na horizontal
    (análise de componentes principais) e centra-se no campo. Só se encolhe se não couber (nunca se
    estica), por isso as distâncias no desenho são reais. `calibrated: false` avisa o site disto.
    Inteiros para a resposta ser pequena: t em décimas de segundo, x/y em decímetros, v em décimas de km/h.
    """
    raw = read_gps(gps_path)
    pts, _ = clean(raw)
    if not pts:
        return {"hz": 5, "calibrated": False, "field": None, "t": [], "x": [], "y": [], "v": []}
    t0 = raw[0].t
    lat0 = sum(p.lat for p in pts) / len(pts)
    lon0 = sum(p.lon for p in pts) / len(pts)

    # campo calibrado (4 cantos medidos): pontos no referencial do campo, normalizados para 105 × 68
    from .fields import find_field
    fr = find_field(lat0, lon0, local_xy)
    if fr is not None:
        kx, ky = PITCH_W / fr.length_m, PITCH_H / fr.width_m
        from .fields import clamp_to_field, fit_shift
        uv = [fr.to_field(*local_xy(p.lat, p.lon, fr.lat0, fr.lon0)) for p in pts]
        du, dv = fit_shift(uv, [p.v * 3.6 for p in pts], fr)
        uv = [clamp_to_field(u + du, v + dv, fr) for u, v in uv]
        return {
            "hz": 5, "calibrated": True,
            "field": {"id": fr.field.id, "name": fr.field.name,
                      "length_m": round(fr.length_m, 1), "width_m": round(fr.width_m, 1),
                      "shift_m": [round(du, 1), round(dv, 1)]},
            "t": [round((p.t - t0) * 10) for p in pts],
            "x": [round(u * kx * 10) for u, _ in uv],
            "y": [round(v * ky * 10) for _, v in uv],
            "v": [round(p.v * 36) for p in pts],
        }

    xy = [local_xy(p.lat, p.lon, lat0, lon0) for p in pts]
    mx = sum(x for x, _ in xy) / len(xy)
    my = sum(y for _, y in xy) / len(xy)
    sxx = sum((x - mx) ** 2 for x, _ in xy)
    syy = sum((y - my) ** 2 for _, y in xy)
    sxy = sum((x - mx) * (y - my) for x, y in xy)
    ang = 0.5 * math.atan2(2 * sxy, sxx - syy)          # direção do eixo principal
    ca, sa = math.cos(-ang), math.sin(-ang)
    rot = [((x - mx) * ca - (y - my) * sa, (x - mx) * sa + (y - my) * ca) for x, y in xy]
    xs = [p[0] for p in rot]
    ys = [p[1] for p in rot]
    w, h = max(xs) - min(xs), max(ys) - min(ys)
    k = min(1.0, (PITCH_W - 4) / w if w else 1.0, (PITCH_H - 4) / h if h else 1.0)
    cx, cy = (max(xs) + min(xs)) / 2, (max(ys) + min(ys)) / 2
    return {
        "hz": 5, "calibrated": False, "field": None,
        "t": [round((p.t - t0) * 10) for p in pts],
        "x": [round((PITCH_W / 2 + (x - cx) * k) * 10) for x in xs],
        "y": [round((PITCH_H / 2 + (y - cy) * k) * 10) for y in ys],
        "v": [round(p.v * 36) for p in pts],
    }


# =====================================================================
# cálculo da sessão
# =====================================================================

def compute(gps_path: Path, imu_path: Path | None = None, *, weight_kg: float | None = None,
            personal_vmax_kmh: float | None = None) -> dict:
    sr = series(gps_path)
    raw, cleaning, gap_s = sr.raw, sr.cleaning, sr.gap_s
    ts, vs, dts, accs = sr.ts, sr.vs, sr.dts, sr.accs
    imu = read_imu(imu_path) if imu_path else []
    duration_s = (raw[-1].t - raw[0].t) if len(raw) > 1 else 0.0

    dist = sum(v * dt for v, dt in zip(vs, dts))
    vmax = max(vs) * 3.6 if vs else 0.0
    active_s = sum(dt for v, dt in zip(vs, dts) if v * 3.6 > ACTIVE_KMH)

    def zones(limits_kmh: tuple[float, ...]) -> dict:
        d = [0.0] * 5
        t = [0.0] * 5
        for v, dt in zip(vs, dts):
            kmh = v * 3.6
            z = next((i for i, lim in enumerate(limits_kmh) if kmh < lim), 4)
            d[z] += v * dt
            t[z] += dt
        return {"limits_kmh": [round(x, 1) for x in limits_kmh],
                "distance_m": dict(zip(ZONE_NAMES, (round(x) for x in d))),
                "time_s": dict(zip(ZONE_NAMES, (round(x) for x in t)))}

    def count_efforts(thr_kmh: float) -> dict:
        ev = efforts(ts, [v * 3.6 > thr_kmh for v in vs], dts, EFFORT_MIN_S)
        return {"threshold_kmh": round(thr_kmh, 1), "count": len(ev),
                "distance_m": round(sum(vs[k] * dts[k] for i, j in ev for k in range(i, j + 1)))}

    # maior período contínuo acima de 7,2 km/h, tolerando pausas < 10 s
    cont = efforts(ts, [v * 3.6 > CONTINUOUS_KMH for v in vs], dts, 0.0, CONTINUOUS_PAUSE_S)
    longest_s = max((ts[j] + dts[j] - ts[i] for i, j in cont), default=0.0)

    # acelerações (só com o jogador em movimento): médias principais, contagens aproximadas
    moving = [(a, dt) for a, v, dt in zip(accs, vs, dts) if v * 3.6 > ACTIVE_KMH]
    pos = [a for a, _ in moving if a > 0]
    neg = [a for a, _ in moving if a < 0]
    acc_ev = efforts(ts, [a > ACC_THRESHOLD for a in accs], dts, ACC_MIN_S)
    dec_ev = efforts(ts, [a < -ACC_THRESHOLD for a in accs], dts, ACC_MIN_S)

    # energia (J/kg, líquida = acima do repouso)
    e_jkg = sum(energy_cost(v, a) * v * dt for v, a, dt in zip(vs, accs, dts))
    energy: dict = {"metabolic_kj_per_kg": round(e_jkg / 1000, 2)}
    if weight_kg:
        hours = duration_s / 3600
        net_kcal = e_jkg * weight_kg / 4184
        rest_kcal = 1.0 * weight_kg * hours                   # 1 MET ≈ 1 kcal/kg/h
        lo, hi = MET_CASUAL * weight_kg * hours, MET_COMPETITIVE * weight_kg * hours
        kcal = net_kcal + rest_kcal
        energy.update({"kcal": round(kcal), "met_range_kcal": [round(lo), round(hi)],
                       # aviso largo de propósito: um treino tem pausas e alongamentos que um "jogo" não tem
                       "check": "ok" if 0.6 * lo <= kcal <= 1.3 * hi else "fora_do_intervalo"})

    pl_rows = [r["pl"] for r in imu if r["pl"] is not None]
    imu_out = {"impacts": sum(1 for r in imu if r["peak"] > IMPACT_G), "peak_g": round(max((r["peak"] for r in imu), default=0.0), 2)}
    if pl_rows:
        imu_out.update({"player_load": round(sum(pl_rows), 1),
                        "player_load_per_min": round(sum(pl_rows) / (len(pl_rows) / 60), 2)})

    personal = None
    if personal_vmax_kmh and personal_vmax_kmh > 15:
        lim = tuple(personal_vmax_kmh * p for p in PERSONAL_PCT)
        personal = {"vmax_kmh": round(personal_vmax_kmh, 1), "zones": zones(lim), "sprints": count_efforts(lim[3])}

    return {
        "version": VERSION,
        "duration_s": round(duration_s),
        "gap_s": round(gap_s),
        "cleaning": cleaning,
        "distance_m": round(dist),
        "vmax_kmh": round(vmax, 1),
        "avg_kmh": round(dist / duration_s * 3.6, 1) if duration_s else 0.0,
        "active_s": round(active_s),
        "m_per_min": round(dist / (duration_s / 60), 1) if duration_s else 0.0,
        "longest_continuous_s": round(longest_s),
        "zones": zones(REF_ZONES_KMH),
        "sprints": count_efforts(REF_ZONES_KMH[3]),
        "hsr_efforts": count_efforts(REF_ZONES_KMH[2]),
        "personal": personal,
        "acceleration": {"mean_acc": round(sum(pos) / len(pos), 2) if pos else 0.0,
                         "mean_dec": round(sum(neg) / len(neg), 2) if neg else 0.0,
                         "acc_count_approx": len(acc_ev), "dec_count_approx": len(dec_ev)},
        "energy": energy,
        "imu": imu_out,
    }


if __name__ == "__main__":
    import argparse

    ap = argparse.ArgumentParser(description="Calcula as métricas de uma pasta de sessão")
    ap.add_argument("folder", type=Path)
    ap.add_argument("--kg", type=float)
    ap.add_argument("--vmax-pessoal", type=float)
    a = ap.parse_args()
    m = compute(a.folder / "gps.csv", a.folder / "imu.csv", weight_kg=a.kg, personal_vmax_kmh=a.vmax_pessoal)
    print(json.dumps(m, indent=2, ensure_ascii=False))
    truth = a.folder / "truth.json"
    if truth.exists():
        t = json.loads(truth.read_text())
        print("\n--- comparação com o que foi 'feito' (truth.json) ---")
        print(f"distância: {m['distance_m']} m  vs  {t['distance_m']} m  ({(m['distance_m'] / t['distance_m'] - 1) * 100:+.1f}%)")
        print(f"vmax:      {m['vmax_kmh']} km/h  vs  {t['vmax_kmh']} km/h")
        print(f"esforços > 19,8 km/h: {m['hsr_efforts']['count']}  vs  {t['sprints']} sprints gerados")
        for z in ZONE_NAMES:
            print(f"zona {z:8s}: {m['zones']['distance_m'][z]:6d} m  vs  {t.get('zones_m', {}).get(z, '-')}")
