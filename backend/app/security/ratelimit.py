"""Limite de tentativas de login (guardado no SQLite, sobrevive a reinícios).

- Por conta: N falhas em 15 min bloqueiam essa conta durante o resto da janela.
- Por IP: M falhas em 15 min (de qualquer conta) bloqueiam esse IP.
O bloqueio por conta trava quem tenta adivinhar a tua palavra-passe; o por IP trava quem tenta
muitas contas ao mesmo tempo. A resposta é sempre igual, exista ou não a conta.
"""
from __future__ import annotations

from datetime import timedelta

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from ..config import get_settings
from ..models import LoginAttempt, utcnow


def _since():
    return utcnow() - timedelta(minutes=get_settings().login_window_minutes)


def is_blocked(db: Session, email: str, ip: str) -> bool:
    s = get_settings()
    since = _since()
    by_acc = db.scalar(select(func.count()).select_from(LoginAttempt).where(LoginAttempt.email == email, LoginAttempt.at > since)) or 0
    by_ip = db.scalar(select(func.count()).select_from(LoginAttempt).where(LoginAttempt.ip == ip, LoginAttempt.at > since)) or 0
    return by_acc >= s.login_max_per_account or by_ip >= s.login_max_per_ip


def record_failure(db: Session, email: str, ip: str) -> None:
    db.add(LoginAttempt(email=email, ip=ip))
    # limpeza: falhas com mais de 1 dia já não contam para nada
    db.execute(delete(LoginAttempt).where(LoginAttempt.at < utcnow() - timedelta(days=1)))


def clear_failures(db: Session, email: str) -> None:
    db.execute(delete(LoginAttempt).where(LoginAttempt.email == email))
