"""Water/move reminder state machine (server is authoritative).

Rules (docs/api.md):

* ``next_due_at = max(anchor_at + interval, snoozed_until)``; ``None`` when disabled.
* confirm: duplicate id -> ``duplicate``; ``test`` -> ``accepted`` without side
  effects; within 300 s of ANY accepted confirmation of the same kind (before or
  after, so late offline uploads are judged against their own neighbours) ->
  ``cooldown``; otherwise record it,
  ``anchor_at = max(anchor_at, occurred_at)``, ``cooldown_until = occurred_at + 300 s``
  and clear the snooze.
"""

from __future__ import annotations

from datetime import datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from sitwell_protocol import (
    CONFIRM_COOLDOWN_SECONDS,
    ConfirmIn,
    ConfirmOut,
    ConfirmStatus,
    ReminderKind,
    ReminderPatch,
    ReminderState,
)

from ..errors import ApiError
from ..models import Confirmation, Device, Reminder, User

DEFAULT_INTERVALS: dict[ReminderKind, int] = {ReminderKind.water: 30, ReminderKind.move: 45}


def next_due_at(reminder: Reminder) -> datetime | None:
    if not reminder.enabled:
        return None
    due = reminder.anchor_at + timedelta(minutes=reminder.interval_minutes)
    if reminder.snoozed_until is not None and reminder.snoozed_until > due:
        return reminder.snoozed_until
    return due


def to_state(reminder: Reminder) -> ReminderState:
    return ReminderState(
        kind=ReminderKind(reminder.kind),
        enabled=reminder.enabled,
        interval_minutes=reminder.interval_minutes,
        anchor_at=reminder.anchor_at,
        snoozed_until=reminder.snoozed_until,
        next_due_at=next_due_at(reminder),
        cooldown_until=reminder.cooldown_until,
        last_confirmed_at=reminder.last_confirmed_at,
        updated_at=reminder.updated_at,
    )


def ensure_reminders(db: Session, user_id: object, now: datetime) -> dict[ReminderKind, Reminder]:
    """Load the user's reminders, creating defaults on first access (caller commits)."""
    rows = {ReminderKind(r.kind): r for r in db.scalars(select(Reminder).where(Reminder.user_id == user_id))}
    for kind in ReminderKind:
        if kind not in rows:
            row = Reminder(
                user_id=user_id,
                kind=kind.value,
                enabled=True,
                interval_minutes=DEFAULT_INTERVALS[kind],
                anchor_at=now,
                snoozed_until=None,
                cooldown_until=None,
                last_confirmed_at=None,
                updated_at=now,
            )
            db.add(row)
            rows[kind] = row
    db.flush()
    return rows


def list_states(db: Session, user_id: object, now: datetime) -> list[ReminderState]:
    rows = ensure_reminders(db, user_id, now)
    return [to_state(rows[kind]) for kind in ReminderKind]


def apply_patch(reminder: Reminder, patch: ReminderPatch, now: datetime) -> None:
    restart = False
    if patch.interval_minutes is not None and patch.interval_minutes != reminder.interval_minutes:
        reminder.interval_minutes = patch.interval_minutes
        restart = True
    if patch.enabled is not None and patch.enabled != reminder.enabled:
        reminder.enabled = patch.enabled
        restart = restart or patch.enabled
    if restart:
        reminder.anchor_at = now
        reminder.snoozed_until = None
    reminder.updated_at = now


def snooze(reminder: Reminder, minutes: int, now: datetime) -> None:
    reminder.snoozed_until = now + timedelta(minutes=minutes)
    reminder.updated_at = now


def confirm(
    db: Session, user: User, device: Device, reminder: Reminder, body: ConfirmIn, now: datetime
) -> ConfirmStatus:
    """Apply a confirmation; returns its status. Caller commits and renders the reminder."""
    existing = db.get(Confirmation, body.id)
    if existing is not None:
        if existing.user_id != user.id:
            raise ApiError(409, "id_conflict", "confirmation id already used")
        return ConfirmStatus.duplicate
    if body.test:
        return ConfirmStatus.accepted
    # Clamp client clock skew: a confirmation cannot happen in the future.
    occurred = min(body.occurred_at, now)
    window = timedelta(seconds=CONFIRM_COOLDOWN_SECONDS)
    neighbour = db.scalar(
        select(Confirmation.id)
        .where(
            Confirmation.user_id == user.id,
            Confirmation.kind == reminder.kind,
            Confirmation.occurred_at > occurred - window,
            Confirmation.occurred_at < occurred + window,
        )
        .limit(1)
    )
    if neighbour is not None:
        return ConfirmStatus.cooldown
    due = next_due_at(reminder)
    db.add(
        Confirmation(
            id=body.id,
            user_id=user.id,
            device_id=device.id,
            kind=reminder.kind,
            source=body.source.value,
            occurred_at=occurred,
            was_due=due is not None and occurred >= due,
            created_at=now,
        )
    )
    reminder.anchor_at = max(reminder.anchor_at, occurred)
    # Late (offline) uploads must not move the cooldown window or last confirmation backwards.
    cooldown = occurred + timedelta(seconds=CONFIRM_COOLDOWN_SECONDS)
    reminder.cooldown_until = max(reminder.cooldown_until, cooldown) if reminder.cooldown_until else cooldown
    reminder.last_confirmed_at = max(reminder.last_confirmed_at, occurred) if reminder.last_confirmed_at else occurred
    reminder.snoozed_until = None
    reminder.updated_at = now
    return ConfirmStatus.accepted


def build_confirm_out(status: ConfirmStatus, reminder: Reminder) -> ConfirmOut:
    return ConfirmOut(status=status, reminder=to_state(reminder))
