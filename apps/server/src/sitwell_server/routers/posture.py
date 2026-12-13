"""Posture history: batch upload, browsing, daily summary and history wipe."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Query, Response, status
from sqlalchemy import delete, select

from sitwell_protocol import BatchOut, EventOut, PostureBatchIn, SessionOut, SessionSource, TodaySummary

from ..db import DbSession
from ..deps import Auth, Now
from ..errors import ApiError, not_found
from ..models import Break, Confirmation, DailyReview, PostureEvent, PostureSession
from ..services.posture import apply_batch, event_out, session_out
from ..services.summary import today_summary

router = APIRouter(tags=["posture"])


@router.post("/sync/posture")
def sync_posture(body: PostureBatchIn, auth: Auth, db: DbSession, now: Now) -> BatchOut:
    out = apply_batch(db, auth, body, now)
    db.commit()
    return out


@router.get("/sessions")
def list_sessions(
    auth: Auth,
    db: DbSession,
    source: SessionSource | None = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    before: datetime | None = None,
) -> list[SessionOut]:
    """Newest first by ``started_at``; page with ``before=<started_at of last item>``."""
    query = select(PostureSession).where(PostureSession.user_id == auth.user.id)
    if source is not None:
        query = query.where(PostureSession.source == source.value)
    if before is not None:
        if before.tzinfo is None:
            raise ApiError(422, "validation_error", "before: timestamp must include a timezone")
        query = query.where(PostureSession.started_at < before)
    rows = db.scalars(query.order_by(PostureSession.started_at.desc(), PostureSession.id).limit(limit))
    return [session_out(r) for r in rows]


@router.get("/sessions/{session_id}/events")
def list_events(session_id: uuid.UUID, auth: Auth, db: DbSession) -> list[EventOut]:
    session = db.get(PostureSession, session_id)
    if session is None or session.user_id != auth.user.id:
        raise not_found("session")
    rows = db.scalars(
        select(PostureEvent).where(PostureEvent.session_id == session_id).order_by(PostureEvent.created_at)
    )
    return [event_out(r) for r in rows]


@router.get("/summary/today")
def summary_today(auth: Auth, db: DbSession, now: Now) -> TodaySummary:
    return today_summary(db, auth.user, now)


@router.delete("/history", status_code=status.HTTP_204_NO_CONTENT)
def delete_history(auth: Auth, db: DbSession) -> Response:
    """Wipe sessions, events (incl. feedback), confirmations, reviews and breaks. Reminder settings stay."""
    uid = auth.user.id
    for model in (PostureEvent, PostureSession, Confirmation, DailyReview, Break):
        db.execute(delete(model).where(model.user_id == uid))
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
