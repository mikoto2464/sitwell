"""Current user, device management and desktop heartbeat."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Response, status
from sqlalchemy import select

from sitwell_protocol import DesktopStatusIn, MeOut

from ..db import DbSession
from ..deps import Auth, Now
from ..errors import ApiError, not_found
from ..models import Device
from ..services.accounts import device_out, revoke_device, user_out
from ..services.status import save_heartbeat

router = APIRouter(tags=["account"])


@router.get("/me")
def me(auth: Auth, db: DbSession) -> MeOut:
    devices = db.scalars(
        select(Device).where(Device.user_id == auth.user.id, Device.revoked_at.is_(None)).order_by(Device.created_at)
    )
    return MeOut(user=user_out(auth.user), devices=[device_out(d) for d in devices])


@router.put("/devices/me/status", status_code=status.HTTP_204_NO_CONTENT)
def put_status(body: DesktopStatusIn, auth: Auth, db: DbSession, now: Now) -> Response:
    if not auth.is_desktop:
        raise ApiError(403, "desktop_only", "only desktop devices report status")
    save_heartbeat(db, auth, body, now)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.delete("/devices/{device_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_device(device_id: uuid.UUID, auth: Auth, db: DbSession, now: Now) -> Response:
    device = db.get(Device, device_id)
    if device is None or device.user_id != auth.user.id or device.revoked_at is not None:
        raise not_found("device")
    revoke_device(db, device, now)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
