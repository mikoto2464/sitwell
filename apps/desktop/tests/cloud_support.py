"""Shared helpers: the real SitWell server app in-process (temp SQLite) + a desktop sync engine."""
from __future__ import annotations

import time
from collections.abc import Callable
from datetime import UTC, datetime, timedelta

from fastapi.testclient import TestClient

from sitwell_desktop.cloud.client import SitWellClient
from sitwell_desktop.cloud.sync import SyncEngine
from sitwell_protocol import DeviceInfo, DeviceKind, LoginIn
from sitwell_server.config import Settings
from sitwell_server.main import create_app
from sitwell_server.models import Base

SERVER = "http://127.0.0.1:8000"
PASSWORD = "correct-horse"


class Server:
    def __init__(self, tmp_path):
        settings = Settings(env="dev", database_url=f"sqlite:///{tmp_path / 'server.db'}",
                            public_base_url="http://192.168.1.10:8000")
        self.offset = timedelta(0)  # Server clock = real time + offset (JWTs keep wall time).
        self.app = create_app(settings, clock=lambda: datetime.now(UTC) + self.offset)
        Base.metadata.create_all(self.app.state.engine)
        self.http = TestClient(self.app)
        self.down = False

    def factory(self):
        return FlakyClient(self)

    def close(self):
        self.http.close()
        self.app.state.engine.dispose()

    def phone(self, email: str) -> SitWellClient:
        client = SitWellClient(SERVER, http=self.http)
        client.login(LoginIn(email=email, password=PASSWORD,
                             device=DeviceInfo(name="phone", kind=DeviceKind.mobile, platform="android")))
        return client


class FlakyClient:
    """httpx-compatible facade over the TestClient that can simulate a dead network."""

    def __init__(self, server: Server):
        self.server = server

    def request(self, *args, **kwargs):
        import httpx
        if self.server.down:
            raise httpx.ConnectError("simulated outage")
        return self.server.http.request(*args, **kwargs)

    def close(self):
        pass


def pump(engine: SyncEngine, until: Callable[[], bool], timeout: float = 8.) -> None:
    """Tick the engine (as the GUI timer would) until ``until()`` holds."""
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        engine.tick()
        if until():
            return
        time.sleep(0.01)
    raise AssertionError("condition not reached in time")


def settle(engine: SyncEngine, rounds: int = 3) -> None:
    """Run every due job to completion a few times (forces timers due)."""
    for _ in range(rounds):
        engine._due.clear()
        engine.tick()
        pump(engine, lambda: not engine._inflight)
