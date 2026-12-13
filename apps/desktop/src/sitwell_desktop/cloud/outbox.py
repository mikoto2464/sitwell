"""Map local SQLite rows / review results to protocol models (pure functions).

Privacy: only the protocol fields leave the machine — session totals, event
kind/detail text and feedback verdicts. No images, landmarks or features.
Video-file sessions are excluded by ``Store.outbox`` (``CLOUD_SOURCES``).
"""
from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

from sitwell_protocol import (
    AlertVerdict,
    ConfirmIn,
    ConfirmSource,
    DailyReviewIn,
    EventIn,
    FeedbackIn,
    PostureBatchIn,
    SessionIn,
    SessionSource,
    SessionStatus,
)

log = logging.getLogger(__name__)


def parse_utc(text: str) -> datetime:
    value = datetime.fromisoformat(text)
    return value.replace(tzinfo=UTC) if value.tzinfo is None else value


def session_in(row: Any, active_id: int | None) -> SessionIn:
    ended_raw = row["ended_at"]
    if ended_raw is None:
        # NULL is only left on the running session; anything else was cut off.
        status, ended = (SessionStatus.active if row["id"] == active_id else SessionStatus.interrupted), None
    elif ended_raw == "interrupted":
        status, ended = SessionStatus.interrupted, None
    else:
        try:
            status, ended = SessionStatus.finished, parse_utc(ended_raw)
        except ValueError:
            status, ended = SessionStatus.interrupted, None
    return SessionIn(
        id=row["uuid"], started_at=parse_utc(row["started_at"]), ended_at=ended, status=status,
        source=SessionSource(row["source"]), mode=str(row["mode"])[:32],
        valid_seconds=max(0., float(row["valid_seconds"] or 0)),
        deviation_seconds=max(0., float(row["deviation_seconds"] or 0)),
        alerts=max(0, int(row["alerts"] or 0)))


def event_in(row: Any) -> EventIn:
    return EventIn(id=row["uuid"], session_id=row["session_uuid"], created_at=parse_utc(row["created_at"]),
                   kind=str(row["kind"])[:32], detail=str(row["detail"])[:2000],
                   elapsed_seconds=max(0., float(row["elapsed_seconds"] or 0)))


def feedback_in(row: Any) -> FeedbackIn:
    return FeedbackIn(event_id=row["event_uuid"], verdict=AlertVerdict(row["verdict"]),
                      updated_at=parse_utc(row["updated_at"]))


@dataclass
class OutboxBatch:
    batch: PostureBatchIn
    sessions: list[tuple[int, int]] = field(default_factory=list)   # (row id, rev)
    events: list[int] = field(default_factory=list)                 # row ids
    feedback: list[tuple[int, int]] = field(default_factory=list)   # (alert_event_id, rev)

    @property
    def empty(self) -> bool:
        return not (self.sessions or self.events or self.feedback)

    @property
    def size(self) -> int:
        return len(self.sessions) + len(self.events) + len(self.feedback)


def build_batch(store, active_id: int | None) -> OutboxBatch:
    """Collect the next upload batch from the store (GUI thread)."""
    sessions, events, feedback = store.outbox()
    out = OutboxBatch(PostureBatchIn())
    for row in sessions:
        try:
            out.batch.sessions.append(session_in(row, active_id))
        except ValueError:
            log.warning("Skipping malformed local session %s", row["id"])
            store.mark_synced(sessions=[(row["id"], row["rev"])])
            continue
        out.sessions.append((row["id"], row["rev"]))
    uploaded = {row_id for row_id, _ in out.sessions}
    for row in events:
        if row["session_synced"] <= 0 and row["session_id"] not in uploaded:
            continue
        try:
            out.batch.events.append(event_in(row))
        except ValueError:
            log.warning("Skipping malformed local event %s", row["id"])
            store.mark_synced(events=[row["id"]])
            continue
        out.events.append(row["id"])
    sent_events = set(out.events)
    for row in feedback:
        if not row["event_synced"] and row["alert_event_id"] not in sent_events:
            continue
        try:
            out.batch.feedback.append(feedback_in(row))
        except ValueError:
            store.mark_synced(feedback=[(row["alert_event_id"], row["rev"])])
            continue
        out.feedback.append((row["alert_event_id"], row["rev"]))
    return out


def confirm_in(row: Any) -> ConfirmIn:
    try:
        source = ConfirmSource(row["source"])
    except ValueError:
        source = ConfirmSource.desktop
    return ConfirmIn(id=row["uuid"], occurred_at=parse_utc(row["created_at"]), source=source)


def review_in(result: dict[str, str]) -> tuple[str, DailyReviewIn] | None:
    """Turn ``DailyReview.snapshot()`` into ``(day, DailyReviewIn)``.

    The local text is ``facts \\n\\n encouragement \\n suggestion`` (``review.facts.review_response``).
    """
    try:
        day, text = result["date"], result["text"]
        hour, minute = (int(part) for part in result.get("generated_at", "00:00").split(":")[:2])
        generated = datetime.fromisoformat(day).replace(hour=hour, minute=minute).astimezone().astimezone(UTC)
    except (KeyError, ValueError, TypeError):
        return None
    facts, _, tail = text.partition("\n\n")
    lines = [line for line in tail.splitlines() if line.strip()]
    encouragement = lines[0] if lines else ""
    suggestion = " ".join(lines[1:]) if len(lines) > 1 else ""
    return day, DailyReviewIn(encouragement=encouragement[:500], suggestion=suggestion[:500], generated_at=generated,
                              facts={"summary": facts[:4000], "source": "desktop"})
