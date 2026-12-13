from __future__ import annotations

import uuid
from datetime import timedelta

from .conftest import START, iso, parse


def _confirm(acct, kind, when, *, cid=None, test=False, source="desktop"):
    body = {"id": str(cid or uuid.uuid4()), "occurred_at": iso(when), "source": source, "test": test}
    r = acct.post(f"/reminders/{kind}/confirm", body)
    assert r.status_code == 200, r.text
    return r.json()


def test_defaults(register):
    a = register()
    rs = {r["kind"]: r for r in a.get("/reminders").json()}
    assert rs["water"]["interval_minutes"] == 30 and rs["move"]["interval_minutes"] == 45
    assert rs["water"]["enabled"] and rs["move"]["enabled"]
    assert parse(rs["water"]["next_due_at"]) == START + timedelta(minutes=30)
    assert rs["water"]["anchor_at"].endswith("Z")
    assert rs["water"]["cooldown_until"] is None


def test_patch_resets_anchor_and_snooze(register, clock):
    a = register()
    a.get("/reminders")
    a.post("/reminders/water/snooze", {"minutes": 10})
    clock.advance(minutes=7)
    r = a.patch("/reminders/water", {"interval_minutes": 20}).json()
    assert parse(r["anchor_at"]) == clock.now and r["snoozed_until"] is None
    assert parse(r["next_due_at"]) == clock.now + timedelta(minutes=20)

    off = a.patch("/reminders/water", {"enabled": False}).json()
    assert off["enabled"] is False and off["next_due_at"] is None
    clock.advance(minutes=3)
    on = a.patch("/reminders/water", {"enabled": True}).json()
    assert parse(on["anchor_at"]) == clock.now

    bad = a.patch("/reminders/water", {"interval_minutes": 2})
    assert bad.status_code == 422 and bad.json()["code"] == "validation_error"
    assert a.patch("/reminders/coffee", {"enabled": True}).status_code == 422


def test_confirm_accept_cooldown_duplicate(register, clock):
    a = register()
    a.get("/reminders")
    clock.advance(minutes=31)
    cid = uuid.uuid4()
    out = _confirm(a, "water", clock.now, cid=cid)
    assert out["status"] == "accepted"
    rem = out["reminder"]
    assert parse(rem["anchor_at"]) == clock.now
    assert parse(rem["cooldown_until"]) == clock.now + timedelta(seconds=300)
    assert parse(rem["last_confirmed_at"]) == clock.now
    assert parse(rem["next_due_at"]) == clock.now + timedelta(minutes=30)

    assert _confirm(a, "water", clock.now, cid=cid)["status"] == "duplicate"
    clock.advance(minutes=2)
    assert _confirm(a, "water", clock.now)["status"] == "cooldown"
    # move is independent
    assert _confirm(a, "move", clock.now)["status"] == "accepted"

    confs = a.get("/confirmations", params={"day": "2026-12-13"}).json()
    assert len(confs) == 2
    water = next(c for c in confs if c["kind"] == "water")
    assert water["was_due"] is True and water["id"] == str(cid)
    move = next(c for c in confs if c["kind"] == "move")
    assert move["was_due"] is False  # move was due at +45 min


def test_test_confirm_not_recorded(register, clock):
    a = register()
    before = a.get("/reminders").json()
    out = _confirm(a, "water", clock.now, test=True)
    assert out["status"] == "accepted"
    assert out["reminder"]["cooldown_until"] is None
    assert a.get("/confirmations").json() == []
    assert a.get("/reminders").json() == before


def test_offline_confirmation_uses_occurred_at(register, clock):
    a = register()
    a.get("/reminders")
    clock.advance(hours=2)
    offline = START + timedelta(minutes=50)  # happened while the phone was offline
    out = _confirm(a, "water", offline, source="mobile")
    assert out["status"] == "accepted"
    rem = out["reminder"]
    assert parse(rem["anchor_at"]) == offline
    assert parse(rem["cooldown_until"]) == offline + timedelta(seconds=300)
    # Now (2 h later) is outside the cooldown window.
    assert _confirm(a, "water", clock.now)["status"] == "accepted"
    # A late upload older than the latest accepted one is still recorded when it is
    # >= 300 s away from every accepted neighbour; it never moves the anchor back.
    older = _confirm(a, "water", START + timedelta(minutes=10))
    assert older["status"] == "accepted"
    assert parse(older["reminder"]["anchor_at"]) == clock.now
    # ...but one within 300 s of an accepted neighbour (before OR after) is cooldown.
    assert _confirm(a, "water", START + timedelta(minutes=48))["status"] == "cooldown"
    assert _confirm(a, "water", START + timedelta(minutes=13))["status"] == "cooldown"
    assert len([c for c in a.get("/confirmations").json() if c["kind"] == "water"]) == 3
    # Future timestamps are clamped to server time.
    clock.advance(minutes=10)
    fut = _confirm(a, "move", clock.now + timedelta(hours=1))
    assert parse(fut["reminder"]["anchor_at"]) == clock.now


def test_snooze_and_next_due(register, clock):
    a = register()
    a.get("/reminders")
    clock.advance(minutes=29)
    r = a.post("/reminders/water/snooze", {"minutes": 15}).json()
    assert parse(r["snoozed_until"]) == clock.now + timedelta(minutes=15)
    assert parse(r["next_due_at"]) == clock.now + timedelta(minutes=15)  # later than anchor+30
    short = a.post("/reminders/water/snooze", {"minutes": 1}).json()
    assert parse(short["next_due_at"]) == START + timedelta(minutes=30)  # max() keeps the schedule
    assert a.post("/reminders/water/snooze", {"minutes": 61}).status_code == 422
    clock.advance(minutes=5)
    after = _confirm(a, "water", clock.now)["reminder"]
    assert after["snoozed_until"] is None


def test_naive_timestamp_rejected(register):
    a = register()
    r = a.post(
        "/reminders/water/confirm", {"id": str(uuid.uuid4()), "occurred_at": "2026-12-13T08:00:00", "source": "mobile"}
    )
    assert r.status_code == 422 and r.json()["code"] == "validation_error"
