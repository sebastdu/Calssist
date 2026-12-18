from __future__ import annotations

import re
from datetime import datetime, timezone
from typing import Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator


class LoginIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    email: EmailStr
    password: str = Field(min_length=1, max_length=256)

    @field_validator("email")
    @classmethod
    def lower(cls, v: str) -> str:
        return v.strip().lower()


class RegisterIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    invite: str = Field(min_length=8, max_length=40)
    email: EmailStr
    name: str = Field(min_length=1, max_length=80)
    password: str = Field(min_length=1, max_length=256)

    @field_validator("email")
    @classmethod
    def lower(cls, v: str) -> str:
        return v.strip().lower()

    @field_validator("name")
    @classmethod
    def clean_name(cls, v: str) -> str:
        v = " ".join(v.split())
        if not v:
            raise ValueError("Nome vazio.")
        return v


class PasswordChangeIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    current: str = Field(min_length=1, max_length=256)
    new: str = Field(min_length=1, max_length=256)


class UserOut(BaseModel):
    id: int
    email: str
    name: str
    is_admin: bool


class SessionOut(BaseModel):
    id: int
    created_at: datetime
    last_seen_at: datetime
    ip: str | None
    user_agent: str | None
    current: bool


class InviteIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    email: EmailStr | None = None
    note: str | None = Field(default=None, max_length=120)
    days: int = Field(default=7, ge=1, le=30)


class InviteOut(BaseModel):
    id: int
    email: str | None
    note: str | None
    created_at: datetime
    expires_at: datetime
    used_at: datetime | None
    revoked_at: datetime | None
    status: str


class InviteCreated(InviteOut):
    code: str  # só aparece uma vez, na criação


POSITIONS = ("DE", "ME", "EE", "DC", "MC", "PL", "DD", "MD", "ED")
_CARD_NAME = re.compile(r"^[A-Za-zÀ-ÖØ-öø-ÿ][A-Za-zÀ-ÖØ-öø-ÿ .'-]{0,11}$")


class ProfileIn(BaseModel):
    """Todos os campos são opcionais; null apaga o valor."""

    model_config = ConfigDict(extra="forbid")
    card_name: str | None = Field(default=None, max_length=12)
    position: Literal["DE", "ME", "EE", "DC", "MC", "PL", "DD", "MD", "ED"] | None = None
    foot: Literal["esquerdo", "direito", "ambos"] | None = None
    weight_kg: float | None = Field(default=None, ge=30, le=200)
    height_cm: int | None = Field(default=None, ge=120, le=230)
    birth_year: int | None = None
    level: Literal["amador", "profissional"] = "amador"

    @field_validator("card_name")
    @classmethod
    def clean_card_name(cls, v: str | None) -> str | None:
        if v is None:
            return None
        v = " ".join(v.split()).upper()
        if not v:
            return None
        if not _CARD_NAME.match(v):
            raise ValueError("Só letras, espaços, hífen e apóstrofo (até 12).")
        return v

    @field_validator("birth_year")
    @classmethod
    def plausible_year(cls, v: int | None) -> int | None:
        if v is None:
            return None
        now = datetime.now(timezone.utc).year
        if not now - 90 <= v <= now - 10:
            raise ValueError("Ano de nascimento fora do intervalo.")
        return v


class ProfileOut(BaseModel):
    card_name: str | None
    position: str | None
    foot: str | None
    weight_kg: float | None
    height_cm: int | None
    birth_year: int | None
    level: str
    member_since: datetime


class SecurityOut(BaseModel):
    password_changed_at: datetime
    failed_logins_30d: int
    open_sessions: int
    two_factor: bool


class DeleteAccountIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    password: str = Field(min_length=1, max_length=256)
    confirm: Literal["APAGAR"]


# ---------- trackers ----------

class PairIn(BaseModel):
    """O que o tracker manda para se emparelhar (o pedido ainda não vai assinado: a chave vai aqui)."""

    model_config = ConfigDict(extra="forbid")
    code: str = Field(pattern=r"^\d{6}$")
    key: str = Field(pattern=r"^[0-9a-fA-F]{64}$", description="32 bytes aleatórios em hex, gerados no tracker")
    hw: str | None = Field(default=None, max_length=40)
    fw: str | None = Field(default=None, max_length=20)


class PairOut(BaseModel):
    device_id: str
    name: str
    server_time: int


class PairingCodeOut(BaseModel):
    code: str
    expires_at: datetime


class TrackerOut(BaseModel):
    id: str
    name: str
    hw: str | None
    fw: str | None
    paired_at: datetime
    last_seen_at: datetime | None
    revoked: bool


class TrackerRenameIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str = Field(min_length=1, max_length=40)



# ---------- upload dos treinos ----------

class FileCheck(BaseModel):
    model_config = ConfigDict(extra="forbid")
    size: int = Field(ge=0, le=50 * 1024 * 1024)
    sha256: str = Field(pattern=r"^[0-9a-fA-F]{64}$")


class CompleteIn(BaseModel):
    """O que o tracker diz ter enviado; a API só fecha a sessão se o tamanho e o SHA-256 baterem certo."""

    model_config = ConfigDict(extra="forbid")
    files: dict[str, FileCheck] = Field(min_length=1, max_length=4)


class TrainingOut(BaseModel):
    id: int
    device_id: str
    number: int
    start_utc: str | None
    end_utc: str | None
    state: str
    bytes_total: int
    created_at: datetime
    completed_at: datetime | None
    summary: dict | None = None     # distância, vmax, sprints, kcal (na lista)
    metrics: dict | None = None     # tudo (só no detalhe)
    label: str | None = None        # treino | jogo
    peladinha: dict | None = None   # {start_s, end_s, stats}
    merged_into: int | None = None  # esta sessão é parte do treino com este id
    parts: list[dict] | None = None # treino juntado: as partes (id, início na linha do tempo, pausa)


class PeladinhaIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    start_s: int = Field(ge=0, le=6 * 3600)
    end_s: int = Field(ge=1, le=6 * 3600)


class TrainingPatchIn(BaseModel):
    """Só os campos enviados mudam; peladinha = null tira a marcação."""

    model_config = ConfigDict(extra="forbid")
    label: Literal["treino", "jogo"] | None = None
    peladinha: PeladinhaIn | None = None
