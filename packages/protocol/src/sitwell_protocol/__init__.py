"""SitWell cloud API v1 — shared request/response models.

Single source of truth for the wire format used by ``sitwell_server`` and the
desktop sync client.  The Flutter app mirrors these models by hand in
``apps/mobile/lib/api/models.dart``; keep both in sync and document changes in
``docs/api.md``.

Conventions
-----------
* All timestamps are timezone-aware and serialized as RFC 3339 UTC (``...Z``).
* Records created on a client (sessions, events, confirmations, breaks) carry a
  client-generated UUID so uploads are idempotent and can be retried freely.
* Calendar days (``date``) are interpreted in the user's ``timezone``.
"""
from __future__ import annotations

from datetime import date, datetime
from enum import StrEnum
from typing import Annotated, Any
from uuid import UUID

from pydantic import AfterValidator, BaseModel, ConfigDict, EmailStr, Field

API_PREFIX = "/api/v1"
PROTOCOL_VERSION = "1.0"

#: Seconds after an accepted confirmation during which further confirmations
#: of the same reminder kind are rejected with ``status=cooldown``.
CONFIRM_COOLDOWN_SECONDS = 300
#: A desktop counts as online when its last status heartbeat is newer than this.
DESKTOP_ONLINE_SECONDS = 30
LINK_CODE_TTL_SECONDS = 600


def _aware(value: datetime) -> datetime:
    if value.tzinfo is None:
        raise ValueError("timestamp must include a timezone")
    return value


AwareDatetime = Annotated[datetime, AfterValidator(_aware)]


class Model(BaseModel):
    model_config = ConfigDict(extra="ignore", populate_by_name=True)


# ----------------------------------------------------------------- enums


class DeviceKind(StrEnum):
    desktop = "desktop"
    mobile = "mobile"


class ReminderKind(StrEnum):
    water = "water"
    move = "move"


class ConfirmSource(StrEnum):
    desktop = "desktop"
    mobile = "mobile"
    #: Phone step/activity recognition silently reset the move timer.
    mobile_motion = "mobile_motion"


class ConfirmStatus(StrEnum):
    accepted = "accepted"
    #: Rejected: inside the 5-minute window after the previous accepted confirmation.
    cooldown = "cooldown"
    #: Same id already processed; the original outcome is returned.
    duplicate = "duplicate"


class SessionSource(StrEnum):
    camera = "camera"
    demo = "demo"


class SessionStatus(StrEnum):
    active = "active"
    finished = "finished"
    interrupted = "interrupted"


class AlertVerdict(StrEnum):
    useful = "useful"
    false_alarm = "false_alarm"


class BreakFeedback(StrEnum):
    easier = "easier"
    same = "same"
    tired = "tired"


# ----------------------------------------------------------------- errors


class ErrorOut(Model):
    detail: str
    code: str = Field(description="Stable machine-readable error code, e.g. 'invalid_credentials'.")


# ----------------------------------------------------------------- auth


class DeviceInfo(Model):
    name: str = Field(min_length=1, max_length=80, description="Human readable, e.g. 'Mikoto-PC'.")
    kind: DeviceKind
    platform: str = Field(default="", max_length=40, description="e.g. 'windows', 'linux', 'android'.")


class RegisterIn(Model):
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    display_name: str = Field(default="", max_length=40)
    timezone: str = Field(default="Asia/Shanghai", description="IANA timezone used for calendar days.")
    device: DeviceInfo


class LoginIn(Model):
    email: EmailStr
    password: str
    device: DeviceInfo


class RefreshIn(Model):
    refresh_token: str


class LinkIn(Model):
    """Phone side of QR login: exchanges a one-time code shown by a signed-in desktop."""

    code: str = Field(min_length=6, max_length=16)
    device: DeviceInfo


class UserOut(Model):
    id: UUID
    email: EmailStr
    display_name: str
    timezone: str
    created_at: AwareDatetime


class DeviceOut(Model):
    id: UUID
    name: str
    kind: DeviceKind
    platform: str
    created_at: AwareDatetime
    last_seen_at: AwareDatetime | None


class TokenPair(Model):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    expires_in: int = Field(description="Access token lifetime in seconds.")
    user: UserOut
    device_id: UUID


class MeOut(Model):
    user: UserOut
    devices: list[DeviceOut]


class LinkCodeOut(Model):
    code: str
    expires_at: AwareDatetime
    #: Content for the QR code: ``sitwell://link?server=<urlencoded base url>&code=<code>``.
    link_uri: str


# ----------------------------------------------------------------- reminders


class ReminderState(Model):
    kind: ReminderKind
    enabled: bool
    interval_minutes: int = Field(ge=5, le=180)
    #: Countdown origin: last accepted confirmation, or last time the schedule changed.
    anchor_at: AwareDatetime
    snoozed_until: AwareDatetime | None
    #: ``max(anchor_at + interval, snoozed_until)``; null when disabled.
    next_due_at: AwareDatetime | None
    #: Confirmations before this instant get ``status=cooldown``.
    cooldown_until: AwareDatetime | None
    last_confirmed_at: AwareDatetime | None
    updated_at: AwareDatetime


class ReminderPatch(Model):
    enabled: bool | None = None
    interval_minutes: int | None = Field(default=None, ge=5, le=180)


class ConfirmIn(Model):
    id: UUID = Field(description="Client-generated idempotency key.")
    occurred_at: AwareDatetime
    source: ConfirmSource
    #: Test confirmations (from test notifications) are acknowledged but never recorded.
    test: bool = False


class ConfirmOut(Model):
    status: ConfirmStatus
    reminder: ReminderState


class SnoozeIn(Model):
    minutes: int = Field(default=5, ge=1, le=60)


class ConfirmationOut(Model):
    id: UUID
    kind: ReminderKind
    source: ConfirmSource
    occurred_at: AwareDatetime
    was_due: bool
    device_id: UUID | None


# ----------------------------------------------------------------- notifications


class TestNotificationIn(Model):
    kind: ReminderKind


class NotificationOut(Model):
    """A one-off message for mobile devices (currently only desktop-triggered test notifications)."""

    id: UUID
    kind: ReminderKind
    test: bool
    created_at: AwareDatetime


# ----------------------------------------------------------------- desktop status


class DesktopStatusIn(Model):
    """Heartbeat sent by the desktop about every 10 s while signed in."""

    guarding: bool = Field(description="Posture guard (camera or demo) currently running.")
    calibrated: bool = False
    posture_state: str = Field(default="", max_length=32, description="Engine Decision.state, e.g. 'tracking'.")
    active_session_id: UUID | None = None
    quiet_until: AwareDatetime | None = Field(default=None, description="Desktop do-not-disturb end.")


class DesktopStatusOut(DesktopStatusIn):
    device_id: UUID
    device_name: str
    online: bool
    reported_at: AwareDatetime


# ----------------------------------------------------------------- posture sync


class SessionIn(Model):
    id: UUID
    started_at: AwareDatetime
    ended_at: AwareDatetime | None = None
    status: SessionStatus
    source: SessionSource
    mode: str = Field(max_length=32)
    valid_seconds: float = Field(ge=0)
    deviation_seconds: float = Field(ge=0)
    alerts: int = Field(ge=0)


class SessionOut(SessionIn):
    device_id: UUID
    updated_at: AwareDatetime


class EventIn(Model):
    id: UUID
    session_id: UUID
    created_at: AwareDatetime
    kind: str = Field(max_length=32, description="e.g. 'alert', 'calibration_done', 'start', 'stop'.")
    detail: str = Field(max_length=2000)
    elapsed_seconds: float = Field(ge=0)


class EventOut(EventIn):
    verdict: AlertVerdict | None = None


class FeedbackIn(Model):
    event_id: UUID
    verdict: AlertVerdict
    updated_at: AwareDatetime


class PostureBatchIn(Model):
    """Idempotent upload. Sessions are upserted (numeric totals never decrease); events
    and feedback are inserted-or-replaced by id. Events must reference a session that
    is in this batch or was uploaded earlier."""

    sessions: list[SessionIn] = Field(default_factory=list, max_length=500)
    events: list[EventIn] = Field(default_factory=list, max_length=2000)
    feedback: list[FeedbackIn] = Field(default_factory=list, max_length=2000)


class BatchOut(Model):
    sessions: int
    events: int
    feedback: int


# ----------------------------------------------------------------- summary / review / breaks


class TodaySummary(Model):
    day: date
    sessions: int
    valid_seconds: int
    deviation_seconds: int
    alerts: int
    water_confirmations: int
    move_confirmations: int


class DailyReviewIn(Model):
    encouragement: str = Field(max_length=500)
    suggestion: str = Field(max_length=500)
    generated_at: AwareDatetime
    #: Statistic summary the text was generated from (opaque to the server).
    facts: dict[str, Any] = Field(default_factory=dict)


class DailyReviewOut(DailyReviewIn):
    day: date


class BreakIn(Model):
    """One mobile 'learning break' activity."""

    id: UUID
    started_at: AwareDatetime
    activity_id: str = Field(max_length=64)
    mood: str = Field(default="", max_length=32)
    interests: list[str] = Field(default_factory=list, max_length=16)
    minutes: int = Field(ge=1, le=30)
    feedback: BreakFeedback | None = None
    feedback_at: AwareDatetime | None = None


class BreakOut(BreakIn):
    pass


class StateOut(Model):
    """Everything a client needs for its home screen in one poll (mobile polls ~5 s)."""

    server_time: AwareDatetime
    reminders: list[ReminderState]
    desktop: DesktopStatusOut | None
    today: TodaySummary
    latest_review: DailyReviewOut | None
    #: Unacknowledged notifications addressed to the calling (mobile) device.
    notifications: list[NotificationOut]
