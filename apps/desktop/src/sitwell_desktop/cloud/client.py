"""Typed, synchronous HTTP client for the SitWell cloud API (``docs/api.md``).

Blocking by design: it is only ever called from the sync worker thread
(``cloud.sync.SyncEngine``), never from the Qt GUI thread.
"""
from __future__ import annotations

import logging
import threading
from collections.abc import Callable
from datetime import date
from typing import Any, TypeVar
from urllib.parse import urlsplit, urlunsplit
from uuid import UUID

import httpx
from pydantic import BaseModel, TypeAdapter, ValidationError

from sitwell_desktop import __version__
from sitwell_protocol import (
    API_PREFIX,
    BatchOut,
    ConfirmIn,
    ConfirmOut,
    DailyReviewIn,
    DailyReviewOut,
    DesktopStatusIn,
    EventOut,
    LinkCodeOut,
    LoginIn,
    MeOut,
    NotificationOut,
    PostureBatchIn,
    RefreshIn,
    RegisterIn,
    ReminderKind,
    ReminderPatch,
    ReminderState,
    SessionOut,
    SnoozeIn,
    StateOut,
    TestNotificationIn,
    TodaySummary,
    TokenPair,
)

log = logging.getLogger(__name__)
M = TypeVar("M", bound=BaseModel)
DEFAULT_SERVER = "http://127.0.0.1:8000"
TIMEOUT = httpx.Timeout(10.0, connect=5.0)
#: 401 codes that a token refresh can fix. ``device_revoked`` cannot.
_REFRESHABLE = {"token_expired", "invalid_token", "not_authenticated"}


class CloudError(Exception):
    """Base class; ``message`` is safe to show (Chinese)."""

    def __init__(self, message: str, *, status: int = 0, code: str = "", detail: str = ""):
        super().__init__(message)
        self.message = message
        self.status = status
        self.code = code
        self.detail = detail


class OfflineError(CloudError):
    """Server unreachable, timed out or answered 5xx: retry later, keep data queued."""


class ApiError(CloudError):
    """The server rejected the request (4xx) with ``{"detail", "code"}``."""


class AuthError(ApiError):
    """Credentials are no longer valid (refresh rejected / device removed): sign in again."""


_MESSAGES = {
    "invalid_credentials": "邮箱或密码不正确。",
    "email_taken": "这个邮箱已经注册，请直接登录。",
    "rate_limited": "尝试次数过多，请稍后再试。",
    "device_revoked": "这台电脑已被移出账号，请重新登录。",
    "token_reused": "登录状态异常，已退出，请重新登录。",
    "invalid_token": "登录已失效，请重新登录。",
    "token_expired": "登录已过期，请重新登录。",
    "validation_error": "填写的内容不符合要求。",
    "invalid_timezone": "时区设置无效。",
}


def normalize_server_url(text: str) -> str:
    """``" 192.168.1.5:8000/api/v1/ "`` -> ``"http://192.168.1.5:8000"``. Raises ValueError."""
    raw = (text or "").strip()
    if not raw:
        raise ValueError("请填写服务器地址。")
    if "://" not in raw:
        raw = "http://" + raw
    parts = urlsplit(raw)
    if parts.scheme.lower() not in ("http", "https") or not parts.hostname:
        raise ValueError("服务器地址应形如 http://192.168.1.5:8000")
    try:
        parts.port  # noqa: B018 - validates the port number
    except ValueError as exc:
        raise ValueError("服务器端口无效。") from exc
    path = parts.path.rstrip("/")
    if path.endswith(API_PREFIX):
        path = path[: -len(API_PREFIX)]
    return urlunsplit((parts.scheme.lower(), parts.netloc, path.rstrip("/"), "", ""))


class SitWellClient:
    """One account session against one server.

    ``on_tokens(pair)`` is called after every login/register/refresh so the caller
    can persist the rotated refresh token immediately (the old one is dead).
    ``http`` may be any ``httpx.Client`` (tests pass ``fastapi.testclient.TestClient``).
    """

    def __init__(self, base_url: str, *, access_token: str = "", refresh_token: str = "",
                 on_tokens: Callable[[TokenPair], None] | None = None,
                 http: httpx.Client | None = None, timeout: httpx.Timeout = TIMEOUT):
        self.base_url = normalize_server_url(base_url)
        self.access_token = access_token
        self.refresh_token = refresh_token
        self.on_tokens = on_tokens
        self._owns_http = http is None
        self.http = http if http is not None else httpx.Client(
            timeout=timeout, headers={"User-Agent": f"SitWell-Desktop/{__version__}"}, trust_env=False)
        self._lock = threading.RLock()

    def close(self) -> None:
        if self._owns_http:
            self.http.close()

    @property
    def signed_in(self) -> bool:
        return bool(self.refresh_token)

    # -- transport ---------------------------------------------------------------------
    def _url(self, path: str) -> str:
        return f"{self.base_url}{API_PREFIX}{path}"

    def _send(self, method: str, path: str, body: Any, params: dict | None, auth: bool) -> httpx.Response:
        headers = {"Authorization": f"Bearer {self.access_token}"} if auth else {}
        try:
            return self.http.request(method, self._url(path), json=body, params=params, headers=headers)
        except httpx.TimeoutException as exc:
            raise OfflineError("连接服务器超时。", detail=str(exc)) from exc
        except httpx.HTTPError as exc:
            raise OfflineError("无法连接服务器。", detail=str(exc)) from exc

    @staticmethod
    def _error(response: httpx.Response) -> CloudError:
        try:
            payload = response.json()
            code, detail = str(payload.get("code", "")), str(payload.get("detail", ""))
        except (ValueError, AttributeError):
            code, detail = "", response.text[:200]
        status = response.status_code
        if status >= 500 or status in (408, 502, 503, 504):
            return OfflineError(f"服务器暂时不可用（{status}）。", status=status, code=code, detail=detail)
        message = _MESSAGES.get(code) or f"请求被服务器拒绝（{status} {code or detail}）。"
        cls = AuthError if status == 401 else ApiError
        return cls(message, status=status, code=code, detail=detail)

    def request(self, method: str, path: str, body: BaseModel | dict | None = None, *,
                params: dict | None = None, auth: bool = True) -> httpx.Response:
        payload = body.model_dump(mode="json") if isinstance(body, BaseModel) else body
        with self._lock:
            if auth and not self.access_token and self.refresh_token:
                self.refresh()
            response = self._send(method, path, payload, params, auth)
            if auth and response.status_code == 401 and self.refresh_token:
                code = self._error(response).code
                if code in _REFRESHABLE:
                    self.refresh()  # Raises AuthError when the refresh token is rejected.
                    response = self._send(method, path, payload, params, auth)
            if response.status_code >= 400:
                raise self._error(response)
            return response

    def _json(self, model: type[M], response: httpx.Response) -> M:
        try:
            return model.model_validate(response.json())
        except (ValueError, ValidationError) as exc:
            raise ApiError("服务器返回了无法识别的数据。", status=response.status_code, detail=str(exc)) from exc

    def _list(self, model: type[M], response: httpx.Response) -> list[M]:
        try:
            return TypeAdapter(list[model]).validate_python(response.json())
        except (ValueError, ValidationError) as exc:
            raise ApiError("服务器返回了无法识别的数据。", status=response.status_code, detail=str(exc)) from exc

    def _adopt(self, pair: TokenPair) -> TokenPair:
        self.access_token, self.refresh_token = pair.access_token, pair.refresh_token
        if self.on_tokens is not None:
            self.on_tokens(pair)
        return pair

    # -- auth --------------------------------------------------------------------------
    def health(self) -> dict:
        return self.request("GET", "/health", auth=False).json()

    def register(self, body: RegisterIn) -> TokenPair:
        return self._adopt(self._json(TokenPair, self.request("POST", "/auth/register", body, auth=False)))

    def login(self, body: LoginIn) -> TokenPair:
        return self._adopt(self._json(TokenPair, self.request("POST", "/auth/login", body, auth=False)))

    def refresh(self) -> TokenPair:
        """Rotate the refresh token. A 401 here means the session is over (``AuthError``)."""
        with self._lock:
            if not self.refresh_token:
                raise AuthError("尚未登录。", status=401, code="not_authenticated")
            response = self._send("POST", "/auth/refresh", RefreshIn(refresh_token=self.refresh_token)
                                  .model_dump(mode="json"), None, False)
            if response.status_code >= 400:
                error = self._error(response)
                if isinstance(error, ApiError) and not isinstance(error, AuthError):
                    error = AuthError(error.message, status=error.status, code=error.code, detail=error.detail)
                raise error
            return self._adopt(self._json(TokenPair, response))

    def logout(self) -> None:
        """Revoke this device on the server (idempotent). Local tokens are dropped either way."""
        token, self.refresh_token, self.access_token = self.refresh_token, "", ""
        if token:
            self.request("POST", "/auth/logout", RefreshIn(refresh_token=token), auth=False)

    def create_link_code(self) -> LinkCodeOut:
        return self._json(LinkCodeOut, self.request("POST", "/auth/link-codes"))

    def me(self) -> MeOut:
        return self._json(MeOut, self.request("GET", "/me"))

    def delete_device(self, device_id: UUID | str) -> None:
        self.request("DELETE", f"/devices/{device_id}")

    # -- reminders ---------------------------------------------------------------------
    def reminders(self) -> list[ReminderState]:
        return self._list(ReminderState, self.request("GET", "/reminders"))

    def patch_reminder(self, kind: ReminderKind | str, body: ReminderPatch) -> ReminderState:
        return self._json(ReminderState, self.request("PATCH", f"/reminders/{ReminderKind(kind).value}", body))

    def confirm(self, kind: ReminderKind | str, body: ConfirmIn) -> ConfirmOut:
        return self._json(ConfirmOut, self.request("POST", f"/reminders/{ReminderKind(kind).value}/confirm", body))

    def snooze(self, kind: ReminderKind | str, minutes: int = 5) -> ReminderState:
        return self._json(ReminderState, self.request("POST", f"/reminders/{ReminderKind(kind).value}/snooze",
                                                      SnoozeIn(minutes=minutes)))

    # -- desktop status / notifications --------------------------------------------------
    def heartbeat(self, body: DesktopStatusIn) -> None:
        self.request("PUT", "/devices/me/status", body)

    def test_notification(self, kind: ReminderKind | str) -> NotificationOut:
        return self._json(NotificationOut, self.request("POST", "/notifications/test",
                                                        TestNotificationIn(kind=ReminderKind(kind))))

    def state(self) -> StateOut:
        return self._json(StateOut, self.request("GET", "/state"))

    # -- posture -----------------------------------------------------------------------
    def sync_posture(self, batch: PostureBatchIn) -> BatchOut:
        return self._json(BatchOut, self.request("POST", "/sync/posture", batch))

    def sessions(self, source: str | None = None, limit: int = 50) -> list[SessionOut]:
        params: dict[str, Any] = {"limit": limit}
        if source:
            params["source"] = source
        return self._list(SessionOut, self.request("GET", "/sessions", params=params))

    def events(self, session_id: UUID | str) -> list[EventOut]:
        return self._list(EventOut, self.request("GET", f"/sessions/{session_id}/events"))

    def today(self) -> TodaySummary:
        return self._json(TodaySummary, self.request("GET", "/summary/today"))

    def delete_history(self) -> None:
        self.request("DELETE", "/history")

    # -- reviews -----------------------------------------------------------------------
    def put_review(self, day: date | str, body: DailyReviewIn) -> DailyReviewOut:
        return self._json(DailyReviewOut, self.request("PUT", f"/reviews/{day}", body))
