from __future__ import annotations

import uuid
from collections.abc import Iterator
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from sitwell_server.config import Settings
from sitwell_server.main import create_app
from sitwell_server.models import Base

API = "/api/v1"
START = datetime(2026, 12, 13, 4, 0, tzinfo=UTC)  # 12:00 in Asia/Shanghai


class Clock:
    """Controllable app clock (JWTs still use wall-clock time)."""

    def __init__(self, now: datetime = START) -> None:
        self.now = now

    def __call__(self) -> datetime:
        return self.now

    def advance(self, **kwargs: float) -> None:
        self.now += timedelta(**kwargs)


def iso(dt: datetime) -> str:
    return dt.isoformat().replace("+00:00", "Z")


def parse(value: str) -> datetime:
    return datetime.fromisoformat(value)


@dataclass
class Account:
    client: TestClient
    email: str
    tokens: dict[str, Any]
    extra: dict[str, Any] = field(default_factory=dict)

    @property
    def headers(self) -> dict[str, str]:
        return {"Authorization": f"Bearer {self.tokens['access_token']}"}

    def get(self, path: str, **kw: Any) -> Any:
        return self.client.get(API + path, headers=self.headers, **kw)

    def post(self, path: str, json: Any = None, **kw: Any) -> Any:
        return self.client.post(API + path, json=json, headers=self.headers, **kw)

    def put(self, path: str, json: Any = None, **kw: Any) -> Any:
        return self.client.put(API + path, json=json, headers=self.headers, **kw)

    def patch(self, path: str, json: Any = None, **kw: Any) -> Any:
        return self.client.patch(API + path, json=json, headers=self.headers, **kw)

    def delete(self, path: str, **kw: Any) -> Any:
        return self.client.delete(API + path, headers=self.headers, **kw)


def device(kind: str = "desktop", name: str | None = None) -> dict[str, str]:
    return {"name": name or f"{kind}-1", "kind": kind, "platform": "linux" if kind == "desktop" else "android"}


@pytest.fixture
def clock() -> Clock:
    return Clock()


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    return Settings(
        env="dev",
        database_url=f"sqlite:///{tmp_path / 'test.db'}",
        public_base_url="http://192.168.1.10:8000/",
        max_body_bytes=64 * 1024,
    )


@pytest.fixture
def client(settings: Settings, clock: Clock) -> Iterator[TestClient]:
    app = create_app(settings, clock=clock)
    Base.metadata.create_all(app.state.engine)
    with TestClient(app) as c:
        yield c
    app.state.engine.dispose()


@pytest.fixture
def register(client: TestClient):
    def _register(email: str | None = None, kind: str = "desktop", tz: str = "Asia/Shanghai", **extra: Any) -> Account:
        email = email or f"u{uuid.uuid4().hex[:8]}@example.com"
        r = client.post(
            API + "/auth/register",
            json={"email": email, "password": "correct-horse", "timezone": tz, "device": device(kind)},
        )
        assert r.status_code == 201, r.text
        return Account(client, email, r.json())

    return _register


@pytest.fixture
def login(client: TestClient):
    def _login(email: str, kind: str = "mobile", password: str = "correct-horse") -> Account:
        r = client.post(API + "/auth/login", json={"email": email, "password": password, "device": device(kind)})
        assert r.status_code == 200, r.text
        return Account(client, email, r.json())

    return _login
