"""Uma base de dados antiga (sem as colunas novas) é atualizada ao arrancar, sem perder nada."""
from __future__ import annotations

import sqlite3

from app import db as dbmod
from app.models import Profile, User


def test_old_database_gets_new_columns(tmp_path):
    path = tmp_path / "old.db"
    con = sqlite3.connect(path)
    con.executescript("""
        CREATE TABLE users (id INTEGER PRIMARY KEY, email VARCHAR(254) UNIQUE, name VARCHAR(80), password_hash VARCHAR(255),
                            is_admin BOOLEAN, is_active BOOLEAN, totp_secret_enc VARCHAR(255), created_at DATETIME, password_changed_at DATETIME);
        CREATE TABLE profiles (user_id INTEGER PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE, card_name VARCHAR(12),
                               position VARCHAR(2), foot VARCHAR(10), weight_kg FLOAT, height_cm INTEGER, birth_year INTEGER, updated_at DATETIME);
        INSERT INTO users VALUES (1, 'a@b.pt', 'A', 'x', 1, 1, NULL, '2026-12-01 10:00:00', '2026-12-01 10:00:00');
        INSERT INTO profiles VALUES (1, 'SEBAS', 'MC', 'direito', 70.0, 175, 2000, '2026-12-01 10:00:00');
    """)
    con.commit()
    con.close()

    dbmod.init_engine(f"sqlite:///{path.as_posix()}")
    s = dbmod.session_scope()
    p = s.get(Profile, 1)
    assert p.card_name == "SEBAS" and p.weight_kg == 70.0 and p.level == "amador"   # nada perdido, coluna nova com o padrão
    assert s.get(User, 1).email == "a@b.pt"
    s.close()
    dbmod.init_engine(f"sqlite:///{path.as_posix()}")   # arrancar outra vez não faz mal
