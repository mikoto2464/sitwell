"""Per-day aggregates in the user's timezone."""

from __future__ import annotations

from datetime import date, datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from sitwell_protocol import ReminderKind, TodaySummary

from ..models import Confirmation, PostureSession, User
from ..timeutil import day_bounds, local_day


def day_summary(db: Session, user: User, day: date) -> TodaySummary:
    start, end = day_bounds(day, user.timezone)
    sessions, valid, deviation, alerts = db.execute(
        select(
            func.count(PostureSession.id),
            func.coalesce(func.sum(PostureSession.valid_seconds), 0.0),
            func.coalesce(func.sum(PostureSession.deviation_seconds), 0.0),
            func.coalesce(func.sum(PostureSession.alerts), 0),
        ).where(PostureSession.user_id == user.id, PostureSession.started_at >= start, PostureSession.started_at < end)
    ).one()
    confirmations = dict(
        db.execute(
            select(Confirmation.kind, func.count(Confirmation.id))
            .where(Confirmation.user_id == user.id, Confirmation.occurred_at >= start, Confirmation.occurred_at < end)
            .group_by(Confirmation.kind)
        ).all()
    )
    return TodaySummary(
        day=day,
        sessions=sessions,
        valid_seconds=round(valid),
        deviation_seconds=round(deviation),
        alerts=int(alerts),
        water_confirmations=confirmations.get(ReminderKind.water.value, 0),
        move_confirmations=confirmations.get(ReminderKind.move.value, 0),
    )


def today_summary(db: Session, user: User, now: datetime) -> TodaySummary:
    return day_summary(db, user, local_day(now, user.timezone))
