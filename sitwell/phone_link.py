"""One paired phone, certificate-pinned HTTPS, and idempotent reminder confirmations."""
from collections import deque
from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import hmac
import ipaddress
import io
import json
import math
import secrets
import select
from threading import Lock, Thread
import time
from urllib.parse import urlencode

class PhoneLink:
    def __init__(self):
        self._lock = Lock()
        self._pair_code = secrets.token_urlsafe(24)
        self._pair_deadline = time.monotonic() + 600
        self._token = None
        self._client = None
        self._last_seen = -float("inf")
        self._events = {}
        self._reminders = {}
        self._deadlines = {}
        self._confirm_after = {}
        self._quiet = False
        self._closed_events = deque(maxlen=32)
        self._desktop = {}

    def pair(self, code, client):
        with self._lock:
            if time.monotonic() >= self._pair_deadline or not hmac.compare_digest(code, self._pair_code):
                return None
            if self._client is not None and self._client != client:
                return None
            self._client = client
            if self._token is None:
                self._token = secrets.token_urlsafe(32)
            self._last_seen = time.monotonic()
            return self._token

    def authorize(self, authorization):
        with self._lock:
            if self._token is None or not authorization.isascii() or not hmac.compare_digest(authorization, "Bearer " + self._token):
                return False
            self._last_seen = time.monotonic()
            return True

    def snapshot(self):
        with self._lock:
            now = time.monotonic()
            reminders = {kind: dict(value, confirmation_remaining=self._confirmation_remaining(kind, now),
                                    event=dict(self._events[kind]) if kind in self._events else None)
                         for kind, value in self._reminders.items()}
            demo = self._events.get("demo")
            move = self._events.get("move")
            # Earlier phones can still acknowledge an outstanding activity reminder.
            legacy = demo if self._live(demo) else move if move and move["due"] else demo
            last = next((dict(event) for event in reversed(self._closed_events)
                         if event["status"] == "completed"), None)
            return {
                "paired": self._token is not None,
                "pairing_open": time.monotonic() < self._pair_deadline,
                "online": time.monotonic() - self._last_seen < 12,
                "reminders": reminders,
                "demo": dict(demo) if demo else None,
                "event": dict(legacy) if legacy else None,
                "last_confirmation": last,
                "quiet": self._quiet,
                "desktop": dict(self._desktop),
            }

    def update_desktop(self, summary):
        with self._lock:
            self._desktop = dict(summary)

    @staticmethod
    def _live(event):
        return event is not None and event["status"] in ("scheduled", "pending", "confirming")

    @staticmethod
    def _new_event(kind, demo=False):
        return {"id": secrets.token_hex(16), "kind": kind, "status": "pending" if demo else "scheduled",
                "demo": demo, "due": demo, "muted": False}

    def _confirmation_remaining(self, kind, now):
        return max(0, math.ceil(self._confirm_after.get(kind, 0.) - now))

    def track_reminder(self, kind, enabled, due, remaining, deadline, quiet, confirm_after=0.):
        with self._lock:
            self._quiet = quiet
            self._confirm_after[kind] = confirm_after
            event = self._events.get(kind)
            previous = self._reminders.get(kind)
            if self._deadlines.get(kind) != deadline or (previous and previous["enabled"] != enabled):
                if self._live(event):
                    self._finish(event, None)
                self._events.pop(kind, None)
                event = None
            self._deadlines[kind] = deadline
            self._reminders[kind] = dict(enabled=enabled, due=due, remaining=remaining)
            if not self._live(event):
                event = self._events[kind] = self._new_event(kind)
            if enabled and due and not event["due"]:
                event["due"] = True
                event["muted"] = quiet
                if event["status"] == "scheduled":
                    event["status"] = "pending"

    def publish_demo(self, kind):
        with self._lock:
            if self._live(self._events.get("demo")):
                return False
            self._events["demo"] = self._new_event(kind, demo=True)
            return True

    def request_completion(self, event_id):
        with self._lock:
            for kind, event in self._events.items():
                if event["id"] == event_id:
                    if self._live(event):
                        if self._confirmation_remaining(kind, time.monotonic()):
                            return dict(event, status="cancelled")
                        event["status"] = "confirming"
                    return dict(event)
            for event in self._closed_events:
                if event["id"] == event_id:
                    return dict(event)
        return None

    def confirming(self, kind):
        with self._lock:
            event = self._events.get(kind)
            return bool(event and event["status"] == "confirming")

    def finish(self, kind, source, confirm_after=None):
        with self._lock:
            if confirm_after is not None:
                self._confirm_after[kind] = confirm_after
            event = self._events.get(kind)
            if self._live(event):
                self._finish(event, source)

    def _finish(self, event, source):
        event["status"] = "cancelled" if source is None else "completed"
        event["source"] = source
        self._closed_events.append(dict(event))


def _certificate(host):
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes
    from cryptography.hazmat.primitives.asymmetric import ec
    from cryptography.x509.oid import NameOID

    key = ec.generate_private_key(ec.SECP256R1())
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "SitWell")])
    now = datetime.now(timezone.utc)
    cert = (x509.CertificateBuilder().subject_name(name).issuer_name(name).public_key(key.public_key())
            .serial_number(x509.random_serial_number()).not_valid_before(now - timedelta(days=1))
            .not_valid_after(now + timedelta(days=30))
            .add_extension(x509.SubjectAlternativeName([x509.IPAddress(ipaddress.ip_address(host))]), critical=False)
            .sign(key, hashes.SHA256()))
    return cert, key, cert.fingerprint(hashes.SHA256()).hex()


class _TLSReader(io.RawIOBase):
    def __init__(self, stream):
        self.stream = stream

    def readable(self):
        return True

    def readinto(self, buffer):
        return self.stream.receive(buffer)


class _TLSStream:
    """Expose the socket methods HTTPServer needs, with bounded TLS I/O."""
    timeout = 3.0

    def __init__(self, context, socket):
        from OpenSSL import SSL

        self.ssl = SSL
        self.socket = socket
        socket.setblocking(False)
        self.connection = SSL.Connection(context, socket)
        self.connection.set_accept_state()

    def _perform(self, operation, *args):
        deadline = time.monotonic() + self.timeout
        while True:
            try:
                return operation(*args)
            except self.ssl.WantReadError:
                ready, _, _ = select.select([self.socket], [], [], max(0, deadline-time.monotonic()))
            except self.ssl.WantWriteError:
                _, ready, _ = select.select([], [self.socket], [], max(0, deadline-time.monotonic()))
            except self.ssl.Error as exc:
                raise OSError("TLS connection closed") from exc
            if not ready or time.monotonic() >= deadline:
                raise TimeoutError("TLS connection timed out")

    def receive(self, buffer):
        try:
            return self._perform(self.connection.recv_into, buffer)
        except OSError as exc:
            if isinstance(exc.__cause__, (self.ssl.ZeroReturnError, self.ssl.SysCallError)):
                return 0
            raise

    def makefile(self, mode, buffering=-1):
        return io.BufferedReader(_TLSReader(self))

    def sendall(self, data):
        view = memoryview(data)
        while view:
            sent = self._perform(self.connection.send, bytes(view))
            if sent <= 0:
                raise OSError("TLS connection closed")
            view = view[sent:]

    def shutdown(self, how):
        self.socket.shutdown(how)

    def close(self):
        self.socket.close()


class _Handler(BaseHTTPRequestHandler):
    def log_message(self, *_):
        pass

    def reply(self, status, value):
        raw = json.dumps(value, separators=(",", ":")).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(raw)

    def do_GET(self):
        if self.path != "/v1/state":
            self.reply(404, {})
        elif not self.server.link.authorize(self.headers.get("Authorization", "")):
            self.reply(401, {})
        else:
            self.reply(200, self.server.link.snapshot())

    def do_POST(self):
        if self.path not in ("/v1/pair", "/v1/complete"):
            self.reply(404, {})
            return
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if not 0 < length <= 1024:
                raise ValueError("Invalid length")
            data = json.loads(self.rfile.read(length))
            if not isinstance(data, dict):
                raise ValueError("Expected object")
        except (ValueError, UnicodeError):
            self.reply(400, {})
            return
        if self.path == "/v1/pair":
            code, client = data.get("code"), data.get("client")
            if not isinstance(code, str) or not code.isascii() or not isinstance(client, str) or len(client) != 36:
                self.reply(400, {})
                return
            token = self.server.link.pair(code, client)
            self.reply(200 if token else 403, {"token": token} if token else {})
        elif not self.server.link.authorize(self.headers.get("Authorization", "")):
            self.reply(401, {})
        else:
            event = self.server.link.request_completion(data.get("id"))
            self.reply(200 if event else 410, {"event": event})


class LinkServer(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, host, port=0):
        from OpenSSL import SSL

        self.link = PhoneLink()
        cert, key, fingerprint = _certificate(host)
        try:
            self.context = SSL.Context(SSL.TLS_SERVER_METHOD)
            self.context.set_min_proto_version(SSL.TLS1_2_VERSION)
            self.context.use_certificate(cert)
            self.context.use_privatekey(key)
            self.context.check_privatekey()
        except SSL.Error as exc:
            raise OSError("无法初始化配对加密") from exc
        super().__init__((host, port), _Handler)
        self.pairing_text = "sitwell://pair?" + urlencode(dict(v=1, host=host, port=self.server_port,
                                                              pin=fingerprint, code=self.link._pair_code))
        self._thread = Thread(target=self.serve_forever, kwargs={"poll_interval": .1}, daemon=True)
        self._thread.start()

    def get_request(self):
        socket, address = super().get_request()
        try:
            return _TLSStream(self.context, socket), address
        except Exception:
            socket.close()
            raise

    def close(self):
        self.shutdown()
        self.server_close()
