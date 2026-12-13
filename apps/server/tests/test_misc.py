from __future__ import annotations

import uuid
from datetime import timedelta

from .conftest import API, iso


def review(day_text="今天坐得不错", generated="2026-12-13T12:00:00Z"):
    return {"encouragement": day_text, "suggestion": "多喝水", "generated_at": generated, "facts": {"alerts": 3}}


def test_reviews(register):
    a = register()
    assert a.get("/reviews/latest").status_code == 404
    r = a.put("/reviews/2026-12-12", review())
    assert r.status_code == 200 and r.json()["day"] == "2026-12-12"
    a.put("/reviews/2026-12-13", review("第二天"))
    a.put("/reviews/2026-12-12", review("覆盖"))
    assert a.get("/reviews/latest").json()["encouragement"] == "第二天"
    assert a.get("/reviews/2026-12-12").json()["encouragement"] == "覆盖"
    assert a.get("/reviews/2026-12-12").json()["facts"] == {"alerts": 3}
    assert a.get("/reviews/2026-12-01").json()["code"] == "not_found"
    assert a.get("/state").json()["latest_review"]["day"] == "2026-12-13"
    assert a.get("/reviews/not-a-day").status_code == 422


def test_breaks(register, clock):
    a = register(kind="mobile")
    bid = uuid.uuid4()
    body = {
        "id": str(bid),
        "started_at": iso(clock.now),
        "activity_id": "stretch-1",
        "mood": "tired",
        "interests": ["music"],
        "minutes": 5,
    }
    r = a.put(f"/breaks/{bid}", body)
    assert r.status_code == 200 and r.json()["feedback"] is None
    body |= {"feedback": "easier", "feedback_at": iso(clock.now + timedelta(minutes=5))}
    assert a.put(f"/breaks/{bid}", body).json()["feedback"] == "easier"
    assert len(a.get("/breaks").json()) == 1
    other = uuid.uuid4()
    r = a.put(f"/breaks/{other}", body)
    assert r.status_code == 422 and r.json()["code"] == "id_mismatch"


def test_delete_history_keeps_reminder_settings(register, clock):
    a = register()
    sid = uuid.uuid4()
    a.post(
        "/sync/posture",
        {
            "sessions": [
                {
                    "id": str(sid),
                    "started_at": iso(clock.now),
                    "status": "active",
                    "source": "demo",
                    "mode": "m",
                    "valid_seconds": 1,
                    "deviation_seconds": 0,
                    "alerts": 0,
                }
            ]
        },
    )
    a.patch("/reminders/water", {"interval_minutes": 60})
    a.post("/reminders/move/confirm", {"id": str(uuid.uuid4()), "occurred_at": iso(clock.now), "source": "desktop"})
    a.put("/reviews/2026-12-13", review())
    bid = uuid.uuid4()
    a.put(f"/breaks/{bid}", {"id": str(bid), "started_at": iso(clock.now), "activity_id": "x", "minutes": 3})

    assert a.delete("/history").status_code == 204
    assert a.get("/sessions").json() == []
    assert a.get("/confirmations").json() == []
    assert a.get("/breaks").json() == []
    assert a.get("/reviews/latest").status_code == 404
    water = next(r for r in a.get("/reminders").json() if r["kind"] == "water")
    assert water["interval_minutes"] == 60


def test_user_isolation(register, clock):
    a, b = register(), register()
    sid, eid, bid = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
    sess = {
        "id": str(sid),
        "started_at": iso(clock.now),
        "status": "active",
        "source": "camera",
        "mode": "m",
        "valid_seconds": 5,
        "deviation_seconds": 0,
        "alerts": 0,
    }
    ev = {
        "id": str(eid),
        "session_id": str(sid),
        "created_at": iso(clock.now),
        "kind": "alert",
        "detail": "",
        "elapsed_seconds": 0,
    }
    a.post("/sync/posture", {"sessions": [sess], "events": [ev]})
    a.put("/reviews/2026-12-13", review())
    a.put(f"/breaks/{bid}", {"id": str(bid), "started_at": iso(clock.now), "activity_id": "x", "minutes": 3})
    a.post("/reminders/water/confirm", {"id": str(uuid.uuid4()), "occurred_at": iso(clock.now), "source": "desktop"})
    a.put("/devices/me/status", {"guarding": True})

    assert b.get("/sessions").json() == []
    assert b.get(f"/sessions/{sid}/events").status_code == 404
    assert b.get("/reviews/latest").status_code == 404
    assert b.get("/breaks").json() == []
    assert b.get("/confirmations").json() == []
    state = b.get("/state").json()
    assert state["desktop"] is None and state["today"]["sessions"] == 0
    assert len(b.get("/me").json()["devices"]) == 1
    assert b.delete(f"/devices/{a.tokens['device_id']}").status_code == 404

    # B cannot hijack A's ids or attach events to A's session.
    r = b.post("/sync/posture", {"sessions": [sess | {"valid_seconds": 999}]})
    assert r.status_code == 409 and r.json()["code"] == "id_conflict"
    r = b.post("/sync/posture", {"events": [ev | {"id": str(uuid.uuid4())}]})
    assert r.status_code == 422 and r.json()["code"] == "unknown_session"
    r = b.post(
        "/sync/posture", {"feedback": [{"event_id": str(eid), "verdict": "useful", "updated_at": iso(clock.now)}]}
    )
    assert r.status_code == 409
    assert (
        b.put(
            f"/breaks/{bid}", {"id": str(bid), "started_at": iso(clock.now), "activity_id": "x", "minutes": 3}
        ).status_code
        == 409
    )
    assert a.get("/sessions").json()[0]["valid_seconds"] == 5

    # B deleting history leaves A untouched.
    b.delete("/history")
    assert len(a.get("/sessions").json()) == 1


def test_error_shapes_and_body_limit(client, register):
    r = client.get(API + "/nope")
    assert r.status_code == 404 and r.json() == {"detail": "Not Found", "code": "not_found"}
    r = client.post(API + "/auth/register", json={"email": "bad"})
    assert r.status_code == 422 and set(r.json()) == {"detail", "code"} and r.json()["code"] == "validation_error"
    r = client.post(API + "/auth/register", content=b"{not json", headers={"content-type": "application/json"})
    assert r.status_code == 422 and r.json()["code"] == "validation_error"
    a = register()
    big = {"sessions": [], "events": [], "feedback": [], "pad": "x" * 70_000}
    r = a.post("/sync/posture", big)
    assert r.status_code == 413 and r.json()["code"] == "payload_too_large"

    def chunks():  # no Content-Length: limit enforced while streaming
        for _ in range(70):
            yield b" " * 1024

    r = client.post(API + "/sync/posture", content=chunks(), headers=a.headers | {"content-type": "application/json"})
    assert r.status_code == 413 and r.json()["code"] == "payload_too_large"


def test_openapi(client):
    spec = client.get("/openapi.json").json()
    assert "/api/v1/state" in spec["paths"]
