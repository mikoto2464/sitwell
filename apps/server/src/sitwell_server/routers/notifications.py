"""Desktop-triggered test notifications delivered to the user's phones."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Response, status

from sitwell_protocol import NotificationOut, TestNotificationIn

from ..db import DbSession
from ..deps import Auth, Now
from ..errors import not_found
from ..models import NotificationDelivery
from ..services.status import create_test_notification, notification_out

router = APIRouter(prefix="/notifications", tags=["notifications"])


@router.post("/test", status_code=status.HTTP_201_CREATED)
def send_test(body: TestNotificationIn, auth: Auth, db: DbSession, now: Now) -> NotificationOut:
    note = create_test_notification(db, auth, body.kind, now)
    out = notification_out(note)
    db.commit()
    return out


@router.post("/{notification_id}/ack", status_code=status.HTTP_204_NO_CONTENT)
def ack(notification_id: uuid.UUID, auth: Auth, db: DbSession, now: Now) -> Response:
    delivery = db.get(NotificationDelivery, (notification_id, auth.device.id))
    if delivery is None:
        raise not_found("notification")
    if delivery.acked_at is None:
        delivery.acked_at = now
        db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
