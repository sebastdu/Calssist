"""Cartão de jogador: 6 atributos de 0 a 99 por semana, a média geral e o que está por trás de cada número.

Decidido a 15/12/2026 (README principal, "Cartão de jogador"):
- RIT Ritmo       velocidade máxima da semana
- EXP Explosão    esforços > 19,8 km/h (≥ 1 s) por hora (70%) + aceleração média (30%)
- VOL Volume      distância total da semana
- INT Intensidade metros por minuto (60%) + % do tempo ativo > 14,4 km/h (40%)
- RES Resistência peladinha: alta intensidade da 2.ª metade ÷ 1.ª (só peladinhas marcadas com ≥ 20 min)
- REG Regularidade treinos por semana + bónus pelas semanas seguidas

Cada variável passa para 0–99 por pontos de referência (retas entre eles, máx. 99), com dois níveis:
"profissional" e "amador". Só alguns pontos vêm da literatura (marcados com "lit."); os outros são
estimativas a acertar com treinos reais. Cada atributo mostrado é a média das últimas 4 semanas,
com mais peso nas recentes; a média geral pesa os atributos conforme a posição.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.orm import Session

from .models import Profile, Training, TrainingMetrics

LISBON = ZoneInfo("Europe/Lisbon")
CODES = ("RIT", "EXP", "VOL", "INT", "RES", "REG")
SMOOTH_WEIGHTS = (0.4, 0.3, 0.2, 0.1)     # semana atual, a anterior, ...
RES_MIN_S = 20 * 60
FLOOR = 30

# pontos de referência (valor, pontuação), por nível
ANCHORS: dict[str, dict[str, list[tuple[float, int]]]] = {
    "profissional": {
        "vmax": [(20, 40), (26, 70), (30, 85), (33, 95), (35, 99)],            # lit.: picos de ~28–35 km/h em jogo
        "hsr_per_h": [(2, 40), (10, 70), (20, 85), (30, 95), (40, 99)],        # estimativa
        "mean_acc": [(0.30, 40), (0.50, 70), (0.65, 85), (0.80, 95), (0.90, 99)],  # estimativa
        "km": [(5, 40), (15, 70), (25, 85), (35, 95), (45, 99)],               # estimativa (semana)
        "m_per_min": [(50, 40), (75, 70), (100, 85), (120, 95), (140, 99)],    # lit.: 9–14 km por jogo ≈ 100–155 m/min
        "high_pct": [(5, 40), (10, 70), (18, 85), (25, 95), (30, 99)],         # estimativa
        "res_ratio": [(0.70, 40), (0.85, 70), (0.95, 85), (1.00, 95), (1.05, 99)],
        "sessions": [(0, 30), (1, 50), (2, 70), (3, 85), (4, 95), (5, 99)],
    },
    "amador": {
        "vmax": [(16, 40), (22, 70), (26, 85), (29, 95), (31, 99)],
        "hsr_per_h": [(1, 40), (5, 70), (10, 85), (16, 95), (22, 99)],
        "mean_acc": [(0.25, 40), (0.40, 70), (0.55, 85), (0.70, 95), (0.80, 99)],
        "km": [(2, 40), (6, 70), (10, 85), (15, 95), (20, 99)],
        "m_per_min": [(35, 40), (55, 70), (75, 85), (90, 95), (105, 99)],
        "high_pct": [(2, 40), (6, 70), (12, 85), (18, 95), (24, 99)],
        "res_ratio": [(0.70, 40), (0.85, 70), (0.95, 85), (1.00, 95), (1.05, 99)],
        "sessions": [(0, 30), (1, 50), (2, 70), (3, 85), (4, 95), (5, 99)],
    },
}

# pesos da média geral por posição (os mesmos 6 atributos, importância diferente)
POSITION_GROUPS = {"DE": "defesa", "DC": "defesa", "DD": "defesa", "ME": "medio", "MC": "medio", "MD": "medio",
                   "EE": "extremo", "ED": "extremo", "PL": "avancado"}
WEIGHTS = {
    None: {c: 1.0 for c in CODES},
    "defesa": {"RIT": 1.0, "EXP": 0.9, "VOL": 1.0, "INT": 1.3, "RES": 1.3, "REG": 0.7},
    "medio": {"RIT": 0.9, "EXP": 0.9, "VOL": 1.4, "INT": 1.1, "RES": 1.3, "REG": 0.7},
    "extremo": {"RIT": 1.4, "EXP": 1.4, "VOL": 0.8, "INT": 1.0, "RES": 0.8, "REG": 0.6},
    "avancado": {"RIT": 1.3, "EXP": 1.4, "VOL": 0.8, "INT": 1.0, "RES": 0.8, "REG": 0.7},
}


def score(value: float | None, anchors: list[tuple[float, int]]) -> int | None:
    """Reta entre os pontos de referência; abaixo do primeiro desce devagar até 30; acima do último fica 99."""
    if value is None:
        return None
    (x0, y0), (x1, y1) = anchors[0], anchors[1]
    if value <= x0:
        return max(FLOOR, round(y0 - (x0 - value) / (x1 - x0) * (y1 - y0) / 3))
    for (xa, ya), (xb, yb) in zip(anchors, anchors[1:]):
        if value <= xb:
            return round(ya + (value - xa) / (xb - xa) * (yb - ya))
    return 99


def parse_utc(s: str | None) -> datetime | None:
    """"2026-12-14T18:00:00.00Z" (formato do tracker) → datetime em UTC. Funciona em qualquer Python 3.9+."""
    if not s:
        return None
    s = s.strip().replace("Z", "+00:00")
    if "." in s:
        head, rest = s.split(".", 1)
        frac = "".join(ch for ch in rest if ch.isdigit())
        tz = rest[len(frac):]
        s = f"{head}.{frac[:6].ljust(6, '0')}{tz}"
    try:
        d = datetime.fromisoformat(s)
    except ValueError:
        return None
    return d if d.tzinfo else d.replace(tzinfo=timezone.utc)


def local_day(t: Training) -> date:
    """Dia do treino na hora de Portugal (um treino às 00:30 de Lisboa conta no próprio dia)."""
    d = parse_utc(t.start_utc) or (t.created_at if t.created_at.tzinfo else t.created_at.replace(tzinfo=timezone.utc))
    return d.astimezone(LISBON).date()


def monday(d: date) -> date:
    return d - timedelta(days=d.weekday())


@dataclass
class WeekRaw:
    start: date
    sessions: int = 0
    vmax: float | None = None
    hsr: int = 0
    seconds: float = 0
    active_s: float = 0
    high_s: float = 0
    meters: float = 0
    accs: list[float] = field(default_factory=list)
    res: list[float] = field(default_factory=list)

    def values(self) -> dict:
        h = self.seconds / 3600
        return {
            "vmax": round(self.vmax, 1) if self.vmax is not None else None,
            "hsr_per_h": round(self.hsr / h, 1) if h > 0 else None,
            "mean_acc": round(sum(self.accs) / len(self.accs), 2) if self.accs else None,
            "km": round(self.meters / 1000, 2),
            "m_per_min": round(self.meters / (self.seconds / 60), 1) if self.seconds else None,
            "high_pct": round(self.high_s / self.active_s * 100, 1) if self.active_s else None,
            "res_ratio": round(sum(self.res) / len(self.res), 3) if self.res else None,
            "sessions": self.sessions,
        }


def week_scores(v: dict, a: dict[str, list[tuple[float, int]]], streak: int) -> dict[str, int | None]:
    def mix(parts: list[tuple[int | None, float]]) -> int | None:
        got = [(s, w) for s, w in parts if s is not None]
        return round(sum(s * w for s, w in got) / sum(w for _, w in got)) if got else None

    reg = score(v["sessions"], a["sessions"])
    if v["sessions"]:
        reg = min(99, reg + min(5, max(0, streak - 1)))   # +1 por cada semana seguida (até +5)
    return {
        "RIT": score(v["vmax"], a["vmax"]),
        "EXP": mix([(score(v["hsr_per_h"], a["hsr_per_h"]), 0.7), (score(v["mean_acc"], a["mean_acc"]), 0.3)]),
        "VOL": score(v["km"], a["km"]),
        "INT": mix([(score(v["m_per_min"], a["m_per_min"]), 0.6), (score(v["high_pct"], a["high_pct"]), 0.4)]),
        "RES": score(v["res_ratio"], a["res_ratio"]),
        "REG": reg,
    }


def build(db: Session, user_id: int, *, today: date | None = None) -> dict:
    profile = db.get(Profile, user_id)
    level = (profile.level if profile and profile.level in ANCHORS else "amador")
    position = profile.position if profile else None
    group = POSITION_GROUPS.get(position or "")
    weights = WEIGHTS[group]
    anchors = ANCHORS[level]

    rows = db.execute(select(Training, TrainingMetrics).join(TrainingMetrics, TrainingMetrics.training_id == Training.id)
                      .where(Training.user_id == user_id, Training.state == "complete",
                             Training.merged_into.is_(None))).all()
    weeks: dict[date, WeekRaw] = {}
    for t, m in rows:
        data = json.loads(m.data)
        wk = weeks.setdefault(monday(local_day(t)), WeekRaw(monday(local_day(t))))
        wk.sessions += 1
        wk.vmax = max(wk.vmax or 0.0, data["vmax_kmh"])
        wk.hsr += data["hsr_efforts"]["count"]
        wk.seconds += data["duration_s"]
        wk.meters += data["distance_m"]
        wk.active_s += data["active_s"]
        wk.high_s += sum(data["zones"]["time_s"][z] for z in ("corrida", "alta", "sprint"))
        if data["acceleration"]["mean_acc"]:
            wk.accs.append(data["acceleration"]["mean_acc"])
        if t.pel_stats and t.pel_end_s is not None and t.pel_start_s is not None and t.pel_end_s - t.pel_start_s >= RES_MIN_S:
            ratio = json.loads(t.pel_stats).get("ratio")
            if ratio is not None:
                wk.res.append(ratio)

    out = {"level": level, "position": position, "weights": weights, "anchors": anchors, "weeks": []}
    if not weeks:
        return out

    first = min(weeks)
    # a semana atual só entra quando tiver treinos: à segunda-feira o cartão não pode cair por uma semana que
    # ainda agora começou. As semanas vazias que já acabaram entram (parar de treinar baixa o cartão).
    this_week = monday(today or datetime.now(LISBON).date())
    last = max(this_week if this_week in weeks else this_week - timedelta(days=7), max(weeks))
    history: list[dict[str, int | None]] = []
    carried: dict[str, int | None] = {c: None for c in CODES}
    streak = 0
    prev_overall = None
    d = first
    while d <= last:
        wk = weeks.get(d, WeekRaw(d))
        streak = streak + 1 if wk.sessions else 0
        vals = wk.values()
        weekly = week_scores(vals, anchors, streak)
        history.insert(0, weekly)
        attrs: dict[str, int | None] = {}
        for c in CODES:
            got = [(h[c], w) for h, w in zip(history, SMOOTH_WEIGHTS) if h[c] is not None]
            # sem dados nas últimas 4 semanas: fica o último valor conhecido (VOL e REG nunca ficam sem dados)
            attrs[c] = round(sum(s * w for s, w in got) / sum(w for _, w in got)) if got else carried[c]
            carried[c] = attrs[c]
        have = [(attrs[c], weights[c]) for c in CODES if attrs[c] is not None]
        overall = round(sum(s * w for s, w in have) / sum(w for _, w in have)) if have else None
        out["weeks"].append({
            "from": d.isoformat(), "to": (d + timedelta(days=6)).isoformat(), "num": d.isocalendar()[1],
            "sessions": wk.sessions, "streak": streak, "raw": vals, "weekly": weekly, "attrs": attrs,
            "overall": overall, "delta": (overall - prev_overall) if overall is not None and prev_overall is not None else None,
        })
        prev_overall = overall
        d += timedelta(days=7)
    return out
