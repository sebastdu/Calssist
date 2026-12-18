"""Calcula e guarda as métricas de um treino (chamado no fim do upload e pela CLI para recalcular)."""
from __future__ import annotations

import json
import logging

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from . import metrics
from .models import Profile, Training, TrainingMetrics, utcnow

log = logging.getLogger("calssist.metrics")

PERSONAL_MIN_SESSIONS = 3   # zonas pessoais só depois de haver treinos suficientes para saber a velocidade máxima


def personal_vmax(db: Session, user_id: int, exclude_id: int | None = None) -> float | None:
    """Velocidade máxima pessoal = a maior dos treinos anteriores (só com pelo menos 3 treinos)."""
    q = select(func.count(), func.max(TrainingMetrics.vmax_kmh)).join(Training, Training.id == TrainingMetrics.training_id) \
        .where(Training.user_id == user_id, Training.merged_into.is_(None))
    if exclude_id is not None:
        q = q.where(Training.id != exclude_id)
    n, vmax = db.execute(q).one()
    return float(vmax) if n >= PERSONAL_MIN_SESSIONS and vmax else None


def compute_and_store(db: Session, t: Training) -> TrainingMetrics | None:
    from .days import files_dir   # import aqui: days importa este módulo

    d = files_dir(t)
    gps = d / "gps.csv"
    if not gps.exists():
        return None
    profile = db.get(Profile, t.user_id)
    m = metrics.compute(gps, d / "imu.csv", weight_kg=profile.weight_kg if profile else None,
                        personal_vmax_kmh=personal_vmax(db, t.user_id, exclude_id=t.id))
    row = db.get(TrainingMetrics, t.id) or TrainingMetrics(training_id=t.id)
    row.version, row.distance_m, row.vmax_kmh = metrics.VERSION, m["distance_m"], m["vmax_kmh"]
    row.data = json.dumps(m, ensure_ascii=False)
    row.computed_at = utcnow()
    db.add(row)
    db.commit()
    return row


def refresh_peladinha(db: Session, t: Training) -> None:
    """Depois de juntar/separar: recalcula as metades da peladinha, ou tira-a se já não cabe no treino."""
    from .days import files_dir

    if t.pel_start_s is None or t.pel_end_s is None:
        return
    m = db.get(TrainingMetrics, t.id)
    gps = files_dir(t) / "gps.csv"
    if m is None or not gps.exists() or t.pel_end_s > json.loads(m.data)["duration_s"] + 1:
        t.pel_start_s = t.pel_end_s = t.pel_stats = None
    else:
        t.pel_stats = json.dumps(metrics.halves(gps, t.pel_start_s, t.pel_end_s))
    db.commit()


def safe_compute(db: Session, t: Training) -> None:
    """No fim do upload: um erro nas métricas nunca pode fazer falhar o envio (os CSV ficam guardados).
    Depois das métricas, junta-a à sessão anterior se for o resto do mesmo treino (app/days.py)."""
    from .days import regroup_after_upload

    try:
        compute_and_store(db, t)
        regroup_after_upload(db, t)
    except Exception:  # noqa: BLE001
        db.rollback()
        log.exception("métricas falharam no treino %s (fica por calcular; recalcula-se com a CLI)", t.id)
