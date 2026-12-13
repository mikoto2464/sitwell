"""Desktop sync against the REAL server app in-process (temp SQLite, FastAPI TestClient)."""
from __future__ import annotations

import json
import os
import sqlite3
import stat
import time
import uuid
from datetime import UTC, datetime, timedelta

import pytest
from cloud_support import PASSWORD, SERVER, Server, pump, settle

from sitwell_desktop.cloud.client import ApiError, AuthError, OfflineError, SitWellClient, normalize_server_url
from sitwell_desktop.cloud.credentials import CredentialStore
from sitwell_desktop.cloud.sync import OFFLINE, ONLINE, SIGNED_OUT, SyncEngine
from sitwell_desktop.posture.engine import PostureEngine
from sitwell_desktop.storage import SCHEMA_VERSION, Store, schema_version
from sitwell_desktop.wellbeing import HealthReminders
from sitwell_protocol import ConfirmIn, ConfirmSource, DesktopStatusIn, ReminderPatch


@pytest.fixture
def server(tmp_path):
    s = Server(tmp_path)
    yield s
    s.close()


@pytest.fixture
def desktop(tmp_path, server):
    root = tmp_path / "desktop"
    store = Store(root / "sitwell.sqlite3")
    health = HealthReminders({}, time.monotonic(), time.time(), datetime.now().date().isoformat())
    status = {"body": DesktopStatusIn(guarding=False)}
    engine = SyncEngine(store, root, health=health, desktop_status=lambda: status["body"],
                        http_factory=server.factory)
    engine.status_body = status
    yield engine
    engine.stop()
    store.close()


def sign_in(engine, register=True, email=None):
    email = email or f"u{uuid.uuid4().hex[:8]}@example.com"
    result = {}
    engine.sign_in(SERVER, email, PASSWORD, lambda ok, msg: result.update(ok=ok, msg=msg),
                   register=register, display_name="桌面")
    pump(engine, lambda: "ok" in result)
    assert result["ok"], result["msg"]
    return email


def finished_session(store, source="camera", valid=60., alerts=1):
    engine = PostureEngine()
    engine.valid_seconds, engine.deviation_seconds, engine.alert_count = valid, 5., alerts
    sid = store.start(source, "screen")
    event = store.event(sid, "alert", "头部位置比参考更低", 12)
    store.checkpoint(sid, engine, finish=True)
    return sid, event


# -- client -------------------------------------------------------------------------------
def test_normalize_server_url():
    assert normalize_server_url(" 192.168.1.5:8000/api/v1/ ") == "http://192.168.1.5:8000"
    assert normalize_server_url("HTTPS://sit.example.com/") == "https://sit.example.com"
    for bad in ("", "ftp://x", "http://"):
        with pytest.raises(ValueError):
            normalize_server_url(bad)


def test_register_login_logout_and_errors_via_client(server):
    saved = []
    client = SitWellClient(SERVER, http=server.http, on_tokens=saved.append)
    from sitwell_protocol import DeviceInfo, DeviceKind, LoginIn, RegisterIn
    device = DeviceInfo(name="pc", kind=DeviceKind.desktop, platform="linux")
    pair = client.register(RegisterIn(email="a@example.com", password=PASSWORD, device=device))
    assert saved == [pair] and client.me().user.email == "a@example.com"
    with pytest.raises(ApiError) as taken:
        client.register(RegisterIn(email="a@example.com", password=PASSWORD, device=device))
    assert taken.value.code == "email_taken" and "已经注册" in taken.value.message
    other = SitWellClient(SERVER, http=server.http)
    with pytest.raises(AuthError) as wrong:
        other.login(LoginIn(email="a@example.com", password="wrong-password", device=device))
    assert wrong.value.code == "invalid_credentials"
    client.logout()
    assert not client.signed_in
    client.refresh_token = pair.refresh_token
    with pytest.raises(AuthError):
        client.me()  # Access token still valid but the device is revoked.


def test_offline_errors_are_typed(server):
    server.down = True
    client = SitWellClient(SERVER, http=server.factory(), refresh_token="x", access_token="y")
    with pytest.raises(OfflineError):
        client.state()


# -- credentials / sign-in ------------------------------------------------------------------
def test_sign_in_persists_credentials_privately_and_sign_out_clears(desktop, server, tmp_path):
    assert desktop.status.state == SIGNED_OUT
    email = sign_in(desktop)
    path = tmp_path / "desktop" / "cloud.json"
    data = json.loads(path.read_text())
    assert data["email"] == email and data["refresh_token"] and data["server_url"] == SERVER
    if os.name == "posix":
        assert stat.S_IMODE(path.stat().st_mode) == 0o600
    pump(desktop, lambda: desktop.status.state == ONLINE)
    me = server.phone(email).me()
    assert [d.kind.value for d in me.devices] == ["desktop", "mobile"]

    desktop.sign_out()
    pump(desktop, lambda: not desktop._inflight)
    assert desktop.status.state == SIGNED_OUT
    data = json.loads(path.read_text())
    assert data["refresh_token"] == "" and data["server_url"] == SERVER
    assert [d.kind.value for d in server.phone(email).me().devices] == ["mobile", "mobile"]

    # A restarted desktop with stored credentials is signed in again without a password.
    sign_in(desktop, register=False, email=email)
    restarted = SyncEngine(desktop.store, tmp_path / "desktop", http_factory=server.factory)
    assert restarted.signed_in and restarted.status.email == email
    restarted.stop()


def test_bad_login_reports_chinese_message(desktop):
    result = {}
    desktop.sign_in(SERVER, "nobody@example.com", PASSWORD, lambda ok, msg: result.update(ok=ok, msg=msg))
    pump(desktop, lambda: "ok" in result)
    assert not result["ok"] and "邮箱或密码" in result["msg"] and not desktop.signed_in
    desktop.sign_in("ftp://x", "a@example.com", PASSWORD, lambda ok, msg: result.update(ok=ok, msg=msg))
    assert not result["ok"] and "服务器地址" in result["msg"]


def test_link_code_for_phone_login(desktop, server):
    sign_in(desktop)
    got = {}
    desktop.request("link", lambda c: c.create_link_code(), lambda value, err: got.update(value=value, err=err))
    pump(desktop, lambda: "value" in got)
    code = got["value"]
    assert code.link_uri.startswith("sitwell://link?server=http%3A%2F%2F192.168.1.10%3A8000&code=")
    from sitwell_protocol import DeviceInfo, DeviceKind, LinkIn
    phone = SitWellClient(SERVER, http=server.http)
    response = phone.request("POST", "/auth/link", LinkIn(code=code.code, device=DeviceInfo(
        name="phone", kind=DeviceKind.mobile)), auth=False)
    assert response.status_code == 200


# -- outbox ---------------------------------------------------------------------------------
def test_outbox_push_is_idempotent_and_totals_monotonic(desktop, server):
    store = desktop.store
    email = sign_in(desktop)
    sid, event = finished_session(store)
    store.review_alert(event, "useful")
    finished_session(store, source="video")  # Video-file sessions never leave the machine.
    assert store.pending_sync_count() == 3
    settle(desktop)
    assert store.pending_sync_count() == 0
    phone = server.phone(email)
    sessions = phone.sessions()
    assert len(sessions) == 1 and sessions[0].source.value == "camera" and sessions[0].status.value == "finished"
    assert sessions[0].valid_seconds == 60 and str(sessions[0].id) == store.session_uuid(sid)
    events = phone.events(sessions[0].id)
    assert [(e.kind, e.verdict.value) for e in events] == [("alert", "useful")]

    # Push everything again: nothing duplicates; a lower local total never lowers the server's.
    store.reset_sync_marks()
    store.db.execute("UPDATE sessions SET valid_seconds=10")
    store.db.commit()
    settle(desktop)
    sessions = phone.sessions()
    assert len(sessions) == 1 and sessions[0].valid_seconds == 60
    assert len(phone.events(sessions[0].id)) == 1
    assert phone.state().today.sessions == 1


def test_active_session_is_pushed_live_then_finished(desktop, server):
    store = desktop.store
    email = sign_in(desktop)
    engine = PostureEngine()
    sid = store.start("demo", "screen")
    desktop.active_session = lambda: sid
    settle(desktop)
    assert server.phone(email).sessions()[0].status.value == "active"
    engine.valid_seconds = 33
    store.checkpoint(sid, engine, finish=True)
    settle(desktop)
    session = server.phone(email).sessions()[0]
    assert session.status.value == "finished" and session.valid_seconds == 33 and session.source.value == "demo"


def test_offline_queue_then_reconnect_flushes(desktop, server):
    store = desktop.store
    email = sign_in(desktop)
    pump(desktop, lambda: desktop.status.state == ONLINE)
    server.down = True
    finished_session(store)
    desktop._due.clear()
    pump(desktop, lambda: desktop.status.state == OFFLINE)
    assert desktop.status.pending == 2 and "无法连接" in desktop.status.last_error
    desktop._retry_at = 0.  # Skip the backoff wait; next probe fails again while down.
    pump(desktop, lambda: desktop._backoff >= 2)
    assert desktop.status.state == OFFLINE
    server.down = False
    desktop._retry_at = 0.
    pump(desktop, lambda: desktop.status.state == ONLINE and desktop.status.pending == 0)
    assert len(server.phone(email).sessions()) == 1


def test_offline_confirmation_is_uploaded_with_original_time(desktop, server):
    store, health = desktop.store, desktop.health
    email = sign_in(desktop)
    server.down = True
    pump(desktop, lambda: desktop.status.state == OFFLINE or not desktop._inflight)
    health.confirm("water", time.monotonic(), time.time(),
                   lambda was_due, prefs: store.confirm_health("water", "desktop", was_due, prefs))
    desktop.local_confirmed("water")
    created = store.db.execute("SELECT created_at FROM health_confirmations").fetchone()[0]
    server.down = False
    desktop._retry_at = 0.
    settle(desktop)
    assert store.pending_sync_count() == 0
    assert store.db.execute("SELECT result FROM health_confirmations").fetchone()[0] == "accepted"
    phone = server.phone(email)
    rows = phone.request("GET", "/confirmations").json()
    assert len(rows) == 1 and datetime.fromisoformat(rows[0]["occurred_at"]) == datetime.fromisoformat(created)
    assert health.count("water") == 1


# -- reminders -------------------------------------------------------------------------------
def test_phone_confirmation_resets_desktop_countdown_and_counts(desktop, server):
    health = desktop.health
    email = sign_in(desktop)
    settle(desktop)
    reminder = health.reminder("move")
    assert 44 * 60 < reminder.remaining(time.monotonic()) <= 45 * 60
    # 45 minutes pass on the server: the mirrored deadline is due and fires exactly once.
    server.offset = timedelta(minutes=45, seconds=10)
    settle(desktop)
    assert health.tick(time.monotonic()) == ["water", "move"] and reminder.due
    for _ in range(2):  # Later polls of the same period never re-arm or refire it.
        settle(desktop)
        assert reminder.due and health.tick(time.monotonic()) == []

    phone = server.phone(email)
    out = phone.confirm("move", ConfirmIn(id=uuid.uuid4(), occurred_at=datetime.now(UTC) + server.offset,
                                          source=ConfirmSource.mobile))
    assert out.status.value == "accepted"
    changes = []
    desktop.on_health = lambda: changes.append(1)
    settle(desktop)
    assert changes and not reminder.due and health.count("move") == 1
    assert 44 * 60 < reminder.remaining(time.monotonic()) <= 45 * 60
    assert 290 < reminder.confirmation_remaining(time.monotonic()) <= 300  # Server cooldown mirrored.
    assert health.tick(time.monotonic()) == []


def test_desktop_confirm_during_phone_cooldown(desktop, server):
    store, health = desktop.store, desktop.health
    email = sign_in(desktop)
    settle(desktop)
    phone = server.phone(email)
    phone.confirm("water", ConfirmIn(id=uuid.uuid4(), occurred_at=datetime.now(UTC), source=ConfirmSource.mobile))
    # The desktop has not polled yet: its local cooldown is clear, so the click is accepted locally...
    assert health.confirm("water", time.monotonic(), time.time(),
                          lambda was_due, prefs: store.confirm_health("water", "desktop", was_due, prefs))
    desktop.local_confirmed("water")
    assert health.count("water") == 1
    settle(desktop)
    # ...but the server answers ``cooldown``; counts follow the server (one confirmation).
    assert store.db.execute("SELECT result FROM health_confirmations").fetchone()[0] == "cooldown"
    assert phone.state().today.water_confirmations == 1
    assert health.count("water") == 1
    assert health.reminder("water").confirmation_remaining(time.monotonic()) > 0


def test_local_settings_and_snooze_go_to_server(desktop, server):
    health = desktop.health
    email = sign_in(desktop)
    settle(desktop)
    now = time.monotonic()
    health.configure("water", 50, True, now)
    desktop.local_configured("water", 50, True)
    reminder = health.reminder("move")
    reminder.deadline = now - 1
    health.tick(now)
    health.snooze("move", now)
    desktop.local_snoozed("move")
    settle(desktop)
    states = {s.kind.value: s for s in server.phone(email).reminders()}
    assert states["water"].interval_minutes == 50
    assert states["move"].snoozed_until is not None
    assert health.reminder("water").minutes == 50 and not reminder.due
    # Server-side change (e.g. from the phone) is mirrored.
    server.phone(email).patch_reminder("water", ReminderPatch(enabled=False))
    settle(desktop)
    assert not health.reminder("water").enabled


def test_new_account_adopts_local_intervals(desktop, server):
    desktop.health.configure("move", 60, True, time.monotonic())
    email = sign_in(desktop)
    settle(desktop)
    assert {s.kind.value: s.interval_minutes for s in server.phone(email).reminders()}["move"] == 60


# -- tokens, heartbeat, review, history ----------------------------------------------------------
def test_expired_access_token_is_refreshed_and_rotation_persisted(desktop, server, tmp_path):
    from sitwell_server.security import create_access_token
    sign_in(desktop)
    creds = desktop.credentials.current
    expired = create_access_token(server.app.state.settings.jwt_secret, uuid.UUID(creds.user_id),
                                  uuid.UUID(creds.device_id), -60)
    desktop.client.access_token = expired
    settle(desktop)
    assert desktop.status.state == ONLINE
    rotated = CredentialStore(tmp_path / "desktop").current
    assert rotated.refresh_token != creds.refresh_token and rotated.access_token != expired


def test_rejected_refresh_signs_out(desktop, server):
    email = sign_in(desktop)
    phone = server.phone(email)
    desktop_id = desktop.credentials.current.device_id
    phone.delete_device(desktop_id)  # Removed from the phone's device list.
    desktop._due.clear()
    pump(desktop, lambda: desktop.status.state == SIGNED_OUT)
    assert "移出" in desktop.status.last_error or "重新登录" in desktop.status.last_error
    assert not desktop.credentials.current.signed_in


def test_heartbeat_makes_desktop_online_for_phone(desktop, server):
    email = sign_in(desktop)
    sid = desktop.store.start("camera", "screen")
    desktop.status_body["body"] = DesktopStatusIn(guarding=True, calibrated=True, posture_state="tracking",
                                                  active_session_id=desktop.store.session_uuid(sid))
    settle(desktop)
    state = server.phone(email).state()
    assert state.desktop is not None and state.desktop.online and state.desktop.guarding
    assert str(state.desktop.active_session_id) == desktop.store.session_uuid(sid)


def test_review_upload_once_per_generation(desktop, server):
    email = sign_in(desktop)
    day = datetime.now().date().isoformat()
    snapshot = {"date": day, "generated_at": "09:30", "text": "有效坐姿观察 1 分 0 秒。\n\n你今天留出了时间。\n下次把资料放高一点。"}
    desktop.review_ready(snapshot)
    settle(desktop)
    review = server.phone(email).state().latest_review
    assert review.encouragement == "你今天留出了时间。" and review.suggestion == "下次把资料放高一点。"
    assert review.day.isoformat() == day and "有效坐姿" in review.facts["summary"]
    desktop.review_ready(snapshot)
    assert "review" not in desktop._pending  # Already uploaded.


def test_clear_history_wipes_cloud_but_keeps_reminder_settings(desktop, server):
    store = desktop.store
    email = sign_in(desktop)
    finished_session(store)
    settle(desktop)
    phone = server.phone(email)
    phone.patch_reminder("water", ReminderPatch(interval_minutes=40))
    assert len(phone.sessions()) == 1
    store.clear_history()
    desktop.history_cleared()
    settle(desktop)
    assert phone.sessions() == [] and "clear_history" not in desktop._pending
    assert {s.kind.value: s.interval_minutes for s in phone.reminders()}["water"] == 40
    # New local data after the wipe is uploaded normally.
    finished_session(store)
    settle(desktop)
    assert len(phone.sessions()) == 1


def test_test_notification_reaches_phone(desktop, server):
    email = sign_in(desktop)
    phone = server.phone(email)
    got = {}
    desktop.request("test-water", lambda c: c.test_notification("water"), lambda v, e: got.update(v=v, e=e))
    pump(desktop, lambda: "v" in got)
    notes = phone.state().notifications
    assert [n.kind.value for n in notes] == ["water"] and notes[0].test


# -- storage migration ---------------------------------------------------------------------
V1 = """
CREATE TABLE sessions (id INTEGER PRIMARY KEY, started_at TEXT NOT NULL, ended_at TEXT, source TEXT NOT NULL,
    mode TEXT NOT NULL, valid_seconds REAL DEFAULT 0, deviation_seconds REAL DEFAULT 0, alerts INTEGER DEFAULT 0);
CREATE TABLE events (id INTEGER PRIMARY KEY, session_id INTEGER NOT NULL, created_at TEXT NOT NULL,
    kind TEXT NOT NULL, detail TEXT NOT NULL, elapsed_seconds REAL NOT NULL);
CREATE TABLE settings (key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE alert_feedback (alert_event_id INTEGER PRIMARY KEY, verdict TEXT NOT NULL, updated_at TEXT NOT NULL);
CREATE TABLE health_confirmations (id INTEGER PRIMARY KEY, created_at TEXT NOT NULL, kind TEXT NOT NULL,
    source TEXT NOT NULL, was_due INTEGER NOT NULL);
INSERT INTO sessions VALUES (1, '2026-12-01T01:00:00+00:00', '2026-12-01T02:00:00+00:00', 'camera', 'screen', 3000, 120, 4);
INSERT INTO sessions VALUES (2, '2026-12-02T01:00:00+00:00', 'interrupted', 'demo', 'reading', 50, 0, 0);
INSERT INTO sessions VALUES (3, '2026-12-03T01:00:00+00:00', '2026-12-03T01:10:00+00:00', 'video', 'screen', 600, 0, 0);
INSERT INTO events VALUES (1, 1, '2026-12-01T01:30:00+00:00', 'alert', '头部位置比参考更低', 1800);
INSERT INTO events VALUES (2, 1, '2026-12-01T02:00:00+00:00', 'stop', '结束', 3600);
INSERT INTO alert_feedback VALUES (1, 'false_alarm', '2026-12-01T03:00:00+00:00');
INSERT INTO health_confirmations VALUES (1, '2026-12-01T01:45:00+00:00', 'water', 'desktop', 1);
INSERT INTO settings VALUES ('hold_seconds', '8');
PRAGMA user_version=1;
"""


def test_v1_database_migrates_to_v2_without_data_loss_and_uploads(tmp_path, server):
    path = tmp_path / "desktop" / "sitwell.sqlite3"
    path.parent.mkdir()
    db = sqlite3.connect(path)
    db.executescript(V1)
    db.close()
    store = Store(path)
    assert schema_version(store.db) == SCHEMA_VERSION == 2
    rows = store.db.execute("SELECT * FROM sessions ORDER BY id").fetchall()
    assert [(r["source"], r["valid_seconds"], r["ended_at"]) for r in rows][:2] == [
        ("camera", 3000, "2026-12-01T02:00:00+00:00"), ("demo", 50, "interrupted")]
    uuids = [r["uuid"] for r in rows] + [r["uuid"] for r in store.db.execute("SELECT uuid FROM events")]
    uuids.append(store.db.execute("SELECT uuid FROM health_confirmations").fetchone()[0])
    assert len(set(uuids)) == 6 and all(uuid.UUID(u).version == 4 for u in uuids)
    assert store.load_settings()["hold_seconds"] == 8 and len(store.alert_reviews()) == 1
    assert store.pending_sync_count() == 2 + 2 + 1 + 1  # camera+demo sessions, events, feedback, confirmation
    store.close()
    store = Store(path)  # Reopening keeps the ids stable.
    assert [r["uuid"] for r in store.db.execute("SELECT uuid FROM sessions ORDER BY id")] == uuids[:3]

    engine = SyncEngine(store, tmp_path / "desktop", http_factory=server.factory)
    email = sign_in(engine)
    settle(engine)
    phone = server.phone(email)
    sessions = {s.source.value: s for s in phone.sessions()}
    assert set(sessions) == {"camera", "demo"} and sessions["demo"].status.value == "interrupted"
    events = phone.events(sessions["camera"].id)
    assert {e.kind: e.verdict for e in events}["alert"].value == "false_alarm"
    assert len(phone.request("GET", "/confirmations", params={"day": "2026-12-01"}).json()) == 1
    assert store.pending_sync_count() == 0
    engine.stop()
    store.close()


def test_feedback_change_after_upload_is_resent(desktop, server):
    store = desktop.store
    email = sign_in(desktop)
    _sid, event = finished_session(store)
    store.review_alert(event, "useful")
    settle(desktop)
    store.review_alert(event, "false_alarm")
    assert store.pending_sync_count() == 1
    settle(desktop)
    phone = server.phone(email)
    assert phone.events(phone.sessions()[0].id)[0].verdict.value == "false_alarm"


def test_engine_tick_never_blocks_on_network(desktop, server, monkeypatch):
    sign_in(desktop)
    import threading
    gate = threading.Event()
    original = server.http.request

    def slow(*args, **kwargs):
        gate.wait(5)
        return original(*args, **kwargs)

    monkeypatch.setattr(server.http, "request", slow)
    desktop._due.clear()
    started = time.monotonic()
    for _ in range(20):
        desktop.tick()
    assert time.monotonic() - started < 0.5
    gate.set()
    pump(desktop, lambda: not desktop._inflight)


def test_cloud_status_summary_texts(desktop):
    assert "未登录" in desktop.status.summary()
    sign_in(desktop)
    finished_session(desktop.store)
    desktop._refresh_status(force=True)
    assert "待上传 2 条" in desktop.status.summary()
    settle(desktop)
    assert "已同步" in desktop.status.summary()


def test_confirmations_of_other_days_do_not_count_today(desktop):
    store = desktop.store
    yesterday = (datetime.now() - timedelta(days=1)).date().isoformat()
    store.confirm_health("water", "desktop", False, {})
    assert store.pending_confirmation_counts(yesterday) == {}
    assert store.pending_confirmation_counts(datetime.now().date().isoformat()) == {"water": 1}


def test_reused_refresh_token_is_rejected_and_signs_out(desktop, server):
    from sitwell_server.security import create_access_token
    sign_in(desktop)
    creds = desktop.credentials.current
    phone_side = SitWellClient(SERVER, http=server.http, refresh_token=creds.refresh_token)
    phone_side.refresh()  # Someone else rotated our refresh token: ours is now a reused token.
    desktop.client.access_token = create_access_token(server.app.state.settings.jwt_secret,
                                                      uuid.UUID(creds.user_id), uuid.UUID(creds.device_id), -60)
    desktop._due.clear()
    pump(desktop, lambda: desktop.status.state == SIGNED_OUT)
    assert "重新登录" in desktop.status.last_error and not desktop.credentials.current.signed_in
