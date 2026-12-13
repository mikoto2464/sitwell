from __future__ import annotations

import uuid

from .conftest import iso


def test_desktop_status_online_flag(register, login, clock):
    desk = register()
    phone = login(desk.email, kind="mobile")
    assert phone.get("/state").json()["desktop"] is None

    sid = str(uuid.uuid4())
    body = {
        "guarding": True,
        "calibrated": True,
        "posture_state": "tracking",
        "active_session_id": sid,
        "quiet_until": "2026-12-13T14:00:00+08:00",
    }
    assert desk.put("/devices/me/status", body).status_code == 204
    d = phone.get("/state").json()["desktop"]
    assert d["online"] is True and d["guarding"] is True and d["active_session_id"] == sid
    assert d["device_name"] == "desktop-1" and d["device_id"] == desk.tokens["device_id"]
    assert d["quiet_until"] == "2026-12-13T06:00:00Z"
    assert d["reported_at"] == iso(clock.now)

    clock.advance(seconds=31)
    assert phone.get("/state").json()["desktop"]["online"] is False

    r = phone.put("/devices/me/status", {"guarding": False})
    assert r.status_code == 403 and r.json()["code"] == "desktop_only"


def test_test_notification_per_device(register, login):
    desk = register()
    phone1 = login(desk.email, kind="mobile")
    phone2 = login(desk.email, kind="mobile")
    r = desk.post("/notifications/test", {"kind": "water"})
    assert r.status_code == 201
    note = r.json()
    assert note["test"] is True and note["kind"] == "water"

    assert [n["id"] for n in phone1.get("/state").json()["notifications"]] == [note["id"]]
    assert [n["id"] for n in phone2.get("/state").json()["notifications"]] == [note["id"]]
    assert desk.get("/state").json()["notifications"] == []

    assert phone1.post(f"/notifications/{note['id']}/ack").status_code == 204
    assert phone1.post(f"/notifications/{note['id']}/ack").status_code == 204  # idempotent
    assert phone1.get("/state").json()["notifications"] == []
    assert len(phone2.get("/state").json()["notifications"]) == 1  # per-device delivery

    assert desk.post(f"/notifications/{note['id']}/ack").status_code == 404
    assert phone1.post(f"/notifications/{uuid.uuid4()}/ack").json()["code"] == "not_found"


def test_notifications_expire(register, login, clock):
    desk = register()
    phone = login(desk.email, kind="mobile")
    desk.post("/notifications/test", {"kind": "move"})
    clock.advance(minutes=11)
    assert phone.get("/state").json()["notifications"] == []


def test_state_shape(register, clock):
    a = register()
    s = a.get("/state").json()
    assert s["server_time"] == iso(clock.now)
    assert [r["kind"] for r in s["reminders"]] == ["water", "move"]
    assert s["today"]["day"] == "2026-12-13"
    assert s["latest_review"] is None
