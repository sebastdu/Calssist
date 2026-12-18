"""Dias de treino, junção automática de sessões, recordes e evolução.

Junção automática: se o tracker falha a meio do treino (bateria, reinício, sessão terminada sem querer),
ficam 2 sessões. Duas sessões do mesmo dia (hora de Portugal) com menos de 30 min entre o fim de uma e o
início da outra contam como **um treino**:

- a 1.ª sessão é a principal; as outras ficam com `merged_into` = id da principal e deixam de aparecer
  sozinhas (lista, dia, cartão, recordes);
- os CSV juntam-se em `{pasta da principal}/merged/`, com a 2.ª parte logo a seguir à 1.ª (a pausa não conta
  como tempo de treino; fica registada em `parts.json`), e as métricas da principal calculam-se sobre isso;
- "Separar" no site marca a sessão com `no_merge` e ela volta a contar sozinha; "Juntar" desfaz isso.

Os originais nunca se alteram: separar e juntar só refazem a pasta `merged/` e as métricas.
"""
from __future__ import annotations

import csv
import json
import math
import shutil
from datetime import date, datetime, timedelta
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from . import metrics
from .card import LISBON, local_day, monday, parse_utc
from .models import Training, TrainingMetrics

MERGE_GAP_S = 30 * 60


# ---------- ficheiros ----------

def own_dir(t: Training) -> Path:
    from .routers.uploads import _dir   # import aqui: o router importa este módulo

    return _dir(t)


def files_dir(t: Training) -> Path:
    """Pasta com os CSV a usar nas métricas: a junção, se a sessão for a principal de um treino juntado."""
    m = own_dir(t) / "merged"
    return m if (m / "parts.json").exists() else own_dir(t)


def _last_t(gps: Path, imu: Path) -> float:
    last = 0.0
    if gps.exists():
        for p in metrics.read_gps(gps)[-1:]:
            last = p.t
    for r in metrics.read_imu(imu)[-1:]:
        last = max(last, float(r["t"]))
    return last


def _build_merged(group: list[Training]) -> None:
    out = own_dir(group[0]) / "merged"
    shutil.rmtree(out, ignore_errors=True)
    out.mkdir(parents=True)
    parts = []
    offset = 0.0
    prev_end: datetime | None = None
    with (out / "gps.csv").open("w", newline="") as fg, (out / "imu.csv").open("w", newline="") as fi:
        wg = wi = None
        for t in group:
            d = own_dir(t)
            start = start_dt(t)
            parts.append({"training_id": t.id, "number": t.number, "offset_s": offset,
                          "pause_s": round((start - prev_end).total_seconds()) if start and prev_end else None})
            if (d / "gps.csv").exists():
                with (d / "gps.csv").open(newline="") as f:
                    r = csv.DictReader(f)
                    if wg is None:
                        wg = csv.DictWriter(fg, fieldnames=r.fieldnames or [])
                        wg.writeheader()
                    for row in r:
                        try:
                            row["t_ms"] = str(int(row["t_ms"]) + int(offset * 1000))
                        except (KeyError, ValueError, TypeError):
                            continue
                        wg.writerow(row)
            if (d / "imu.csv").exists():
                with (d / "imu.csv").open(newline="") as f:
                    r = csv.DictReader(f)
                    if wi is None:
                        wi = csv.DictWriter(fi, fieldnames=r.fieldnames or [])
                        wi.writeheader()
                    for row in r:
                        try:
                            row["t_s"] = str(int(row["t_s"]) + int(offset))
                        except (KeyError, ValueError, TypeError):
                            continue
                        wi.writerow(row)
            # a parte seguinte começa 1 s depois do fim desta (em segundos inteiros, para o IMU alinhar)
            offset = float(math.ceil(offset + _last_t(d / "gps.csv", d / "imu.csv")) + 1)
            prev_end = end_dt(t)
    (out / "parts.json").write_text(json.dumps(parts))


def parts_of(t: Training) -> list[dict] | None:
    p = own_dir(t) / "merged" / "parts.json"
    return json.loads(p.read_text()) if p.exists() else None


# ---------- tempos ----------

def start_dt(t: Training) -> datetime | None:
    return parse_utc(t.start_utc)


def end_dt(t: Training, db: Session | None = None) -> datetime | None:
    e = parse_utc(t.end_utc)
    if e:
        return e
    s = start_dt(t)
    if s and db is not None:
        m = db.get(TrainingMetrics, t.id)
        if m:
            return s + timedelta(seconds=json.loads(m.data)["duration_s"])
    return s


# ---------- junção ----------

def _complete(db: Session, user_id: int) -> list[Training]:
    return list(db.scalars(select(Training).where(Training.user_id == user_id, Training.state == "complete")))


def regroup_day(db: Session, user_id: int, day: date) -> None:
    """Refaz os grupos de um dia e recalcula o que mudou."""
    from .training_metrics import compute_and_store, refresh_peladinha

    ts = sorted((t for t in _complete(db, user_id) if local_day(t) == day),
                key=lambda t: (start_dt(t) or datetime.max.replace(tzinfo=LISBON), t.id))
    groups: list[list[Training]] = []
    for t in ts:
        s = start_dt(t)
        if groups and not t.no_merge and s is not None:
            prev_end = end_dt(groups[-1][-1], db)
            if prev_end is not None and (s - prev_end).total_seconds() < MERGE_GAP_S:
                groups[-1].append(t)
                continue
        groups.append([t])

    for g in groups:
        primary = g[0]
        want = [t.id for t in g]
        have = [p["training_id"] for p in (parts_of(primary) or [])] or [primary.id]
        primary.merged_into = None
        for c in g[1:]:
            c.merged_into = primary.id
        db.commit()
        if want == have:
            continue
        if len(g) > 1:
            _build_merged(g)
        else:
            shutil.rmtree(own_dir(primary) / "merged", ignore_errors=True)
        compute_and_store(db, primary)
        refresh_peladinha(db, primary)


def regroup_after_upload(db: Session, t: Training) -> None:
    regroup_day(db, t.user_id, local_day(t))


# ---------- dias, recordes, evolução ----------

def trainings(db: Session, user_id: int) -> list[tuple[Training, dict]]:
    """Treinos completos (só as sessões principais), com as métricas, por ordem de início."""
    rows = db.execute(select(Training, TrainingMetrics).join(TrainingMetrics, TrainingMetrics.training_id == Training.id)
                      .where(Training.user_id == user_id, Training.state == "complete", Training.merged_into.is_(None))).all()
    out = [(t, json.loads(m.data)) for t, m in rows]
    out.sort(key=lambda r: (start_dt(r[0]) or datetime.max.replace(tzinfo=LISBON), r[0].id))
    return out


def _brief(t: Training, m: dict) -> dict:
    s = start_dt(t)
    return {
        "id": t.id, "label": t.label, "start_local": s.astimezone(LISBON).isoformat(timespec="minutes") if s else None,
        "parts": parts_of(t), "distance_m": m["distance_m"], "duration_s": m["duration_s"], "active_s": m["active_s"],
        "vmax_kmh": m["vmax_kmh"], "m_per_min": m["m_per_min"], "sprints": m["sprints"]["count"],
        "hsr_efforts": m["hsr_efforts"]["count"], "longest_continuous_s": m["longest_continuous_s"],
        "kcal": m["energy"].get("kcal"), "player_load": m["imu"].get("player_load"),
        "peladinha": t.pel_start_s is not None,
        # tempo por zona como o site o mostra: parado (< 3 km/h), andar, trote, corrida, sprint (> 19,8)
        "zone_s": _zone_s(m),
    }


def _zone_s(m: dict) -> list[int]:
    z = m["zones"]["time_s"]
    still = max(0, m["duration_s"] - m["active_s"])
    return [still, max(0, z["andar"] - still), z["trote"], z["corrida"], z["alta"] + z["sprint"]]


def _totals(items: list[dict]) -> dict:
    def s(k: str) -> float | None:
        vals = [i[k] for i in items if i[k] is not None]
        return round(sum(vals), 1) if vals else None

    dur = sum(i["duration_s"] for i in items)
    dist = sum(i["distance_m"] for i in items)
    return {
        "trainings": len(items), "distance_m": dist, "duration_s": dur, "active_s": sum(i["active_s"] for i in items),
        "vmax_kmh": max(i["vmax_kmh"] for i in items), "m_per_min": round(dist / (dur / 60), 1) if dur else 0.0,
        "sprints": sum(i["sprints"] for i in items), "hsr_efforts": sum(i["hsr_efforts"] for i in items),
        "longest_continuous_s": max(i["longest_continuous_s"] for i in items), "kcal": s("kcal"),
        "player_load": s("player_load"),
    }


def days(db: Session, user_id: int, frm: date | None = None, to: date | None = None) -> list[dict]:
    by_day: dict[date, list[dict]] = {}
    for t, m in trainings(db, user_id):
        d = local_day(t)
        if (frm and d < frm) or (to and d > to):
            continue
        by_day.setdefault(d, []).append(_brief(t, m))
    return [{"date": d.isoformat(), "trainings": items, "totals": _totals(items)} for d, items in sorted(by_day.items())]


RECORDS = [  # (chave, nome, unidade)
    ("vmax_kmh", "Velocidade máxima", "km/h"),
    ("distance_m", "Distância num treino", "m"),
    ("sprints", "Sprints num treino", ""),
    ("hsr_efforts", "Esforços > 19,8 km/h", ""),
    ("m_per_min", "Metros por minuto", "m/min"),
    ("longest_continuous_s", "Maior período contínuo", "s"),
    ("kcal", "Calorias num treino", "kcal"),
    ("player_load", "PlayerLoad", ""),
]


def records(db: Session, user_id: int) -> list[dict]:
    """O melhor de cada métrica, com a data. O m/min só conta treinos de 20 min ou mais."""
    briefs = [(local_day(t), _brief(t, m)) for t, m in trainings(db, user_id)]
    out = []
    for key, name, unit in RECORDS:
        cands = [(b[key], d, b["id"]) for d, b in briefs if b[key] is not None
                 and (key != "m_per_min" or b["duration_s"] >= 20 * 60)]
        if not cands:
            out.append({"key": key, "name": name, "unit": unit, "value": None, "date": None, "training_id": None})
            continue
        best = max(cands, key=lambda c: (c[0], -c[1].toordinal()))   # empate: fica o mais antigo
        out.append({"key": key, "name": name, "unit": unit, "value": best[0], "date": best[1].isoformat(),
                    "training_id": best[2]})
    return out


def evolution(db: Session, user_id: int, group: str = "week") -> list[dict]:
    """Totais por dia, semana (segunda a domingo) ou mês, para os gráficos."""
    buckets: dict[date, list[dict]] = {}
    for d in days(db, user_id):
        day = date.fromisoformat(d["date"])
        key = day if group == "day" else monday(day) if group == "week" else day.replace(day=1)
        buckets.setdefault(key, []).extend(d["trainings"])
    return [{"from": k.isoformat(), **_totals(v)} for k, v in sorted(buckets.items())]
