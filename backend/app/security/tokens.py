"""Tokens aleatórios. Na base de dados guarda-se só o SHA-256: quem copiar a BD não consegue usar os tokens."""
from __future__ import annotations

import hashlib
import hmac
import secrets


def new_token(nbytes: int = 32) -> str:
    """256 bits de aleatoriedade do sistema operativo, em base64 sem padding."""
    return secrets.token_urlsafe(nbytes)


def sha256_hex(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


def equal(a: str, b: str) -> bool:
    """Comparação em tempo constante."""
    return hmac.compare_digest(a.encode(), b.encode())


# convites: legíveis para escrever à mão (sem 0/O, 1/l/I), em grupos: K7QX-M3PA-ZT9R-4HWD (~80 bits)
_INVITE_ALPHABET = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"


def new_invite_code() -> str:
    raw = "".join(secrets.choice(_INVITE_ALPHABET) for _ in range(16))
    return "-".join(raw[i : i + 4] for i in range(0, 16, 4))


def normalize_invite(code: str) -> str:
    return "".join(ch for ch in code.upper() if ch.isalnum())
