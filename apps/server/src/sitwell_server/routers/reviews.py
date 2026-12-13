"""AI daily reviews (generated on the desktop, read by phones)."""

from __future__ import annotations

from datetime import date

from fastapi import APIRouter

from sitwell_protocol import DailyReviewIn, DailyReviewOut

from ..db import DbSession
from ..deps import Auth, Now
from ..errors import not_found
from ..models import DailyReview
from ..services.status import latest_review, review_out

router = APIRouter(prefix="/reviews", tags=["reviews"])


@router.put("/{day}")
def put_review(day: date, body: DailyReviewIn, auth: Auth, db: DbSession, now: Now) -> DailyReviewOut:
    row = db.get(DailyReview, (auth.user.id, day))
    if row is None:
        row = DailyReview(user_id=auth.user.id, day=day)
        db.add(row)
    row.encouragement = body.encouragement
    row.suggestion = body.suggestion
    row.generated_at = body.generated_at
    row.facts = body.facts
    row.updated_at = now
    db.commit()
    return review_out(row)


# Declared before ``/{day}`` so "latest" is not parsed as a date.
@router.get("/latest")
def get_latest(auth: Auth, db: DbSession) -> DailyReviewOut:
    row = latest_review(db, auth.user.id)
    if row is None:
        raise not_found("review")
    return review_out(row)


@router.get("/{day}")
def get_review(day: date, auth: Auth, db: DbSession) -> DailyReviewOut:
    row = db.get(DailyReview, (auth.user.id, day))
    if row is None:
        raise not_found("review")
    return review_out(row)
