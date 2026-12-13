from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

from .conftest import iso


def session(sid, started, *, status="active", valid=10.0, dev=1.0, alerts=0, ended=None):
    return {
        "id": str(sid),
        "started_at": iso(started),
        "ended_at": iso(ended) if ended else None,
        "status": status,
        "source": "camera",
        "mode": "study",
        "valid_seconds": valid,
        "deviation_seconds": dev,
        "alerts": alerts,
    }


def event(eid, sid, created, kind="alert"):
    return {
        "id": str(eid),
        "session_id": str(sid),
        "created_at": iso(created),
        "kind": kind,
        "detail": "head forward",
        "elapsed_seconds": 12.5,
    }


def test_batch_upsert_idempotent_monotonic(register, clock):
    a = register()
    sid, eid = uuid.uuid4(), uuid.uuid4()
    batch = {
        "sessions": [session(sid, clock.now, valid=100, dev=20, alerts=2)],
        "events": [event(eid, sid, clock.now + timedelta(seconds=30))],
        "feedback": [{"event_id": str(eid), "verdict": "useful", "updated_at": iso(clock.now)}],
    }
    r = a.post("/sync/posture", batch)
    assert r.status_code == 200 and r.json() == {"sessions": 1, "events": 1, "feedback": 1}
    assert a.post("/sync/posture", batch).status_code == 200  # retry is safe
    sessions = a.get("/sessions").json()
    assert len(sessions) == 1
    assert len(a.get(f"/sessions/{sid}/events").json()) == 1

    # Older snapshot with smaller totals must not decrease anything.
    stale = {"sessions": [session(sid, clock.now, valid=50, dev=5, alerts=1)]}
    a.post("/sync/posture", stale)
    s = a.get("/sessions").json()[0]
    assert (s["valid_seconds"], s["deviation_seconds"], s["alerts"]) == (100, 20, 2)
    assert s["device_id"] == a.tokens["device_id"]

    # Status only advances.
    end = clock.now + timedelta(minutes=30)
    a.post("/sync/posture", {"sessions": [session(sid, clock.now, status="finished", valid=200, ended=end)]})
    a.post("/sync/posture", {"sessions": [session(sid, clock.now, status="active", valid=150)]})
    a.post("/sync/posture", {"sessions": [session(sid, clock.now, status="interrupted", valid=150)]})
    s = a.get("/sessions").json()[0]
    assert s["status"] == "finished" and s["valid_seconds"] == 200 and s["ended_at"] == iso(end)

    # Feedback: last writer by updated_at wins; event replace keeps verdict.
    old_fb = {
        "feedback": [
            {"event_id": str(eid), "verdict": "false_alarm", "updated_at": iso(clock.now - timedelta(minutes=1))}
        ]
    }
    a.post("/sync/posture", old_fb)
    assert a.get(f"/sessions/{sid}/events").json()[0]["verdict"] == "useful"
    new_fb = {
        "feedback": [
            {"event_id": str(eid), "verdict": "false_alarm", "updated_at": iso(clock.now + timedelta(minutes=1))}
        ]
    }
    a.post("/sync/posture", new_fb)
    a.post("/sync/posture", {"events": [event(eid, sid, clock.now + timedelta(seconds=30))]})
    assert a.get(f"/sessions/{sid}/events").json()[0]["verdict"] == "false_alarm"


def test_event_unknown_session_rejected_atomically(register, clock):
    a = register()
    sid = uuid.uuid4()
    batch = {"sessions": [session(sid, clock.now)], "events": [event(uuid.uuid4(), uuid.uuid4(), clock.now)]}
    r = a.post("/sync/posture", batch)
    assert r.status_code == 422 and r.json()["code"] == "unknown_session"
    assert a.get("/sessions").json() == []  # whole batch rolled back
    r = a.post(
        "/sync/posture",
        {"feedback": [{"event_id": str(uuid.uuid4()), "verdict": "useful", "updated_at": iso(clock.now)}]},
    )
    assert r.status_code == 422 and r.json()["code"] == "unknown_event"


def test_sessions_listing(register, clock):
    a = register()
    ids = [uuid.uuid4() for _ in range(3)]
    a.post("/sync/posture", {"sessions": [session(sid, clock.now + timedelta(hours=i)) for i, sid in enumerate(ids)]})
    listed = a.get("/sessions").json()
    assert [s["id"] for s in listed] == [str(i) for i in reversed(ids)]
    page = a.get("/sessions", params={"limit": 1, "before": listed[0]["started_at"]}).json()
    assert [s["id"] for s in page] == [str(ids[1])]
    assert a.get("/sessions", params={"source": "demo"}).json() == []
    assert a.get(f"/sessions/{uuid.uuid4()}/events").status_code == 404


def test_today_summary_timezone_boundary(register, clock):
    a = register(tz="Asia/Shanghai")
    # 2026-12-13 23:30 and 2026-12-14 00:30 in Shanghai.
    late = datetime(2026, 12, 13, 15, 30, tzinfo=UTC)
    early = datetime(2026, 12, 13, 16, 30, tzinfo=UTC)
    a.post(
        "/sync/posture",
        {
            "sessions": [
                session(uuid.uuid4(), late, valid=100.4, dev=10, alerts=1),
                session(uuid.uuid4(), early, valid=50.6, dev=5, alerts=3),
            ]
        },
    )
    clock.now = datetime(2026, 12, 13, 17, 0, tzinfo=UTC)  # 01:00 on the 14th locally
    a.post("/reminders/water/confirm", {"id": str(uuid.uuid4()), "occurred_at": iso(clock.now), "source": "mobile"})
    a.post("/reminders/move/confirm", {"id": str(uuid.uuid4()), "occurred_at": iso(late), "source": "mobile"})
    t = a.get("/summary/today").json()
    assert t == {
        "day": "2026-12-14",
        "sessions": 1,
        "valid_seconds": 51,
        "deviation_seconds": 5,
        "alerts": 3,
        "water_confirmations": 1,
        "move_confirmations": 0,
    }
    assert len(a.get("/confirmations", params={"day": "2026-12-13"}).json()) == 1

    # Same instants for a UTC user: both sessions on the 13th.
    b = register(tz="UTC")
    b.post("/sync/posture", {"sessions": [session(uuid.uuid4(), late), session(uuid.uuid4(), early)]})
    assert b.get("/summary/today").json()["sessions"] == 2
    assert b.get("/summary/today").json()["day"] == "2026-12-13"
