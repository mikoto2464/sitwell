"""Exercise the HTTP handler, TLS identity, and desktop reminder lifecycle."""
import hashlib
from http.client import HTTPResponse
from io import BytesIO
import json
import os
import ssl
from urllib.parse import parse_qs, urlsplit
from uuid import uuid4

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
import pytest
from OpenSSL import SSL
from PySide6.QtWidgets import QApplication

from sitwell_desktop.phone_link import LinkServer, _TLSStream
from sitwell_desktop.ui.main_window import MainWindow


class Client:
    def __init__(self, server):
        self.server = server
        self.pairing = {key: values[0] for key, values in parse_qs(urlsplit(server.pairing_text).query).items()}
        self.token = None
        self.identifier = str(uuid4())

    def request(self, path, body=None):
        payload = json.dumps(body).encode() if body is not None else b""
        method = "POST" if body is not None else "GET"
        headers = [f"{method} /v1/{path} HTTP/1.0", f"Content-Length: {len(payload)}"]
        if self.token:
            headers.append("Authorization: Bearer " + self.token)
        raw_request = "\r\n".join(headers).encode() + b"\r\n\r\n" + payload

        class Stream:
            def __init__(self, incoming):
                self.incoming = BytesIO(incoming)
                self.outgoing = BytesIO()

            def makefile(self, *_):
                return self.incoming

            def sendall(self, data):
                self.outgoing.write(data)

        stream = Stream(raw_request)
        self.server.RequestHandlerClass(stream, ("127.0.0.1", 12345), self.server)
        response = HTTPResponse(Stream(stream.outgoing.getvalue()))
        response.begin()
        return response.status, json.loads(response.read())

    def verify_fingerprint(self):
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        context.check_hostname = False  # The fingerprint is checked before sending any credentials.
        context.verify_mode = ssl.CERT_NONE
        client_in, client_out = ssl.MemoryBIO(), ssl.MemoryBIO()
        client = context.wrap_bio(client_in, client_out)
        server = SSL.Connection(self.server.context, None)
        server.set_accept_state()
        for _ in range(10):
            try:
                client.do_handshake()
                break
            except ssl.SSLWantReadError:
                packet = client_out.read()
                if packet:
                    server.bio_write(packet)
            try:
                server.do_handshake()
            except SSL.WantReadError:
                pass
            try:
                client_in.write(server.bio_read(65536))
            except SSL.WantReadError:
                pass
        assert hashlib.sha256(client.getpeercert(binary_form=True)).hexdigest() == self.pairing["pin"]
        # Run an HTTP request through the same reader and writer used by the TCP server.
        client.write(b"GET /v1/state HTTP/1.0\r\n\r\n")
        server.bio_write(client_out.read())
        stream = _TLSStream.__new__(_TLSStream)
        stream.ssl, stream.connection = SSL, server
        self.server.RequestHandlerClass(stream, ("127.0.0.1", 12345), self.server)
        client_in.write(server.bio_read(65536))
        assert client.read(4096).startswith(b"HTTP/1.0 401")

    def pair(self, code=None):
        status, body = self.request("pair", {"client": self.identifier, "code": code or self.pairing["code"]})
        if status == 200:
            self.token = body["token"]
        return status

    def state(self):
        status, state = self.request("state")
        assert status == 200
        return state

    def event(self, slot="move"):
        state = self.state()
        return state["demo"] if slot == "demo" else state["reminders"][slot]["event"]

    def complete(self, identifier):
        return self.request("complete", {"id": identifier})


@pytest.fixture
def linked_window(tmp_path, monkeypatch):
    monkeypatch.setenv("SITWELL_DATA_DIR", str(tmp_path))
    now = [100.]
    monkeypatch.setattr("sitwell_desktop.ui.dashboard.time.monotonic", lambda: now[0])
    app = QApplication.instance() or QApplication([])
    window = MainWindow()
    window.timer.stop()
    window.settings.sound = False
    window.phone_panel.server = LinkServer("127.0.0.1")
    client = Client(window.phone_panel.server)
    try:
        yield window, client, now
    finally:
        window._request_exit()


def test_pairing_pins_certificate_and_rejects_other_devices(linked_window):
    window, phone, now = linked_window
    phone.verify_fingerprint()
    assert phone.request("state")[0] == 401
    assert phone.pair("wrong") == 403
    assert phone.pair() == 200
    token = phone.token
    assert phone.pair() == 200 and phone.token == token  # Pair response can be retried.
    assert Client(window.phone_panel.server).pair() == 403
    now[0] += 601
    assert phone.pair() == 403
    assert phone.request("state")[0] == 200  # A paired phone may keep using its token.


def test_demo_then_live_handoff_counts_once_after_reconnect(linked_window):
    window, phone, now = linked_window
    assert phone.pair() == 200
    window.phone_panel.send_demo()
    demo = phone.event("demo")
    assert demo["demo"] and demo["status"] == "pending"
    assert phone.complete(demo["id"])[1]["event"]["status"] == "confirming"
    window._tick()
    assert phone.event("demo")["status"] == "completed"
    assert window.health_counts["move_count"] == 0
    now[0] = window.move_reminder.deadline
    window._tick()
    event = phone.event()
    assert event["status"] == "pending" and not event["demo"]
    now[0] += 13
    window._tick()
    assert not window.phone_panel.server.link.snapshot()["online"]
    assert phone.complete(event["id"])[1]["event"]["status"] == "confirming"
    assert phone.complete(event["id"])[1]["event"]["status"] == "confirming"
    window._tick()
    assert phone.complete(event["id"])[1]["event"]["status"] == "completed"
    assert window.health_counts["move_count"] == 1
    assert window.store.load_settings()["wellbeing"]["move_count"] == 1
    assert not window.move_reminder.due


def test_desktop_snooze_and_completion_win_races_without_double_counting(linked_window):
    window, phone, now = linked_window
    assert phone.pair() == 200
    now[0] = window.move_reminder.deadline
    window._tick()
    first = phone.event()["id"]
    assert phone.complete(first)[0] == 200
    window._snooze_health("move")
    window._tick()
    assert phone.complete(first)[1]["event"]["status"] == "cancelled"
    assert window.health_counts["move_count"] == 0
    now[0] = window.move_reminder.deadline
    window._tick()
    second = phone.event()["id"]
    assert second != first
    window._acknowledge_health("move")
    assert phone.complete(second)[1]["event"]["source"] == "desktop"
    window._tick()
    assert window.health_counts["move_count"] == 1


def test_water_and_move_have_independent_countdowns_and_confirmations(linked_window):
    window, phone, now = linked_window
    assert phone.pair() == 200
    assert phone.request("steps", {"day": window.today, "count": 3217})[0] == 404
    window.store.start("camera", "unified")
    window.store.start("demo", "unified")
    window._tick()
    state = phone.state()
    assert "steps" not in state and "step_sync" not in state
    for kind, timer in (("water", window.water_reminder), ("move", window.move_reminder)):
        assert state["reminders"][kind]["remaining"] == timer.remaining(now[0])
        assert state["reminders"][kind]["event"]["status"] == "scheduled"

    water = phone.event("water")["id"]
    move = phone.event("move")["id"]
    move_deadline = window.move_reminder.deadline
    now[0] += 10
    assert phone.complete(water)[1]["event"]["status"] == "confirming"
    window._tick()
    assert phone.complete(water)[1]["event"]["status"] == "completed"
    assert phone.event("water")["id"] != water
    assert phone.event("move")["id"] == move and window.move_reminder.deadline == move_deadline
    assert window.health_counts == {"water_count": 1, "move_count": 0}
    window._tick()
    assert phone.state()["desktop"]["sessions"] == 1
    assert phone.state()["desktop"]["water_count"] == 1

    now[0] = max(window.water_reminder.deadline, move_deadline)
    window._tick()
    assert phone.event("water")["status"] == phone.event("move")["status"] == "pending"
    assert phone.complete(move)[0] == 200
    window._tick()
    assert phone.event("water")["status"] == "pending"
    assert window.health_counts == {"water_count": 1, "move_count": 1}

    window.phone_panel.send_demo("water")
    demo = phone.event("demo")
    assert demo["kind"] == "water" and demo["demo"]
    assert phone.complete(demo["id"])[0] == 200
    window._tick()
    assert phone.event("demo")["status"] == "completed"
    assert window.health_counts == {"water_count": 1, "move_count": 1}


def test_due_during_quiet_does_not_turn_into_a_late_notification(linked_window):
    window, phone, _ = linked_window
    assert phone.pair() == 200
    link = window.phone_panel.server.link
    link.track_reminder("water", True, True, 0, 100, True)
    assert phone.state()["quiet"]
    assert phone.event("water")["due"] and phone.event("water")["muted"]
    link.track_reminder("water", True, True, 0, 100, False)
    assert not phone.state()["quiet"]
    assert phone.event("water")["muted"]


def test_early_activity_resets_move_timer_without_marking_a_reminder_due(linked_window):
    window, phone, now = linked_window
    assert phone.pair() == 200
    window._tick()
    event = phone.event("move")
    water_deadline = window.water_reminder.deadline
    old_deadline = window.move_reminder.deadline
    assert event["status"] == "scheduled" and not event["due"]
    now[0] += 60
    assert phone.complete(event["id"])[0] == 200
    window._tick()
    result = phone.complete(event["id"])[1]["event"]
    assert result["status"] == "completed" and not result["due"]
    assert window.move_reminder.deadline == old_deadline + 60
    assert window.water_reminder.deadline == water_deadline
    assert window.health_counts["move_count"] == 1


def test_confirmation_cooldown_is_shared_and_independent_of_reminders(linked_window):
    window, phone, now = linked_window
    assert phone.pair() == 200
    window._tick()
    assert window._acknowledge_health("water")
    window.reminder_widgets["water"]["enabled"].setChecked(False)
    window._tick()
    initial = phone.state()["reminders"]["water"]
    assert initial["confirmation_remaining"] == 300
    assert not window.reminder_widgets["water"]["done"].isEnabled()
    assert phone.complete(initial["event"]["id"])[1]["event"]["status"] == "cancelled"
    assert phone.complete(phone.event("move")["id"])[1]["event"]["status"] == "confirming"
    now[0] += 65
    window._tick()
    assert window.health_counts == {"water_count": 1, "move_count": 1}
    assert not window._acknowledge_health("move")
    assert phone.state()["reminders"]["move"]["confirmation_remaining"] == 300
    now[0] = 399.9
    window._tick()
    assert not window.reminder_widgets["water"]["done"].isEnabled()
    assert not window._acknowledge_health("water")
    assert phone.state()["reminders"]["water"]["confirmation_remaining"] == 1
    now[0] = 400.
    window._tick()
    assert window.reminder_widgets["water"]["done"].isEnabled()
    assert phone.complete(phone.event("water")["id"])[1]["event"]["status"] == "confirming"
    window._tick()
    assert window.health_counts == {"water_count": 2, "move_count": 1}
