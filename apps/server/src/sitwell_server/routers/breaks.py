"""Mobile 'learning break' activities."""

from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Query
from sqlalchemy import select

from sitwell_protocol import BreakFeedback, BreakIn, BreakOut

from ..db import DbSession
from ..deps import Auth, Now
from ..errors import ApiError
from ..models import Break

router = APIRouter(prefix="/breaks", tags=["breaks"])


def _out(row: Break) -> BreakOut:
    return BreakOut(
        id=row.id,
        started_at=row.started_at,
        activity_id=row.activity_id,
        mood=row.mood,
        interests=list(row.interests),
        minutes=row.minutes,
        feedback=BreakFeedback(row.feedback) if row.feedback else None,
        feedback_at=row.feedback_at,
    )


@router.put("/{break_id}")
def put_break(break_id: uuid.UUID, body: BreakIn, auth: Auth, db: DbSession, now: Now) -> BreakOut:
    if body.id != break_id:
        raise ApiError(422, "id_mismatch", "path id and body id differ")
    row = db.get(Break, break_id)
    if row is not None and row.user_id != auth.user.id:
        raise ApiError(409, "id_conflict", "break id already used by another account")
    if row is None:
        row = Break(id=break_id, user_id=auth.user.id, device_id=auth.device.id)
        db.add(row)
    row.started_at = body.started_at
    row.activity_id = body.activity_id
    row.mood = body.mood
    row.interests = list(body.interests)
    row.minutes = body.minutes
    row.feedback = body.feedback.value if body.feedback else None
    row.feedback_at = body.feedback_at
    row.updated_at = now
    db.commit()
    return _out(row)


@router.get("")
def list_breaks(auth: Auth, db: DbSession, limit: Annotated[int, Query(ge=1, le=200)] = 50) -> list[BreakOut]:
    rows = db.scalars(select(Break).where(Break.user_id == auth.user.id).order_by(Break.started_at.desc()).limit(limit))
    return [_out(r) for r in rows]
