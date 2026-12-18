"""Ligação ao SQLite (modo WAL, chaves estrangeiras ligadas)."""
from __future__ import annotations

from collections.abc import Iterator

from sqlalchemy import create_engine, event
from sqlalchemy.engine import Engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from .config import get_settings


class Base(DeclarativeBase):
    pass


_engine: Engine | None = None
_SessionLocal: sessionmaker[Session] | None = None


def _sqlite_pragmas(dbapi_conn, _record) -> None:  # noqa: ANN001
    cur = dbapi_conn.cursor()
    cur.execute("PRAGMA journal_mode=WAL")
    cur.execute("PRAGMA foreign_keys=ON")
    cur.execute("PRAGMA busy_timeout=5000")
    cur.close()


def init_engine(url: str | None = None) -> Engine:
    global _engine, _SessionLocal
    s = get_settings()
    if url is None:
        s.data_dir.mkdir(parents=True, exist_ok=True)
        url = s.db_url
    _engine = create_engine(url, connect_args={"check_same_thread": False})
    event.listen(_engine, "connect", _sqlite_pragmas)
    _SessionLocal = sessionmaker(bind=_engine, expire_on_commit=False)
    from . import models  # noqa: F401  (regista as tabelas)

    Base.metadata.create_all(_engine)
    _ensure_columns(_engine)
    return _engine


# Colunas acrescentadas a tabelas que já existiam. O create_all cria tabelas novas mas não mexe nas
# existentes; aqui acrescenta-se o que faltar (só ADD COLUMN, nunca apaga nem muda nada).
# Nomes fixos daqui, nunca vindos de fora.
_ADDED_COLUMNS = [
    ("profiles", "level", "VARCHAR(12) NOT NULL DEFAULT 'amador'"),
    ("trainings", "label", "VARCHAR(10)"),
    ("trainings", "pel_start_s", "INTEGER"),
    ("trainings", "pel_end_s", "INTEGER"),
    ("trainings", "pel_stats", "TEXT"),
    ("trainings", "merged_into", "INTEGER"),
    ("trainings", "no_merge", "BOOLEAN NOT NULL DEFAULT 0"),
]


def _ensure_columns(engine: Engine) -> None:
    with engine.begin() as conn:
        for table, column, ddl in _ADDED_COLUMNS:
            existing = {row[1] for row in conn.exec_driver_sql(f"PRAGMA table_info({table})")}
            if existing and column not in existing:
                conn.exec_driver_sql(f"ALTER TABLE {table} ADD COLUMN {column} {ddl}")


def get_db() -> Iterator[Session]:
    if _SessionLocal is None:
        init_engine()
    assert _SessionLocal is not None
    db = _SessionLocal()
    try:
        yield db
    finally:
        db.close()


def session_scope() -> Session:
    """Para a CLI: uma sessão simples."""
    if _SessionLocal is None:
        init_engine()
    assert _SessionLocal is not None
    return _SessionLocal()
