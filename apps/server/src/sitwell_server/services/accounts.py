"""Devices, token issuing/rotation and link codes."""

from __future__ import annotations

from datetime import datetime, timedelta

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from sitwell_protocol import DeviceInfo, DeviceOut, TokenPair, UserOut

from ..config import Settings
from ..errors import ApiError
from ..models import DesktopStatus, Device, NotificationDelivery, RefreshToken, User
from ..security import create_access_token, new_refresh_token, sha256_hex


def user_out(user: User) -> UserOut:
    return UserOut(
        id=user.id,
        email=user.email,
        display_name=user.display_name,
        timezone=user.timezone,
        created_at=user.created_at,
    )


def device_out(device: Device) -> DeviceOut:
    return DeviceOut(
        id=device.id,
        name=device.name,
        kind=device.kind,
        platform=device.platform,
        created_at=device.created_at,
        last_seen_at=device.last_seen_at,
    )


def create_device(db: Session, user: User, info: DeviceInfo, now: datetime) -> Device:
    device = Device(
        user_id=user.id, name=info.name, kind=info.kind.value, platform=info.platform, created_at=now, last_seen_at=now
    )
    db.add(device)
    db.flush()
    return device


def issue_tokens(db: Session, settings: Settings, device: Device, now: datetime) -> TokenPair:
    """Create a new refresh token for ``device`` plus an access token. Caller commits."""
    raw = new_refresh_token()
    db.add(
        RefreshToken(
            device_id=device.id,
            token_hash=sha256_hex(raw),
            created_at=now,
            expires_at=now + timedelta(days=settings.refresh_token_days),
        )
    )
    lifetime = settings.access_token_minutes * 60
    access = create_access_token(settings.jwt_secret, device.user_id, device.id, lifetime)
    db.flush()
    return TokenPair(
        access_token=access,
        refresh_token=raw,
        expires_in=lifetime,
        user=user_out(device.user),
        device_id=device.id,
    )


def revoke_device(db: Session, device: Device, now: datetime) -> None:
    """Sign a device out everywhere: refresh tokens, heartbeat and pending deliveries go away."""
    if device.revoked_at is None:
        device.revoked_at = now
    db.execute(delete(RefreshToken).where(RefreshToken.device_id == device.id))
    db.execute(delete(DesktopStatus).where(DesktopStatus.device_id == device.id))
    db.execute(delete(NotificationDelivery).where(NotificationDelivery.device_id == device.id))


def rotate_refresh_token(db: Session, settings: Settings, raw: str, now: datetime) -> TokenPair:
    """Exchange a refresh token for a new pair.

    A token that was already rotated (``used_at`` set) indicates theft or a client
    bug: the whole device is revoked and the caller gets 401 ``token_reused``.
    The revocation is committed here because the request then fails.
    """
    token = db.scalar(select(RefreshToken).where(RefreshToken.token_hash == sha256_hex(raw)))
    if token is None or token.device.revoked_at is not None:
        raise ApiError(401, "invalid_token", "invalid refresh token")
    if token.used_at is not None:
        revoke_device(db, token.device, now)
        db.commit()
        raise ApiError(401, "token_reused", "refresh token reuse detected; device signed out")
    if token.expires_at <= now:
        raise ApiError(401, "token_expired", "refresh token expired")
    token.used_at = now
    device = token.device
    db.execute(delete(RefreshToken).where(RefreshToken.device_id == device.id, RefreshToken.expires_at < now))
    device.last_seen_at = now
    return issue_tokens(db, settings, device, now)


def find_device_by_refresh(db: Session, raw: str) -> Device | None:
    token = db.scalar(select(RefreshToken).where(RefreshToken.token_hash == sha256_hex(raw)))
    return token.device if token else None
