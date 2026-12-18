"""Gera uma sessão de treino simulada, no mesmo formato que o tracker grava na flash:

    {pasta}/meta.json   como o metaJson() do firmware
    {pasta}/gps.csv     t_ms,utc,lat,lon,speed_kmh,sats,hdop   (5 linhas/s)
    {pasta}/imu.csv     t_s,g_peak,g_mean,pl                   (1 linha/s; pl = PlayerLoad do segundo)

O treino segue um guião parecido com um treino real (aquecimento, exercícios com sprints,
peladinha em meio campo e alongamentos), com ruído de GPS. Como se sabe o que foi "feito",
serve também para verificar as métricas mais tarde (distância, sprints, zonas).

Só usa a biblioteca padrão. Uso direto:  python tools/synth_session.py pasta_destino --minutes 75
"""
from __future__ import annotations

import argparse
import json
import math
import random
from datetime import datetime, timedelta, timezone
from pathlib import Path

HZ = 5
# campo de teste (coordenadas arbitrárias); o campo tem 100 x 64 m, alinhado com norte/este
ORIGIN_LAT, ORIGIN_LON = 39.6000, -8.4100
FIELD_W, FIELD_H = 100.0, 64.0
M_PER_DEG_LAT = 111_320.0
M_PER_DEG_LON = 111_320.0 * math.cos(math.radians(ORIGIN_LAT))

# guião: (nome, minutos (fração do total), velocidade típica km/h, prob. de sprint por segundo, zona do campo)
PLAN = [
    ("aquecimento", 0.15, 6.5, 0.000, (0, 0, 100, 64)),
    ("exercicios", 0.30, 5.5, 0.006, (20, 10, 80, 54)),    # muitas pausas entre repetições
    ("peladinha", 0.40, 7.0, 0.010, (0, 0, 50, 64)),       # meio campo
    ("alongamentos", 0.15, 0.6, 0.000, (40, 25, 60, 40)),
]


def _to_latlon(x: float, y: float) -> tuple[float, float]:
    return ORIGIN_LAT + y / M_PER_DEG_LAT, ORIGIN_LON + x / M_PER_DEG_LON


def generate(folder: Path, *, number: int, minutes: float = 75, seed: int | None = None, device: str = "fake",
             start: datetime | None = None) -> dict:
    """Escreve a sessão em `folder` e devolve um resumo do que foi gerado (o "real", sem ruído)."""
    rnd = random.Random(seed)
    folder.mkdir(parents=True, exist_ok=True)
    start = start or (datetime.now(timezone.utc) - timedelta(minutes=minutes + 5))
    total_s = int(minutes * 60)

    x, y, heading = 50.0, 32.0, rnd.uniform(0, 2 * math.pi)
    speed_ms = 0.0
    sprint_left = 0.0
    true_dist = 0.0
    zone_dist = [0.0] * 5   # andar, trote, corrida, alta velocidade, sprint (limiares de referência)
    sprints = 0
    vmax = 0.0

    gps_lines = ["t_ms,utc,lat,lon,speed_kmh,sats,hdop"]
    imu_lines = ["t_s,g_peak,g_mean,pl"]
    sec_peak, sec_sum, sec_n, sec_pl = 0.0, 0.0, 0, 0.0

    phase_ends = []
    acc = 0.0
    for name, frac, *_ in PLAN:
        acc += frac
        phase_ends.append((name, acc * total_s))

    dt = 1.0 / HZ
    for i in range(total_s * HZ):
        t = i * dt
        phase = next(p for p, end in zip(PLAN, phase_ends) if t < end[1]) if t < phase_ends[-1][1] else PLAN[-1]
        _, _, typical_kmh, p_sprint, (x0, y0, x1, y1) = phase

        # velocidade: anda à volta da típica da fase, com sprints curtos (2-5 s a 24-31 km/h)
        if sprint_left <= 0 and rnd.random() < p_sprint * dt:
            sprint_left = rnd.uniform(2.0, 5.0)
            sprints += 1
        if sprint_left > 0:
            target = rnd.uniform(24, 31) / 3.6
            sprint_left -= dt
        else:
            target = max(0.0, rnd.gauss(typical_kmh, typical_kmh * 0.6)) / 3.6
        speed_ms += (target - speed_ms) * 0.25   # aceleração suave (inércia)
        vmax = max(vmax, speed_ms * 3.6)

        # direção: muda aos poucos e volta para dentro da zona da fase
        heading += rnd.gauss(0, 0.25)
        cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
        if not (x0 <= x <= x1 and y0 <= y <= y1):
            heading = math.atan2(cy - y, cx - x)
        nx, ny = x + speed_ms * dt * math.cos(heading), y + speed_ms * dt * math.sin(heading)
        step = math.hypot(nx - x, ny - y)
        true_dist += step
        kmh = speed_ms * 3.6
        zone_dist[0 if kmh < 7.2 else 1 if kmh < 14.4 else 2 if kmh < 19.8 else 3 if kmh < 25.2 else 4] += step
        x, y = min(max(nx, -3), FIELD_W + 3), min(max(ny, -3), FIELD_H + 3)

        # GPS: posição com ruído de ~1,5 m e velocidade Doppler com ~0,3 km/h de ruído
        lat, lon = _to_latlon(x + rnd.gauss(0, 1.5), y + rnd.gauss(0, 1.5))
        sats = rnd.randint(8, 12)
        hdop = round(rnd.uniform(0.7, 1.4), 1)
        utc = start + timedelta(seconds=t)
        gps_lines.append(f"{int(t * 1000)},{utc.strftime('%Y-%m-%dT%H:%M:%S')}.{utc.microsecond // 10000:02d}Z,"
                         f"{lat:.7f},{lon:.7f},{max(0.0, speed_ms * 3.6 + rnd.gauss(0, 0.3)):.2f},{sats},{hdop}")

        # IMU: ~1 g parado; passadas e impactos dão picos (o tracker guarda pico e média por segundo)
        g = 1.0 + 0.08 * speed_ms + abs(rnd.gauss(0, 0.05 + 0.04 * speed_ms))
        if rnd.random() < 0.004 * speed_ms:
            g += rnd.uniform(1.5, 5.0)   # contacto, remate, travagem brusca
        sec_peak, sec_sum, sec_n = max(sec_peak, g), sec_sum + g, sec_n + 1
        # PlayerLoad simulado: cresce com a velocidade (passadas) e com os impactos (só para testar o formato)
        sec_pl += (0.004 + 0.007 * speed_ms + max(0.0, g - 1.5) * 0.02) * (100 / HZ) / 100 * 5 + abs(rnd.gauss(0, 0.002))
        if sec_n == HZ:
            imu_lines.append(f"{int(t)},{sec_peak:.2f},{sec_sum / sec_n:.2f},{sec_pl:.3f}")
            sec_peak, sec_sum, sec_n, sec_pl = 0.0, 0.0, 0, 0.0

    end = start + timedelta(seconds=total_s)
    (folder / "gps.csv").write_text("\n".join(gps_lines) + "\n")
    (folder / "imu.csv").write_text("\n".join(imu_lines) + "\n")
    meta = {
        "device": device, "session": number,
        "start_utc": start.strftime("%Y-%m-%dT%H:%M:%S.00Z"), "end_utc": end.strftime("%Y-%m-%dT%H:%M:%S.00Z"),
        "duration_s": total_s, "gps_rows": len(gps_lines) - 1, "imu_rows": len(imu_lines) - 1,
        "fw": "fake-0.4", "hw": "simulado", "gps_hz": HZ, "imu": "simulado", "imu_hz": 100, "imu_range_g": 16, "hr": False,
    }
    (folder / "meta.json").write_text(json.dumps(meta))
    phases, prev = [], 0.0
    for name, end in phase_ends:
        phases.append({"name": name, "start_s": round(prev), "end_s": round(end)})
        prev = end
    truth = {"distance_m": round(true_dist), "vmax_kmh": round(vmax, 1), "sprints": sprints, "minutes": minutes, "seed": seed,
             "phases": phases,
             "zones_m": {k: round(v) for k, v in zip(("andar", "trote", "corrida", "alta", "sprint"), zone_dist)}}
    (folder / "truth.json").write_text(json.dumps(truth, indent=2))   # o que foi "feito" de verdade (para validar métricas)
    return truth


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="Gera uma sessão de treino simulada")
    ap.add_argument("folder", type=Path)
    ap.add_argument("--minutes", type=float, default=75)
    ap.add_argument("--number", type=int, default=1)
    ap.add_argument("--seed", type=int)
    a = ap.parse_args()
    print(json.dumps(generate(a.folder, number=a.number, minutes=a.minutes, seed=a.seed), indent=2))
