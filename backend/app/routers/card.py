"""Rota do cartão de jogador (o cálculo está em app/card.py)."""
from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from .. import card
from ..db import get_db
from ..deps import current_user
from ..models import User

router = APIRouter(prefix="/api/card", tags=["card"])


@router.get("")
def get_card(user: User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    """Todas as semanas desde o primeiro treino até à atual: atributos (média de 4 semanas), média geral,
    os valores reais por trás de cada atributo e os pontos de referência do nível escolhido no perfil."""
    return card.build(db, user.id)
