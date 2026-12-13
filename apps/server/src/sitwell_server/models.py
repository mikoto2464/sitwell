"""SQLAlchemy 2.0 ORM models.

All timestamps go through :class:`UTCDateTime`: stored as UTC (``timestamptz`` on
PostgreSQL, naive UTC text on SQLite) and always returned timezone-aware.
Enum-like columns are plain strings validated by the protocol models.
"""

from __future__ import annotations

import uuid
from datetime import UTC, date, datetime
from typing import Any

from sqlalchemy import (
    JSON,
    Boolean,
    Date,
    DateTime,
    Dialect,
    Float,
    ForeignKey,
    Index,
    Integer,
    MetaData,
    String,
    Text,
    TypeDecorator,
    Uuid,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


class UTCDateTime(TypeDecorator[datetime]):
    impl = DateTime(timezone=True)
    cache_ok = True

    def process_bind_param(self, value: datetime | None, dialect: Dialect) -> datetime | None:
        if value is None:
            return None
        if value.tzinfo is None:
            raise ValueError("naive datetime cannot be stored")
        value = value.astimezone(UTC)
        return value.replace(tzinfo=None) if dialect.name == "sqlite" else value

    def process_result_value(self, value: datetime | None, dialect: Dialect) -> datetime | None:
        if value is None:
            return None
        return value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)


JsonType = JSON().with_variant(JSONB(), "postgresql")

NAMING_CONVENTION = {
    "ix": "ix_%(column_0_label)s",
    "uq": "uq_%(table_name)s_%(column_0_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}


class Base(DeclarativeBase):
    metadata = MetaData(naming_convention=NAMING_CONVENTION)
    type_annotation_map = {datetime: UTCDateTime, uuid.UUID: Uuid, dict[str, Any]: JsonType, list[str]: JSON}


def _uuid() -> uuid.UUID:
    return uuid.uuid4()


def _user_fk() -> Any:
    return ForeignKey("users.id", ondelete="CASCADE")


# ----------------------------------------------------------------- accounts


class User(Base):
    __tablename__ = "users"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=_uuid)
    email: Mapped[str] = mapped_column(String(254), unique=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    display_name: Mapped[str] = mapped_column(String(40), default="")
    timezone: Mapped[str] = mapped_column(String(64), default="Asia/Shanghai")
    created_at: Mapped[datetime]


class Device(Base):
    __tablename__ = "devices"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=_uuid)
    user_id: Mapped[uuid.UUID] = mapped_column(_user_fk(), index=True)
    name: Mapped[str] = mapped_column(String(80))
    kind: Mapped[str] = mapped_column(String(16))
    platform: Mapped[str] = mapped_column(String(40), default="")
    created_at: Mapped[datetime]
    last_seen_at: Mapped[datetime | None]
    #: Revoked devices keep their row (sessions reference them) but cannot authenticate.
    revoked_at: Mapped[datetime | None]

    user: Mapped[User] = relationship(lazy="joined")


class RefreshToken(Base):
    """Opaque refresh token (only its SHA-256 is stored). ``used_at`` marks rotation."""

    __tablename__ = "refresh_tokens"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=_uuid)
    device_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("devices.id", ondelete="CASCADE"), index=True)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    created_at: Mapped[datetime]
    expires_at: Mapped[datetime]
    used_at: Mapped[datetime | None]

    device: Mapped[Device] = relationship(lazy="joined")


class LinkCode(Base):
    __tablename__ = "link_codes"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=_uuid)
    user_id: Mapped[uuid.UUID] = mapped_column(_user_fk(), index=True)
    created_by_device_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("devices.id", ondelete="SET NULL"))
    code_hash: Mapped[str] = mapped_column(String(64), unique=True)
    created_at: Mapped[datetime]
    expires_at: Mapped[datetime]
    used_at: Mapped[datetime | None]


# ----------------------------------------------------------------- reminders


class Reminder(Base):
    __tablename__ = "reminders"

    user_id: Mapped[uuid.UUID] = mapped_column(_user_fk(), primary_key=True)
    kind: Mapped[str] = mapped_column(String(16), primary_key=True)
    enabled: Mapped[bool] = mapped_column(Boolean)
    interval_minutes: Mapped[int] = mapped_column(Integer)
    anchor_at: Mapped[datetime]
    snoozed_until: Mapped[datetime | None]
    cooldown_until: Mapped[datetime | None]
    last_confirmed_at: Mapped[datetime | None]
    updated_at: Mapped[datetime]


class Confirmation(Base):
    __tablename__ = "confirmations"
    __table_args__ = (Index("ix_confirmations_user_occurred", "user_id", "occurred_at"),)

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    user_id: Mapped[uuid.UUID] = mapped_column(_user_fk())
    device_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("devices.id", ondelete="SET NULL"))
    kind: Mapped[str] = mapped_column(String(16))
    source: Mapped[str] = mapped_column(String(16))
    occurred_at: Mapped[datetime]
    was_due: Mapped[bool] = mapped_column(Boolean)
    created_at: Mapped[datetime]


# ----------------------------------------------------------------- notifications / status


class Notification(Base):
    __tablename__ = "notifications"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=_uuid)
    user_id: Mapped[uuid.UUID] = mapped_column(_user_fk(), index=True)
    created_by_device_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("devices.id", ondelete="SET NULL"))
    kind: Mapped[str] = mapped_column(String(16))
    test: Mapped[bool] = mapped_column(Boolean)
    created_at: Mapped[datetime]


class NotificationDelivery(Base):
    """One row per (notification, target mobile device); ``acked_at`` set when the phone showed it."""

    __tablename__ = "notification_deliveries"

    notification_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("notifications.id", ondelete="CASCADE"), primary_key=True
    )
    device_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("devices.id", ondelete="CASCADE"), primary_key=True, index=True
    )
    acked_at: Mapped[datetime | None]

    notification: Mapped[Notification] = relationship(lazy="joined")


class DesktopStatus(Base):
    """Latest heartbeat per desktop device."""

    __tablename__ = "desktop_status"

    device_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("devices.id", ondelete="CASCADE"), primary_key=True)
    user_id: Mapped[uuid.UUID] = mapped_column(_user_fk(), index=True)
    guarding: Mapped[bool] = mapped_column(Boolean)
    calibrated: Mapped[bool] = mapped_column(Boolean)
    posture_state: Mapped[str] = mapped_column(String(32))
    active_session_id: Mapped[uuid.UUID | None]
    quiet_until: Mapped[datetime | None]
    reported_at: Mapped[datetime]

    device: Mapped[Device] = relationship(lazy="joined")


# ----------------------------------------------------------------- posture history


class PostureSession(Base):
    __tablename__ = "posture_sessions"
    __table_args__ = (Index("ix_posture_sessions_user_started", "user_id", "started_at"),)

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    user_id: Mapped[uuid.UUID] = mapped_column(_user_fk())
    device_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("devices.id", ondelete="CASCADE"))
    started_at: Mapped[datetime]
    ended_at: Mapped[datetime | None]
    status: Mapped[str] = mapped_column(String(16))
    source: Mapped[str] = mapped_column(String(16))
    mode: Mapped[str] = mapped_column(String(32))
    valid_seconds: Mapped[float] = mapped_column(Float)
    deviation_seconds: Mapped[float] = mapped_column(Float)
    alerts: Mapped[int] = mapped_column(Integer)
    updated_at: Mapped[datetime]


class PostureEvent(Base):
    __tablename__ = "posture_events"
    __table_args__ = (Index("ix_posture_events_session_created", "session_id", "created_at"),)

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    user_id: Mapped[uuid.UUID] = mapped_column(_user_fk(), index=True)
    session_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("posture_sessions.id", ondelete="CASCADE"))
    created_at: Mapped[datetime]
    kind: Mapped[str] = mapped_column(String(32))
    detail: Mapped[str] = mapped_column(Text)
    elapsed_seconds: Mapped[float] = mapped_column(Float)
    #: Alert feedback (``FeedbackIn``), last writer by ``verdict_updated_at`` wins.
    verdict: Mapped[str | None] = mapped_column(String(16))
    verdict_updated_at: Mapped[datetime | None]


# ----------------------------------------------------------------- reviews / breaks


class DailyReview(Base):
    __tablename__ = "daily_reviews"

    user_id: Mapped[uuid.UUID] = mapped_column(_user_fk(), primary_key=True)
    day: Mapped[date] = mapped_column(Date, primary_key=True)
    encouragement: Mapped[str] = mapped_column(String(500))
    suggestion: Mapped[str] = mapped_column(String(500))
    generated_at: Mapped[datetime]
    facts: Mapped[dict[str, Any]]
    updated_at: Mapped[datetime]


class Break(Base):
    __tablename__ = "breaks"
    __table_args__ = (Index("ix_breaks_user_started", "user_id", "started_at"),)

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    user_id: Mapped[uuid.UUID] = mapped_column(_user_fk())
    device_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("devices.id", ondelete="SET NULL"))
    started_at: Mapped[datetime]
    activity_id: Mapped[str] = mapped_column(String(64))
    mood: Mapped[str] = mapped_column(String(32))
    interests: Mapped[list[str]]
    minutes: Mapped[int] = mapped_column(Integer)
    feedback: Mapped[str | None] = mapped_column(String(16))
    feedback_at: Mapped[datetime | None]
    updated_at: Mapped[datetime]
