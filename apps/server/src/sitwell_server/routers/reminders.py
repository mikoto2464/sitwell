"""Water / move reminders and confirmations."""

from __future__ import annotations

from datetime import date

from fastapi import APIRouter
from sqlalchemy import select

from sitwell_protocol import (
    ConfirmationOut,
    ConfirmIn,
    ConfirmOut,
    ConfirmSource,
    ReminderKind,
    ReminderPatch,
    ReminderState,
    SnoozeIn,
)

from ..db import DbSession
from ..deps import Auth, Now
from ..models import Confirmation
from ..services import reminders as svc
from ..timeutil import day_bounds, local_day

router = APIRouter(tags=["reminders"])


@router.get("/reminders")
def list_reminders(auth: Auth, db: DbSession, now: Now) -> list[ReminderState]:
    states = svc.list_states(db, auth.user.id, now)
    db.commit()
    return states


@router.patch("/reminders/{kind}")
def patch_reminder(kind: ReminderKind, body: ReminderPatch, auth: Auth, db: DbSession, now: Now) -> ReminderState:
    reminder = svc.ensure_reminders(db, auth.user.id, now)[kind]
    svc.apply_patch(reminder, body, now)
    db.commit()
    return svc.to_state(reminder)


@router.post("/reminders/{kind}/confirm")
def confirm(kind: ReminderKind, body: ConfirmIn, auth: Auth, db: DbSession, now: Now) -> ConfirmOut:
    reminder = svc.ensure_reminders(db, auth.user.id, now)[kind]
    result = svc.confirm(db, auth.user, auth.device, reminder, body, now)
    db.commit()
    return svc.build_confirm_out(result, reminder)


@router.post("/reminders/{kind}/snooze")
def snooze(kind: ReminderKind, body: SnoozeIn, auth: Auth, db: DbSession, now: Now) -> ReminderState:
    reminder = svc.ensure_reminders(db, auth.user.id, now)[kind]
    svc.snooze(reminder, body.minutes, now)
    db.commit()
    return svc.to_state(reminder)


@router.get("/confirmations")
def list_confirmations(auth: Auth, db: DbSession, now: Now, day: date | None = None) -> list[ConfirmationOut]:
    """Confirmations of one calendar day (user timezone; default today) across all devices."""
    start, end = day_bounds(day or local_day(now, auth.user.timezone), auth.user.timezone)
    rows = db.scalars(
        select(Confirmation)
        .where(Confirmation.user_id == auth.user.id, Confirmation.occurred_at >= start, Confirmation.occurred_at < end)
        .order_by(Confirmation.occurred_at)
    )
    return [
        ConfirmationOut(
            id=r.id,
            kind=ReminderKind(r.kind),
            source=ConfirmSource(r.source),
            occurred_at=r.occurred_at,
            was_due=r.was_due,
            device_id=r.device_id,
        )
        for r in rows
    ]
