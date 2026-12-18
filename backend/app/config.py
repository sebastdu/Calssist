"""Configuração por variáveis de ambiente (ver .env.example na raiz do projeto)."""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path


def _bool(name: str, default: bool) -> bool:
    v = os.environ.get(name)
    return default if v is None else v.strip().lower() in {"1", "true", "yes", "on"}


def _int(name: str, default: int) -> int:
    v = os.environ.get(name)
    return default if v is None else int(v)


@dataclass(frozen=True)
class Settings:
    # onde ficam a base de dados e os CSV (volume do Docker)
    data_dir: Path = field(default_factory=lambda: Path(os.environ.get("CALSSIST_DATA_DIR", "./data")))
    # pasta com a build do site (web/dist); vazio = a API não serve o site
    static_dir: Path | None = field(default_factory=lambda: Path(p) if (p := os.environ.get("CALSSIST_STATIC_DIR")) else None)

    # produção: cookies só por HTTPS, sem /docs, HSTS
    production: bool = field(default_factory=lambda: _bool("CALSSIST_PRODUCTION", False))
    # origem pública do site, ex.: https://calssist.exemplo.pt (para verificar o Origin dos pedidos)
    public_origin: str = field(default_factory=lambda: os.environ.get("CALSSIST_PUBLIC_ORIGIN", "http://localhost:5173"))
    # só confiar no X-Forwarded-For quando a API está atrás do proxy da VM
    trust_proxy: bool = field(default_factory=lambda: _bool("CALSSIST_TRUST_PROXY", False))

    # sessões: expira após X horas sem uso, e no máximo Y dias desde o login
    session_idle_hours: int = field(default_factory=lambda: _int("CALSSIST_SESSION_IDLE_HOURS", 24 * 7))
    session_max_days: int = field(default_factory=lambda: _int("CALSSIST_SESSION_MAX_DAYS", 30))

    # limites de login (janela de 15 min)
    login_max_per_account: int = field(default_factory=lambda: _int("CALSSIST_LOGIN_MAX_PER_ACCOUNT", 5))
    login_max_per_ip: int = field(default_factory=lambda: _int("CALSSIST_LOGIN_MAX_PER_IP", 20))
    login_window_minutes: int = 15

    invite_days: int = 7

    # trackers (ver app/security/device_auth.py)
    # chave mestra que cifra as chaves HMAC dos trackers na BD (32 bytes em base64).
    # Em produção é obrigatória e fica FORA do volume /data (variável de ambiente ou secret do compose):
    # assim, quem copiar a BD não fica com as chaves. Em desenvolvimento cria-se sozinha em data/master.key.
    master_key: str | None = field(default_factory=lambda: os.environ.get("CALSSIST_MASTER_KEY") or None)
    pairing_code_minutes: int = field(default_factory=lambda: _int("CALSSIST_PAIRING_CODE_MINUTES", 10))
    # diferença máxima entre a hora do tracker e a do servidor
    device_clock_skew_s: int = field(default_factory=lambda: _int("CALSSIST_DEVICE_CLOCK_SKEW_S", 300))
    # falhas (emparelhar ou assinatura) por IP em 15 min antes de bloquear esse IP
    device_max_failures_per_ip: int = field(default_factory=lambda: _int("CALSSIST_DEVICE_MAX_FAILURES_PER_IP", 10))
    # falhas de emparelhamento no total (todos os IPs) em 15 min antes de suspender o emparelhamento
    pairing_max_failures_global: int = field(default_factory=lambda: _int("CALSSIST_PAIRING_MAX_FAILURES_GLOBAL", 50))

    @property
    def db_url(self) -> str:
        return f"sqlite:///{(self.data_dir / 'calssist.db').as_posix()}"

    @property
    def cookie_secure(self) -> bool:
        return self.production

    @property
    def session_cookie(self) -> str:
        # o prefixo __Host- obriga a Secure + Path=/ + sem Domain: o browser recusa cookies destes
        # vindos de subdomínios ou de HTTP. Só dá para usar com HTTPS (produção).
        return "__Host-calssist_session" if self.production else "calssist_session"

    @property
    def csrf_cookie(self) -> str:
        return "__Host-calssist_csrf" if self.production else "calssist_csrf"


_settings: Settings | None = None


def get_settings() -> Settings:
    global _settings
    if _settings is None:
        _settings = Settings()
    return _settings


def set_settings(s: Settings) -> None:
    """Para os testes."""
    global _settings
    _settings = s
