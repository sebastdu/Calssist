"""Palavras-passe: Argon2id, regras e lista de palavras-passe comuns.

Regras (seguem o NIST SP 800-63B):
- 12 a 128 caracteres; qualquer carácter, espaços incluídos (frases-passe são bem-vindas)
- não pode ser uma palavra-passe comum, nem conter o email ou o nome
- sem regras de "uma maiúscula + um símbolo": tornam as palavras-passe previsíveis, não mais fortes
"""
from __future__ import annotations

import unicodedata
from functools import lru_cache
from pathlib import Path

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError

# Argon2id com os parâmetros recomendados pelo OWASP (m=19 MiB, t=2, p=1) arredondados para cima.
# ~40–80 ms por verificação na VM: lento para quem tenta adivinhar, rápido para quem entra.
_hasher = PasswordHasher(time_cost=3, memory_cost=19 * 1024, parallelism=1, hash_len=32, salt_len=16)

MIN_LEN = 12
MAX_LEN = 128

# hash "falso" para gastar o mesmo tempo quando o email não existe (não revela que contas existem)
_DUMMY_HASH = _hasher.hash("calssist-dummy-password-for-timing")


def normalize(password: str) -> str:
    # NFKC: "é" escrito de formas diferentes dá o mesmo resultado em qualquer teclado
    return unicodedata.normalize("NFKC", password)


def hash_password(password: str) -> str:
    return _hasher.hash(normalize(password))


def verify_password(stored_hash: str | None, password: str) -> bool:
    """Verifica em tempo constante. Com stored_hash=None corre na mesma contra um hash falso."""
    try:
        return _hasher.verify(stored_hash or _DUMMY_HASH, normalize(password)) and stored_hash is not None
    except (VerifyMismatchError, VerificationError, InvalidHashError):
        return False


def needs_rehash(stored_hash: str) -> bool:
    """True se os parâmetros do Argon2 mudaram desde que a palavra-passe foi guardada."""
    return _hasher.check_needs_rehash(stored_hash)


@lru_cache(maxsize=1)
def _common() -> frozenset[str]:
    f = Path(__file__).with_name("common_passwords.txt")
    return frozenset(line.strip().lower() for line in f.read_text(encoding="utf-8").splitlines() if line.strip())


def password_problems(password: str, *, email: str = "", name: str = "") -> list[str]:
    """Lista de problemas (vazia = aceite). Mensagens em português para mostrar no site."""
    p = normalize(password)
    low = p.lower()
    problems: list[str] = []
    if len(p) < MIN_LEN:
        problems.append(f"Tem de ter pelo menos {MIN_LEN} caracteres.")
    if len(p) > MAX_LEN:
        problems.append(f"Não pode ter mais de {MAX_LEN} caracteres.")
    if low in _common() or low.strip("0123456789!. ") in _common():
        problems.append("É uma palavra-passe demasiado comum.")
    if len(set(low)) <= 3:
        problems.append("Tem caracteres repetidos demais.")
    local = email.split("@")[0].lower()
    if len(local) >= 4 and local in low:
        problems.append("Não pode conter o teu email.")
    for part in name.lower().split():
        if len(part) >= 4 and part in low:
            problems.append("Não pode conter o teu nome.")
            break
    return problems
