"""Rotas do site para os dias, os recordes e a evolução (o cálculo está em app/days.py)."""
from __future__ import annotations

from datetime import date
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from .. import days as D
from ..db import get_db
from ..deps import current_user
from ..models import TrainingMetrics, User

router = APIRouter(prefix="/api", tags=["days"])


@router.get("/days")
def list_days(frm: date | None = None, to: date | None = None, user: User = Depends(current_user),
              db: Session = Depends(get_db)) -> list[dict]:
    """Um item por dia com treino (hora de Portugal): os treinos do dia e os totais. ?frm=AAAA-MM-DD&to=..."""
    return D.days(db, user.id, frm, to)


@router.get("/days/{day}")
def get_day(day: date, user: User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    """Um dia: os totais e, para cada treino, as métricas completas."""
    found = D.days(db, user.id, day, day)
    if not found:
        raise HTTPException(404, "Não há treinos nesse dia.")
    out = found[0]
    for item in out["trainings"]:
        m = db.get(TrainingMetrics, item["id"])
        item["metrics"] = D.json.loads(m.data) if m else None
    return out


@router.get("/records")
def get_records(user: User = Depends(current_user), db: Session = Depends(get_db)) -> list[dict]:
    return D.records(db, user.id)


@router.get("/evolution")
def get_evolution(group: Literal["day", "week", "month"] = "week", user: User = Depends(current_user),
                  db: Session = Depends(get_db)) -> list[dict]:
    return D.evolution(db, user.id, group)
