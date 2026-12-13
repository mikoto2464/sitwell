"""Desktop heartbeat, test notifications and the ``/state`` aggregate."""

from __future__ import annotations

from datetime import datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from sitwell_protocol import (
    DESKTOP_ONLINE_SECONDS,
    DailyReviewOut,
    DesktopStatusIn,
    DesktopStatusOut,
    DeviceKind,
    NotificationOut,
    ReminderKind,
    StateOut,
)

from ..deps import AuthContext
from ..models import DailyReview, DesktopStatus, Device, Notification, NotificationDelivery
from .reminders import list_states
from .summary import today_summary


def save_heartbeat(db: Session, auth: AuthContext, body: DesktopStatusIn, now: datetime) -> None:
    row = db.get(DesktopStatus, auth.device.id)
    if row is None:
        row = DesktopStatus(device_id=auth.device.id, user_id=auth.user.id)
        db.add(row)
    row.guarding = body.guarding
    row.calibrated = body.calibrated
    row.posture_state = body.posture_state
    row.active_session_id = body.active_session_id
    row.quiet_until = body.quiet_until
    row.reported_at = now
    auth.device.last_seen_at = now


def latest_desktop(db: Session, user_id: object, now: datetime) -> DesktopStatusOut | None:
    row = db.scalar(
        select(DesktopStatus)
        .join(Device, Device.id == DesktopStatus.device_id)
        .where(DesktopStatus.user_id == user_id, Device.revoked_at.is_(None))
        .order_by(DesktopStatus.reported_at.desc())
        .limit(1)
    )
    if row is None:
        return None
    return DesktopStatusOut(
        guarding=row.guarding,
        calibrated=row.calibrated,
        posture_state=row.posture_state,
        active_session_id=row.active_session_id,
        quiet_until=row.quiet_until,
        device_id=row.device_id,
        device_name=row.device.name,
        online=now - row.reported_at <= timedelta(seconds=DESKTOP_ONLINE_SECONDS),
        reported_at=row.reported_at,
    )


def notification_out(row: Notification) -> NotificationOut:
    return NotificationOut(id=row.id, kind=ReminderKind(row.kind), test=row.test, created_at=row.created_at)


def create_test_notification(db: Session, auth: AuthContext, kind: ReminderKind, now: datetime) -> Notification:
    """Fan a test notification out to every active mobile device of the user (caller commits)."""
    note = Notification(
        user_id=auth.user.id, created_by_device_id=auth.device.id, kind=kind.value, test=True, created_at=now
    )
    db.add(note)
    db.flush()
    phones = db.scalars(
        select(Device.id).where(
            Device.user_id == auth.user.id,
            Device.kind == DeviceKind.mobile.value,
            Device.revoked_at.is_(None),
            Device.id != auth.device.id,
        )
    )
    for device_id in phones:
        db.add(NotificationDelivery(notification_id=note.id, device_id=device_id, acked_at=None))
    db.flush()
    return note


def pending_notifications(db: Session, device_id: object, now: datetime, ttl_seconds: int) -> list[NotificationOut]:
    rows = db.scalars(
        select(Notification)
        .join(NotificationDelivery, NotificationDelivery.notification_id == Notification.id)
        .where(
            NotificationDelivery.device_id == device_id,
            NotificationDelivery.acked_at.is_(None),
            Notification.created_at >= now - timedelta(seconds=ttl_seconds),
        )
        .order_by(Notification.created_at)
    )
    return [notification_out(r) for r in rows]


def review_out(row: DailyReview) -> DailyReviewOut:
    return DailyReviewOut(
        day=row.day,
        encouragement=row.encouragement,
        suggestion=row.suggestion,
        generated_at=row.generated_at,
        facts=row.facts,
    )


def latest_review(db: Session, user_id: object) -> DailyReview | None:
    return db.scalar(
        select(DailyReview).where(DailyReview.user_id == user_id).order_by(DailyReview.day.desc()).limit(1)
    )


def build_state(db: Session, auth: AuthContext, now: datetime, notification_ttl: int) -> StateOut:
    reminders = list_states(db, auth.user.id, now)
    review = latest_review(db, auth.user.id)
    return StateOut(
        server_time=now,
        reminders=reminders,
        desktop=latest_desktop(db, auth.user.id, now),
        today=today_summary(db, auth.user, now),
        latest_review=review_out(review) if review else None,
        notifications=pending_notifications(db, auth.device.id, now, notification_ttl),
    )
