"""Idempotent posture batch upload (desktop outbox -> server)."""

from __future__ import annotations

import uuid
from collections.abc import Iterable
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from sitwell_protocol import (
    AlertVerdict,
    BatchOut,
    EventIn,
    EventOut,
    FeedbackIn,
    PostureBatchIn,
    SessionIn,
    SessionOut,
    SessionStatus,
)

from ..deps import AuthContext
from ..errors import ApiError
from ..models import PostureEvent, PostureSession

#: ``status`` may only move forward: active -> finished | interrupted.
_STATUS_RANK = {SessionStatus.active: 0, SessionStatus.finished: 1, SessionStatus.interrupted: 1}


def session_out(row: PostureSession) -> SessionOut:
    return SessionOut(
        id=row.id,
        started_at=row.started_at,
        ended_at=row.ended_at,
        status=SessionStatus(row.status),
        source=row.source,
        mode=row.mode,
        valid_seconds=row.valid_seconds,
        deviation_seconds=row.deviation_seconds,
        alerts=row.alerts,
        device_id=row.device_id,
        updated_at=row.updated_at,
    )


def event_out(row: PostureEvent) -> EventOut:
    return EventOut(
        id=row.id,
        session_id=row.session_id,
        created_at=row.created_at,
        kind=row.kind,
        detail=row.detail,
        elapsed_seconds=row.elapsed_seconds,
        verdict=AlertVerdict(row.verdict) if row.verdict else None,
    )


def _load_by_id[T: (PostureSession, PostureEvent)](
    db: Session, model: type[T], ids: Iterable[uuid.UUID], user_id: uuid.UUID
) -> dict[uuid.UUID, T]:
    """Rows with the given ids. Ids owned by another user raise 409 (UUIDs are global keys)."""
    wanted = set(ids)
    if not wanted:
        return {}
    rows = {row.id: row for row in db.scalars(select(model).where(model.id.in_(wanted)))}
    if any(row.user_id != user_id for row in rows.values()):
        raise ApiError(409, "id_conflict", f"{model.__tablename__} id already used by another account")
    return rows


def _upsert_session(
    db: Session, auth: AuthContext, existing: PostureSession | None, item: SessionIn, now: datetime
) -> PostureSession:
    if existing is None:
        row = PostureSession(
            id=item.id,
            user_id=auth.user.id,
            device_id=auth.device.id,
            started_at=item.started_at,
            ended_at=item.ended_at,
            status=item.status.value,
            source=item.source.value,
            mode=item.mode,
            valid_seconds=item.valid_seconds,
            deviation_seconds=item.deviation_seconds,
            alerts=item.alerts,
            updated_at=now,
        )
        db.add(row)
        return row
    existing.started_at = item.started_at
    existing.ended_at = item.ended_at or existing.ended_at
    if _STATUS_RANK[item.status] > _STATUS_RANK[SessionStatus(existing.status)]:
        existing.status = item.status.value
    existing.source = item.source.value
    existing.mode = item.mode
    existing.valid_seconds = max(existing.valid_seconds, item.valid_seconds)
    existing.deviation_seconds = max(existing.deviation_seconds, item.deviation_seconds)
    existing.alerts = max(existing.alerts, item.alerts)
    existing.updated_at = now
    return existing


def _upsert_event(db: Session, auth: AuthContext, existing: PostureEvent | None, item: EventIn) -> PostureEvent:
    row = existing or PostureEvent(id=item.id, user_id=auth.user.id, verdict=None, verdict_updated_at=None)
    row.session_id = item.session_id
    row.created_at = item.created_at
    row.kind = item.kind
    row.detail = item.detail
    row.elapsed_seconds = item.elapsed_seconds
    if existing is None:
        db.add(row)
    return row


def _apply_feedback(row: PostureEvent, item: FeedbackIn) -> None:
    if row.verdict_updated_at is None or item.updated_at >= row.verdict_updated_at:
        row.verdict = item.verdict.value
        row.verdict_updated_at = item.updated_at


def apply_batch(db: Session, auth: AuthContext, batch: PostureBatchIn, now: datetime) -> BatchOut:
    """Upsert sessions, then events, then feedback in one transaction (caller commits).

    Events must reference a session of this user (in this batch or uploaded earlier)
    and feedback an event of this user; otherwise the whole batch fails with 422.
    """
    uid = auth.user.id
    sessions = _load_by_id(db, PostureSession, (s.id for s in batch.sessions), uid)
    for item in batch.sessions:
        sessions[item.id] = _upsert_session(db, auth, sessions.get(item.id), item, now)
    db.flush()

    referenced = {e.session_id for e in batch.events} - sessions.keys()
    if referenced:
        known = set(
            db.scalars(
                select(PostureSession.id).where(PostureSession.id.in_(referenced), PostureSession.user_id == uid)
            )
        )
        missing = referenced - known
        if missing:
            raise ApiError(
                422, "unknown_session", f"events reference unknown session(s): {sorted(map(str, missing))[:5]}"
            )

    events = _load_by_id(db, PostureEvent, (e.id for e in batch.events), uid)
    for item in batch.events:
        events[item.id] = _upsert_event(db, auth, events.get(item.id), item)
    db.flush()

    targets = _load_by_id(db, PostureEvent, (f.event_id for f in batch.feedback), uid)
    missing_events = {f.event_id for f in batch.feedback} - targets.keys()
    if missing_events:
        raise ApiError(
            422, "unknown_event", f"feedback references unknown event(s): {sorted(map(str, missing_events))[:5]}"
        )
    for fb in batch.feedback:
        _apply_feedback(targets[fb.event_id], fb)
    db.flush()
    return BatchOut(sessions=len(batch.sessions), events=len(batch.events), feedback=len(batch.feedback))
