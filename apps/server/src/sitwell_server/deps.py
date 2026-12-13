"""Request dependencies: clock, settings, authenticated user/device."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Annotated

from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select

from sitwell_protocol import DeviceKind

from .config import Settings
from .db import DbSession
from .errors import ApiError
from .models import Device, User
from .security import decode_access_token

_bearer = HTTPBearer(auto_error=False, description="Access token from /auth/login, /auth/register or /auth/link.")
_LAST_SEEN_RESOLUTION = timedelta(seconds=60)


def get_settings_dep(request: Request) -> Settings:
    return request.app.state.settings


def get_now(request: Request) -> datetime:
    """Current UTC time from the app clock (overridable in tests)."""
    return request.app.state.clock()


SettingsDep = Annotated[Settings, Depends(get_settings_dep)]
Now = Annotated[datetime, Depends(get_now)]


@dataclass
class AuthContext:
    user: User
    device: Device

    @property
    def is_desktop(self) -> bool:
        return self.device.kind == DeviceKind.desktop


def get_auth(
    db: DbSession,
    settings: SettingsDep,
    now: Now,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)],
) -> AuthContext:
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise ApiError(401, "not_authenticated", "missing bearer token", {"WWW-Authenticate": "Bearer"})
    claims = decode_access_token(settings.jwt_secret, credentials.credentials)
    device = db.scalar(select(Device).where(Device.id == claims.device_id))
    if device is None or device.user_id != claims.user_id or device.revoked_at is not None:
        raise ApiError(401, "device_revoked", "this device has been signed out")
    if device.last_seen_at is None or now - device.last_seen_at > _LAST_SEEN_RESOLUTION:
        device.last_seen_at = now
        db.commit()
    return AuthContext(user=device.user, device=device)


Auth = Annotated[AuthContext, Depends(get_auth)]


def client_ip(request: Request) -> str:
    return request.client.host if request.client else "unknown"
