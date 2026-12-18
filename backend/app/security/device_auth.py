"""Autenticação dos trackers: emparelhamento + pedidos assinados com HMAC-SHA256.

Cada pedido do tracker leva 4 headers:

    X-Device-Id:  trk-7QXM3PAZ                (dado pela API no emparelhamento)
    X-Timestamp:  1797206400                  (segundos Unix, UTC; do NTP ou do GPS)
    X-Nonce:      9f2c4e1a7b3d5f60            (aleatório, 16–64 caracteres [A-Za-z0-9_-], nunca repetido)
    X-Signature:  hex(HMAC-SHA256(chave, texto_canónico))   (64 caracteres, minúsculas)

O texto canónico são 7 linhas separadas por "\\n" (sem "\\n" no fim):

    CALSSIST-HMAC-SHA256
    POST                                       (método, maiúsculas)
    /api/devices/trk-7QXM3PAZ/ping             (caminho, com "?query" se houver)
    trk-7QXM3PAZ
    1797206400
    9f2c4e1a7b3d5f60
    e3b0c442...b855                            (SHA-256 do corpo em hex; corpo vazio também conta)

A API refaz o texto com o que recebeu e compara as assinaturas. Assim:
- sem a chave não se consegue fazer um pedido válido;
- se alguém mudar o corpo, o caminho ou o método pelo caminho, a assinatura deixa de bater;
- um pedido copiado não serve depois de 5 minutos (timestamp) nem antes disso (nonce já usado).
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import logging
import os
import re
import secrets
from pathlib import Path

from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from ..config import get_settings

log = logging.getLogger("calssist.devices")

SCHEME = "CALSSIST-HMAC-SHA256"
KEY_BYTES = 32
NONCE_RE = re.compile(r"^[A-Za-z0-9_-]{16,64}$")
SIG_RE = re.compile(r"^[0-9a-f]{64}$")
DEVICE_ID_RE = re.compile(r"^trk-[A-Z2-9]{8}$")

_ID_ALPHABET = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"


# ---------- assinatura ----------

def body_sha256(body: bytes) -> str:
    return hashlib.sha256(body).hexdigest()


def canonical_string(method: str, path: str, device_id: str, timestamp: str, nonce: str, body_hash: str) -> str:
    return "\n".join([SCHEME, method.upper(), path, device_id, timestamp, nonce, body_hash])


def sign(key: bytes, canonical: str) -> str:
    return hmac.new(key, canonical.encode(), hashlib.sha256).hexdigest()


def signature_ok(key: bytes, canonical: str, signature: str) -> bool:
    return hmac.compare_digest(sign(key, canonical), signature.lower())


# ---------- ids e códigos ----------

def new_device_id() -> str:
    return "trk-" + "".join(secrets.choice(_ID_ALPHABET) for _ in range(8))


def new_pairing_code() -> str:
    return f"{secrets.randbelow(1_000_000):06d}"


# ---------- chaves cifradas na BD (AES-256-GCM com a chave mestra) ----------

def _master_key() -> bytes:
    s = get_settings()
    if s.master_key:
        raw = base64.urlsafe_b64decode(s.master_key + "=" * (-len(s.master_key) % 4))
        if len(raw) != 32:
            raise RuntimeError("CALSSIST_MASTER_KEY tem de ter 32 bytes em base64.")
        return raw
    if s.production:
        raise RuntimeError("Falta CALSSIST_MASTER_KEY (obrigatória em produção). Gera com: python -m app.cli gen-master-key")
    # desenvolvimento: cria e reutiliza data/master.key
    path: Path = s.data_dir / "master.key"
    if not path.exists():
        s.data_dir.mkdir(parents=True, exist_ok=True)
        path.write_text(base64.urlsafe_b64encode(os.urandom(32)).decode().rstrip("="))
        log.warning("Criada chave mestra de desenvolvimento em %s", path)
    txt = path.read_text().strip()
    return base64.urlsafe_b64decode(txt + "=" * (-len(txt) % 4))


def encrypt_key(device_id: str, key: bytes) -> str:
    nonce = os.urandom(12)
    ct = AESGCM(_master_key()).encrypt(nonce, key, device_id.encode())  # o id entra como AAD: a chave só serve àquele tracker
    return "v1:" + base64.b64encode(nonce + ct).decode()


def decrypt_key(device_id: str, key_enc: str) -> bytes:
    if not key_enc.startswith("v1:"):
        raise ValueError("Formato de chave desconhecido.")
    raw = base64.b64decode(key_enc[3:])
    return AESGCM(_master_key()).decrypt(raw[:12], raw[12:], device_id.encode())
