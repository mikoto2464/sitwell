"""Offline-first cloud sync engine (Qt-free).

Threading model
---------------
* ``tick(now)`` runs on the GUI thread (from the main window's 100 ms scheduler).
  It only reads/writes the local SQLite store, builds request payloads and hands
  closures to ONE background worker thread. It never waits for the network.
* The worker thread only talks HTTP through ``SitWellClient``; it never touches
  SQLite or the reminder model.
* Finished jobs are queued and applied by the next ``tick`` on the GUI thread
  (mark rows synced, mirror reminders, update status). Results of a previous
  account (sign-out, re-login) are dropped via an ``epoch`` counter.

See ``docs/desktop/sync.md`` for the outbox schema and conflict rules.
"""
from __future__ import annotations

import logging
import os
import platform
import queue
import socket
import sys
import time
from collections.abc import Callable
from concurrent.futures import Future, ThreadPoolExecutor
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import httpx
from pydantic import ValidationError

from sitwell_desktop.cloud.client import (
    ApiError,
    AuthError,
    CloudError,
    OfflineError,
    SitWellClient,
    normalize_server_url,
)
from sitwell_desktop.cloud.credentials import Credentials, CredentialStore
from sitwell_desktop.cloud.outbox import build_batch, confirm_in, review_in
from sitwell_desktop.wellbeing import REMINDER_KINDS, HealthReminders
from sitwell_protocol import (
    DailyReviewIn,
    DesktopStatusIn,
    DeviceInfo,
    DeviceKind,
    LoginIn,
    RegisterIn,
    ReminderPatch,
    ReminderState,
    StateOut,
    TokenPair,
)

log = logging.getLogger(__name__)

SIGNED_OUT, ONLINE, OFFLINE = "signed_out", "online", "offline"
PENDING_KEY = "cloud_pending"          # settings key: queued clear/review/reminder patches
REVIEW_MARKER_KEY = "cloud_review_uploaded"


@dataclass(frozen=True)
class SyncStatus:
    state: str = SIGNED_OUT
    email: str = ""
    server_url: str = ""
    pending: int = 0
    last_sync_at: datetime | None = None   # Local wall time of the last successful exchange.
    last_error: str = ""

    @property
    def signed_in(self) -> bool:
        return self.state != SIGNED_OUT

    def last_sync_text(self) -> str:
        return self.last_sync_at.astimezone().strftime("%H:%M:%S") if self.last_sync_at else "尚未同步"

    def summary(self) -> str:
        """Short Chinese text for the home card."""
        if self.state == SIGNED_OUT:
            return "未登录 · 数据仅保存在本机" + (f"\n{self.last_error}" if self.last_error else "")
        head = "已同步" if self.state == ONLINE and not self.pending else "在线" if self.state == ONLINE else "离线"
        tail = f"待上传 {self.pending} 条" if self.pending else f"上次同步 {self.last_sync_text()}"
        return f"{self.email}\n{head} · {tail}"


def device_info() -> DeviceInfo:
    name = (os.environ.get("COMPUTERNAME") or socket.gethostname() or "SitWell-PC").strip()[:80] or "SitWell-PC"
    plat = {"win32": "windows", "darwin": "macos"}.get(sys.platform, sys.platform)[:40]
    return DeviceInfo(name=name, kind=DeviceKind.desktop, platform=plat or platform.system().lower()[:40])


def local_timezone() -> str:
    """Best-effort IANA name of the local zone (calendar days on the server); defaults to Asia/Shanghai."""
    name = os.environ.get("TZ", "").lstrip(":")
    if "/" not in name:
        try:
            target = os.path.realpath("/etc/localtime")
            name = target.split("/zoneinfo/", 1)[1] if "/zoneinfo/" in target else ""
        except OSError:
            name = ""
    if not name:
        offset = datetime.now().astimezone().utcoffset()
        name = "Asia/Shanghai" if offset is None or offset.total_seconds() == 8 * 3600 else ""
    try:
        from zoneinfo import ZoneInfo
        ZoneInfo(name)
        return name
    except Exception:
        return "Asia/Shanghai"


def _message(error: BaseException) -> str:
    if isinstance(error, CloudError):
        return error.message
    if isinstance(error, ValidationError):
        fields = {str(item["loc"][0]) for item in error.errors() if item.get("loc")}
        if "email" in fields:
            return "邮箱格式不正确。"
        if "password" in fields:
            return "密码至少 8 位。"
        return "填写的内容不符合要求。"
    if isinstance(error, ValueError):
        return str(error)
    return f"同步出错：{error}"


@dataclass
class _Result:
    name: str
    epoch: int
    future: Future
    on_ok: Callable[[Any], None] | None
    on_error: Callable[[BaseException], None] | None
    background: bool


@dataclass
class _ReminderOps:
    patch: dict[str, Any] | None = None   # ReminderPatch fields, persisted until acknowledged
    snooze_at: float | None = None        # monotonic time of a local snooze (not persisted)
    serial: int = 0


class SyncEngine:
    """Cloud sync for one desktop. All public methods must be called on the GUI thread.

    ``http_factory`` returns the ``httpx.Client`` for a new account session (tests
    inject a FastAPI ``TestClient``). ``on_status(SyncStatus)`` and ``on_health()``
    are invoked from ``tick`` / public methods, i.e. on the GUI thread.
    """

    HEARTBEAT_SECONDS = 10.
    STATE_SECONDS = 10.
    PUSH_SECONDS = 10.
    BACKOFF_SECONDS = (5., 10., 30., 60., 120., 300.)
    SNOOZE_SECONDS = 300

    def __init__(self, store: Any, root: Path, *, health: HealthReminders | None = None,
                 desktop_status: Callable[[], DesktopStatusIn] | None = None,
                 active_session: Callable[[], int | None] | None = None,
                 http_factory: Callable[[], httpx.Client] | None = None,
                 clock: Callable[[], float] = time.monotonic, wall: Callable[[], float] = time.time,
                 on_status: Callable[[SyncStatus], None] | None = None,
                 on_health: Callable[[], None] | None = None):
        self.store = store
        self.root = Path(root)
        self.health = health
        self.desktop_status = desktop_status
        self.active_session = active_session or (lambda: None)
        self.http_factory = http_factory
        self.clock = clock
        self.wall = wall
        self.on_status = on_status
        self.on_health = on_health
        self._results: queue.SimpleQueue[_Result] = queue.SimpleQueue()
        self._executor: ThreadPoolExecutor | None = None
        self.credentials = CredentialStore(self.root)
        self.client: SitWellClient | None = None
        self._epoch = 0
        self._inflight: set[str] = set()
        self._due: dict[str, float] = {}
        self._offline = False
        self._backoff = 0
        self._retry_at = 0.
        self._last_error = ""
        self._last_sync: datetime | None = None
        self._skew = 0.                      # server clock - local clock, seconds
        self._gen = dict.fromkeys(REMINDER_KINDS, 0)
        self._ops = {kind: _ReminderOps() for kind in REMINDER_KINDS}
        self._resynced = False
        self._status = SyncStatus()
        self._status_at = -1e9
        self._stopped = False
        pending = self.store.load_settings().get(PENDING_KEY)
        self._pending: dict[str, Any] = pending if isinstance(pending, dict) else {}
        for kind, patch in (self._pending.get("patch") or {}).items():
            if kind in self._ops and isinstance(patch, dict):
                self._ops[kind].patch = patch
        current = self.credentials.current
        if current.signed_in:
            try:
                self.client = self._new_client(current.server_url, current)
            except ValueError:
                self.credentials.clear()
        self._refresh_status(force=True)

    # -- plumbing ----------------------------------------------------------------------
    @property
    def status(self) -> SyncStatus:
        return self._status

    @property
    def signed_in(self) -> bool:
        return self.client is not None

    def _new_client(self, url: str, credentials: Credentials | None = None) -> SitWellClient:
        http = self.http_factory() if self.http_factory is not None else None
        creds = credentials or Credentials()
        return SitWellClient(url, access_token=creds.access_token, refresh_token=creds.refresh_token,
                             on_tokens=self._rotated, http=http)

    def _rotated(self, pair: TokenPair) -> None:
        """Worker thread: persist a rotated token pair at once (the old refresh token is dead)."""
        self.credentials.rotate(str(pair.device_id), pair.access_token, pair.refresh_token)

    def _pool(self) -> ThreadPoolExecutor:
        if self._executor is None:
            self._executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="sitwell-sync")
        return self._executor

    def _submit(self, name: str, job: Callable[[], Any], on_ok: Callable[[Any], None] | None = None,
                on_error: Callable[[BaseException], None] | None = None, background: bool = True) -> None:
        if self._stopped:
            return
        self._inflight.add(name)
        future = self._pool().submit(job)
        result = _Result(name, self._epoch, future, on_ok, on_error, background)
        future.add_done_callback(lambda _f: self._results.put(result))

    def _save_pending(self) -> None:
        self._pending["patch"] = {kind: ops.patch for kind, ops in self._ops.items() if ops.patch}
        self.store.save_settings({PENDING_KEY: self._pending})

    def _drain(self, now: float) -> bool:
        handled = False
        while True:
            try:
                item: _Result = self._results.get_nowait()
            except queue.Empty:
                return handled
            handled = True
            self._inflight.discard(item.name)
            if item.epoch != self._epoch:
                continue  # Belongs to a previous account session.
            try:
                value = item.future.result()
            except BaseException as error:  # noqa: BLE001 - every job failure is routed below
                self._failed(item, error, now)
                continue
            if item.background:
                self._succeeded()
            if item.on_ok is not None:
                try:
                    item.on_ok(value)
                except Exception:
                    log.exception("Applying sync result %r failed", item.name)

    def _succeeded(self) -> None:
        self._offline = False
        self._backoff = 0
        self._retry_at = 0.
        self._last_error = ""
        self._last_sync = datetime.now(UTC)

    def _failed(self, item: _Result, error: BaseException, now: float) -> None:
        if item.background:
            if isinstance(error, AuthError):
                self._lose_session(error.message)
            elif isinstance(error, OfflineError):
                self._went_offline(error, now)
            elif item.on_error is None:
                log.warning("Sync job %r failed: %s", item.name, error)
        if item.on_error is not None:
            try:
                item.on_error(error)
            except Exception:
                log.exception("Sync error handler %r failed", item.name)

    def _went_offline(self, error: CloudError, now: float) -> None:
        delay = self.BACKOFF_SECONDS[min(self._backoff, len(self.BACKOFF_SECONDS) - 1)]
        self._backoff += 1
        self._offline = True
        self._retry_at = now + delay
        self._last_error = error.message
        log.info("Cloud offline (%s); retrying in %.0f s", error.detail or error.message, delay)

    def _lose_session(self, message: str) -> None:
        log.warning("Cloud session ended: %s", message)
        self._drop_account()
        self._last_error = message

    def _drop_account(self) -> SitWellClient | None:
        client, self.client = self.client, None
        self._epoch += 1
        self._inflight.clear()
        self._offline = False
        self._backoff = 0
        self._retry_at = 0.
        self._due.clear()
        for ops in self._ops.values():
            ops.patch, ops.snooze_at = None, None
        self._pending = {}
        self._save_pending()
        self.credentials.clear()
        return client

    def _refresh_status(self, force: bool = False, now: float | None = None) -> None:
        now = self.clock() if now is None else now
        if not force and now - self._status_at < 1.:
            return
        self._status_at = now
        creds = self.credentials.current
        if self.client is None:
            status = SyncStatus(SIGNED_OUT, server_url=creds.server_url, last_error=self._last_error)
        else:
            try:
                pending = int(self.store.pending_sync_count())
            except Exception:
                pending = 0
            status = SyncStatus(OFFLINE if self._offline else ONLINE, creds.email, creds.server_url, pending,
                                self._last_sync, self._last_error)
        if status != self._status:
            self._status = status
            if self.on_status is not None:
                self.on_status(status)

    def _health_changed(self) -> None:
        if self.on_health is not None:
            self.on_health()

    # -- account (user actions) ----------------------------------------------------------
    def sign_in(self, server_url: str, email: str, password: str,
                on_done: Callable[[bool, str], None], *, register: bool = False, display_name: str = "") -> None:
        """Log in (or register) in the background; ``on_done(ok, message)`` runs on the GUI thread."""
        if "account" in self._inflight:
            on_done(False, "正在处理上一次请求，请稍候。")
            return
        try:
            url = normalize_server_url(server_url)
            device = device_info()
            if register:
                body: Any = RegisterIn(email=email.strip(), password=password, display_name=display_name.strip()[:40],
                                       timezone=local_timezone(), device=device)
            else:
                body = LoginIn(email=email.strip(), password=password, device=device)
            client = self._new_client(url)
        except (ValueError, ValidationError) as error:
            on_done(False, _message(error))
            return
        self.credentials.update(server_url=url)

        def job() -> TokenPair:
            return client.register(body) if register else client.login(body)

        def ok(pair: TokenPair) -> None:
            old = self._drop_account() if self.client is not None else None
            if old is not None:
                old.close()
            self.credentials.save(Credentials(
                server_url=url, access_token=pair.access_token, refresh_token=pair.refresh_token,
                device_id=str(pair.device_id), user_id=str(pair.user.id), email=pair.user.email,
                display_name=pair.user.display_name))
            self.client = client
            self._epoch += 1
            self._last_error = ""
            self._last_sync = datetime.now(UTC)
            self._resynced = False
            if register and self.health is not None:
                # A new account adopts this computer's reminder settings; existing accounts win.
                for kind, reminder in self.health.reminders.items():
                    self._ops[kind].patch = {"enabled": reminder.enabled, "interval_minutes": reminder.minutes}
                self._save_pending()
            self._refresh_status(force=True)
            on_done(True, "已注册并登录。" if register else "已登录。")

        def failed(error: BaseException) -> None:
            client.close()
            on_done(False, _message(error))

        self._submit("account", job, ok, failed, background=False)

    def sign_out(self) -> None:
        """Forget the account locally at once; revoke the device on the server best-effort."""
        client = self._drop_account()
        self._last_error = ""
        if client is not None:
            def job() -> None:
                try:
                    client.logout()
                finally:
                    client.close()
            self._submit("logout", job, background=False, on_error=lambda e: log.info("Logout: %s", e))
        self._refresh_status(force=True)

    def request(self, name: str, call: Callable[[SitWellClient], Any],
                on_done: Callable[[Any, str], None]) -> bool:
        """Run a signed-in API call for the UI; ``on_done(result, error_message)`` on the GUI thread."""
        client = self.client
        if client is None:
            on_done(None, "请先登录。")
            return False
        if name in self._inflight:
            return False
        self._submit(name, lambda: call(client), lambda value: on_done(value, ""),
                     lambda error: on_done(None, _message(error)))
        return True

    # -- local events (GUI thread) -------------------------------------------------------
    def nudge(self) -> None:
        """Push the outbox and confirmations at the next tick (new local data)."""
        self._due["push"] = 0.
        self._due["confirm"] = 0.

    def local_confirmed(self, kind: str) -> None:
        """A local confirmation row was written (``Store.confirm_health``); it is queued already."""
        self._gen[kind] = self._gen.get(kind, 0) + 1
        self._due["confirm"] = 0.

    def local_snoozed(self, kind: str) -> None:
        self._gen[kind] = self._gen.get(kind, 0) + 1
        if self.client is not None:
            self._ops[kind].snooze_at = self.clock()
            self._ops[kind].serial += 1
            self._due["ops"] = 0.

    def local_configured(self, kind: str, minutes: int, enabled: bool) -> None:
        self._gen[kind] = self._gen.get(kind, 0) + 1
        if self.client is not None:
            self._ops[kind].patch = {"enabled": bool(enabled), "interval_minutes": int(minutes)}
            self._ops[kind].serial += 1
            self._save_pending()
            self._due["ops"] = 0.

    def review_ready(self, snapshot: dict[str, str]) -> None:
        """Queue today's generated review for upload (once per generation)."""
        if self.client is None or not snapshot:
            return
        converted = review_in(snapshot)
        if converted is None:
            return
        day, body = converted
        marker = f"{day}|{snapshot.get('generated_at', '')}"
        if self.store.load_settings().get(REVIEW_MARKER_KEY) == marker:
            return
        if (self._pending.get("review") or {}).get("marker") == marker:
            return
        self._pending["review"] = {"day": day, "marker": marker, "body": body.model_dump(mode="json")}
        self._save_pending()
        self._due["review"] = 0.

    def history_cleared(self) -> None:
        """Local history was wiped; when signed in, wipe the account's cloud history too."""
        if self.client is None:
            return
        self._pending.pop("review", None)
        self._pending["clear_history"] = True
        self._save_pending()
        self._due["clear"] = 0.

    def stop(self) -> None:
        self._stopped = True
        self._epoch += 1
        if self._executor is not None:
            self._executor.shutdown(wait=False, cancel_futures=True)
            self._executor = None

    # -- scheduler -----------------------------------------------------------------------
    def tick(self, now: float | None = None) -> None:
        """Cheap, non-blocking: apply finished jobs and schedule due ones."""
        now = self.clock() if now is None else now
        changed = self._drain(now)
        if self.client is not None and not self._stopped:
            if self._offline:
                # One probe at a time while offline; everything else waits for it.
                if now >= self._retry_at and not self._inflight - {"logout"}:
                    self._poll_state(now, probe=True)
            elif self._pending.get("clear_history"):
                self._clear_history(now)
            else:
                self._push_confirmations(now)
                self._push_reminder_ops(now)
                self._push_outbox(now)
                self._push_review(now)
                self._heartbeat(now)
                self._poll_state(now)
        self._refresh_status(force=changed, now=now)

    def _ready(self, name: str, now: float) -> bool:
        return name not in self._inflight and now >= self._due.get(name, 0.)

    def _clear_history(self, now: float) -> None:
        if not self._ready("clear", now):
            return
        client = self.client

        def ok(_: Any) -> None:
            self._pending.pop("clear_history", None)
            self._save_pending()
            self._due["state"] = 0.

        def failed(error: BaseException) -> None:
            if isinstance(error, ApiError) and not isinstance(error, AuthError):
                log.warning("Cloud history wipe rejected: %s", error)
                ok(None)

        self._submit("clear", client.delete_history, ok, failed)

    def _push_confirmations(self, now: float) -> None:
        if not self._ready("confirm", now):
            return
        rows = self.store.pending_confirmations()
        if not rows:
            self._due["confirm"] = now + self.PUSH_SECONDS
            return
        client = self.client
        items = [(row["id"], row["kind"], confirm_in(row)) for row in rows]
        gens = dict(self._gen)

        def job() -> list[tuple[int, str, Any]]:
            results = []
            for row_id, kind, body in items:
                try:
                    results.append((row_id, kind, client.confirm(kind, body)))
                except ApiError as error:
                    if isinstance(error, AuthError):
                        raise
                    results.append((row_id, kind, error))
            return results

        def ok(results: list[tuple[int, str, Any]]) -> None:
            latest: dict[str, ReminderState] = {}
            for row_id, kind, out in results:
                if isinstance(out, ApiError):
                    log.warning("Confirmation %s rejected: %s", row_id, out)
                    self.store.resolve_confirmation(row_id, "rejected")
                    continue
                self.store.resolve_confirmation(row_id, out.status.value)
                latest[kind] = out.reminder
            for kind, state in latest.items():
                if gens.get(kind) == self._gen.get(kind) and not self._kind_busy(kind):
                    self._mirror(state, self.clock())
            self._due["confirm"] = 0. if len(items) >= 50 else self.clock() + self.PUSH_SECONDS
            self._due["state"] = 0.

        self._submit("confirm", job, ok)

    def _kind_busy(self, kind: str) -> bool:
        """Local reminder changes for ``kind`` the server has not acknowledged yet."""
        ops = self._ops[kind]
        if ops.patch or ops.snooze_at is not None:
            return True
        return any(row["kind"] == kind for row in self.store.pending_confirmations())

    def _push_reminder_ops(self, now: float) -> None:
        if not self._ready("ops", now):
            return
        work = {kind: (ops.patch, ops.snooze_at, ops.serial) for kind, ops in self._ops.items()
                if ops.patch or ops.snooze_at is not None}
        if not work:
            self._due["ops"] = now + self.PUSH_SECONDS
            return
        client = self.client
        gens = dict(self._gen)

        def job() -> dict[str, ReminderState | ApiError]:
            out: dict[str, ReminderState | ApiError] = {}
            for kind, (patch, snooze_at, _serial) in work.items():
                try:
                    if patch:
                        out[kind] = client.patch_reminder(kind, ReminderPatch(**patch))
                    if snooze_at is not None and now - snooze_at < self.SNOOZE_SECONDS:
                        remaining = max(1, round((self.SNOOZE_SECONDS - (now - snooze_at)) / 60))
                        out[kind] = client.snooze(kind, min(60, remaining))
                except ApiError as error:
                    if isinstance(error, AuthError):
                        raise
                    out[kind] = error
            return out

        def ok(out: dict[str, ReminderState | ApiError]) -> None:
            for kind, (_patch, _snooze, serial) in work.items():
                ops = self._ops[kind]
                if ops.serial == serial:
                    ops.patch, ops.snooze_at = None, None
                result = out.get(kind)
                if isinstance(result, ApiError):
                    log.warning("Reminder change for %s rejected: %s", kind, result)
                elif result is not None and gens.get(kind) == self._gen.get(kind) and not self._kind_busy(kind):
                    self._mirror(result, self.clock())
            self._save_pending()

        self._submit("ops", job, ok)

    def _push_outbox(self, now: float) -> None:
        if not self._ready("push", now):
            return
        batch = build_batch(self.store, self.active_session())
        if batch.empty:
            self._due["push"] = now + self.PUSH_SECONDS
            return
        client = self.client

        def ok(_: Any) -> None:
            self.store.mark_synced(batch.sessions, batch.events, batch.feedback)
            more = self.store.outbox(1, 1, 1)
            self._due["push"] = 0. if any(more) and batch.size >= 200 else self.clock() + self.PUSH_SECONDS

        def failed(error: BaseException) -> None:
            if not isinstance(error, ApiError) or isinstance(error, AuthError):
                return
            if error.code in ("unknown_session", "unknown_event") and not self._resynced:
                # The server lost rows we consider synced (e.g. history wiped elsewhere): resend all.
                self._resynced = True
                self.store.reset_sync_marks()
                self._due["push"] = 0.
                return
            log.warning("Dropping rejected posture batch (%d rows): %s", batch.size, error)
            self.store.mark_synced(batch.sessions, batch.events, batch.feedback)

        self._submit("push", lambda: client.sync_posture(batch.batch), ok, failed)

    def _push_review(self, now: float) -> None:
        review = self._pending.get("review")
        if not review or not self._ready("review", now):
            return
        client = self.client
        try:
            body = DailyReviewIn.model_validate(review["body"])
        except (KeyError, ValidationError):
            self._pending.pop("review", None)
            self._save_pending()
            return

        def done(_: Any = None) -> None:
            if self._pending.get("review") is review:
                self._pending.pop("review", None)
                self._save_pending()
            self.store.save_settings({REVIEW_MARKER_KEY: review["marker"]})

        def failed(error: BaseException) -> None:
            if isinstance(error, ApiError) and not isinstance(error, AuthError):
                log.warning("Review upload rejected: %s", error)
                done()

        self._submit("review", lambda: client.put_review(review["day"], body), done, failed)

    def _heartbeat(self, now: float) -> None:
        if self.desktop_status is None or not self._ready("heartbeat", now):
            return
        try:
            body = self.desktop_status()
        except Exception:
            log.exception("Building the desktop status failed")
            self._due["heartbeat"] = now + self.HEARTBEAT_SECONDS
            return
        self._due["heartbeat"] = now + self.HEARTBEAT_SECONDS
        client = self.client
        self._submit("heartbeat", lambda: client.heartbeat(body))

    def _poll_state(self, now: float, probe: bool = False) -> None:
        if not probe and not self._ready("state", now):
            return
        if "state" in self._inflight:
            return
        self._due["state"] = now + self.STATE_SECONDS
        client = self.client
        gens = dict(self._gen)
        wall = self.wall

        def job() -> tuple[StateOut, float, float]:
            sent = wall()
            state = client.state()
            return state, sent, wall()

        def ok(result: tuple[StateOut, float, float]) -> None:
            state, sent, received = result
            self._skew = state.server_time.timestamp() - (sent + received) / 2
            self._apply_state(state, gens)
            if probe:
                self._due.clear()  # Back online: run every queued job now.
                self._due["state"] = self.clock() + self.STATE_SECONDS

        self._submit("state", job, ok)

    # -- reminders ---------------------------------------------------------------------
    def _mirror(self, state: ReminderState, now: float) -> None:
        if self.health is None:
            return
        server_now = self.wall() + self._skew

        def mono(moment: datetime | None) -> float | None:
            return None if moment is None else now + (moment.timestamp() - server_now)

        cooldown = mono(state.cooldown_until) or 0.
        if self.health.mirror(state.kind.value, state.interval_minutes, state.enabled, mono(state.next_due_at),
                              cooldown, now, self.wall()):
            self._health_changed()

    def _apply_state(self, state: StateOut, gens: dict[str, int]) -> None:
        now = self.clock()
        for reminder in state.reminders:
            kind = reminder.kind.value
            if kind in self._gen and gens.get(kind) == self._gen[kind] and not self._kind_busy(kind):
                self._mirror(reminder, now)
        if self.health is not None and state.today.day.isoformat() == self.health.today:
            pending = self.store.pending_confirmation_counts(self.health.today)
            counts = {"water": state.today.water_confirmations + pending.get("water", 0),
                      "move": state.today.move_confirmations + pending.get("move", 0)}
            if self.health.set_counts(counts):
                self._health_changed()
