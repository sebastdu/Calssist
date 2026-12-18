"""Tabelas: contas, perfil, trackers (emparelhamento) e treinos enviados. As métricas vêm a seguir."""
from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .db import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    email: Mapped[str] = mapped_column(String(254), unique=True, index=True)  # guardado em minúsculas
    name: Mapped[str] = mapped_column(String(80))
    password_hash: Mapped[str] = mapped_column(String(255))
    is_admin: Mapped[bool] = mapped_column(Boolean, default=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    # 2FA (TOTP) preparado para mais tarde
    totp_secret_enc: Mapped[str | None] = mapped_column(String(255), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    password_changed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    sessions: Mapped[list[AuthSession]] = relationship(back_populates="user", cascade="all, delete-orphan")
    profile: Mapped[Profile | None] = relationship(back_populates="user", cascade="all, delete-orphan", uselist=False)


class Profile(Base):
    """Perfil de jogador: o que aparece no cartão e entra nos cálculos (calorias, FC máxima).
    Tabela à parte (e não colunas em users) para o create_all a criar também em bases de dados que já existem."""

    __tablename__ = "profiles"

    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    card_name: Mapped[str | None] = mapped_column(String(12), nullable=True)
    position: Mapped[str | None] = mapped_column(String(2), nullable=True)  # DE, ME, EE, DC, MC, PL, DD, MD, ED
    foot: Mapped[str | None] = mapped_column(String(10), nullable=True)  # esquerdo, direito, ambos
    weight_kg: Mapped[float | None] = mapped_column(Float, nullable=True)
    height_cm: Mapped[int | None] = mapped_column(Integer, nullable=True)
    birth_year: Mapped[int | None] = mapped_column(Integer, nullable=True)
    # nível da carta e das zonas: "amador" (pontos de referência para amadores) ou "profissional" (literatura)
    level: Mapped[str] = mapped_column(String(12), default="amador", server_default="amador")
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)

    user: Mapped[User] = relationship(back_populates="profile")


class AuthSession(Base):
    """Sessão de login. O token só existe no cookie; aqui guarda-se o SHA-256 dele."""

    __tablename__ = "auth_sessions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    last_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))  # limite absoluto
    ip: Mapped[str | None] = mapped_column(String(45), nullable=True)
    user_agent: Mapped[str | None] = mapped_column(String(255), nullable=True)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    user: Mapped[User] = relationship(back_populates="sessions")


class Invite(Base):
    """Convite de registo: o código só é mostrado quando é criado; aqui guarda-se o SHA-256."""

    __tablename__ = "invites"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    code_hash: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    email: Mapped[str | None] = mapped_column(String(254), nullable=True)  # se definido, só esse email o pode usar
    note: Mapped[str | None] = mapped_column(String(120), nullable=True)
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    used_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class LoginAttempt(Base):
    """Tentativas de login falhadas, para o limite por conta e por IP."""

    __tablename__ = "login_attempts"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    email: Mapped[str] = mapped_column(String(254), index=True)
    ip: Mapped[str] = mapped_column(String(45), index=True)
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)


class Device(Base):
    """Tracker emparelhado. A chave HMAC fica cifrada com a chave mestra (CALSSIST_MASTER_KEY)."""

    __tablename__ = "devices"

    id: Mapped[str] = mapped_column(String(16), primary_key=True)  # ex.: trk-7QXM3PAZ
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(40))
    hw: Mapped[str | None] = mapped_column(String(40), nullable=True)
    fw: Mapped[str | None] = mapped_column(String(20), nullable=True)
    key_enc: Mapped[str] = mapped_column(String(200))
    paired_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    last_seen_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_ip: Mapped[str | None] = mapped_column(String(45), nullable=True)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class PairingCode(Base):
    """Código de 6 dígitos para emparelhar um tracker. Uso único, expira em poucos minutos."""

    __tablename__ = "pairing_codes"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    code_hash: Mapped[str] = mapped_column(String(64), index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    device_id: Mapped[str | None] = mapped_column(String(16), nullable=True)


class DeviceNonce(Base):
    """Nonces já usados (anti-repetição). Só é preciso guardá-los enquanto o timestamp seria aceite."""

    __tablename__ = "device_nonces"

    device_id: Mapped[str] = mapped_column(String(16), primary_key=True)
    nonce: Mapped[str] = mapped_column(String(64), primary_key=True)
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)


class DeviceAuthFailure(Base):
    """Falhas de emparelhamento e de assinatura, para o limite por IP."""

    __tablename__ = "device_auth_failures"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    kind: Mapped[str] = mapped_column(String(10))  # pair | sig
    ip: Mapped[str] = mapped_column(String(45), index=True)
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)


class Training(Base):
    """Uma sessão gravada pelo tracker (um treino ou parte dele). Os CSV ficam em disco:
    {data_dir}/sessions/{user_id}/{device_id}/{number:06d}/gps.csv e imu.csv"""

    __tablename__ = "trainings"
    __table_args__ = (UniqueConstraint("device_id", "number", name="uq_training_device_number"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    device_id: Mapped[str] = mapped_column(ForeignKey("devices.id", ondelete="CASCADE"), index=True)
    number: Mapped[int] = mapped_column(Integer)          # número da sessão no tracker (pasta 000001, ...)
    meta: Mapped[str] = mapped_column(Text)               # meta.json tal como veio do tracker
    start_utc: Mapped[str | None] = mapped_column(String(40), nullable=True)
    end_utc: Mapped[str | None] = mapped_column(String(40), nullable=True)
    state: Mapped[str] = mapped_column(String(12), default="uploading")   # uploading | complete
    bytes_total: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # marcado no site: etiqueta e onde está a peladinha (segundos desde o início da sessão)
    label: Mapped[str | None] = mapped_column(String(10), nullable=True)      # treino | jogo
    pel_start_s: Mapped[int | None] = mapped_column(Integer, nullable=True)
    pel_end_s: Mapped[int | None] = mapped_column(Integer, nullable=True)
    pel_stats: Mapped[str | None] = mapped_column(Text, nullable=True)        # metades da peladinha (JSON), para o RES
    # junção automática (app/days.py): uma falha a meio do treino dá 2 sessões que contam como 1
    merged_into: Mapped[int | None] = mapped_column(Integer, nullable=True, index=True)   # id da 1.ª sessão do treino
    no_merge: Mapped[bool] = mapped_column(Boolean, default=False, server_default="0")    # "separar" no site


class TrainingMetrics(Base):
    """Métricas calculadas de um treino (app/metrics.py). Tabela à parte, para o create_all a criar
    também em bases de dados que já existem. `data` tem o resultado completo em JSON."""

    __tablename__ = "training_metrics"

    training_id: Mapped[int] = mapped_column(ForeignKey("trainings.id", ondelete="CASCADE"), primary_key=True)
    version: Mapped[int] = mapped_column(Integer)
    distance_m: Mapped[int] = mapped_column(Integer)
    vmax_kmh: Mapped[float] = mapped_column(Float)
    data: Mapped[str] = mapped_column(Text)
    computed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class AuditLog(Base):
    """Registo de eventos de segurança (logins, palavras-passe, convites, sessões)."""

    __tablename__ = "audit_log"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)
    event: Mapped[str] = mapped_column(String(40))
    ip: Mapped[str | None] = mapped_column(String(45), nullable=True)
    detail: Mapped[str | None] = mapped_column(Text, nullable=True)
