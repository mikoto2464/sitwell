"""Single polling endpoint for client home screens."""

from __future__ import annotations

from fastapi import APIRouter

from sitwell_protocol import StateOut

from ..db import DbSession
from ..deps import Auth, Now, SettingsDep
from ..services.status import build_state

router = APIRouter(tags=["state"])


@router.get("/state")
def get_state(auth: Auth, db: DbSession, now: Now, settings: SettingsDep) -> StateOut:
    state = build_state(db, auth, now, settings.notification_ttl_seconds)
    db.commit()  # first poll may create default reminders
    return state
