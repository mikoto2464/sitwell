"""Signed-in account persisted in the data directory (``cloud.json``, mode 0600).

The file holds the server URL, the token pair, device/user ids and the email.
On sign-out or a rejected refresh only the server URL is kept (to prefill the form).
Thread-safe: the sync worker persists rotated refresh tokens.
"""
from __future__ import annotations

import json
import logging
import os
import tempfile
import threading
from dataclasses import asdict, dataclass, replace
from pathlib import Path

from sitwell_desktop.cloud.client import DEFAULT_SERVER

log = logging.getLogger(__name__)
FILE_NAME = "cloud.json"


@dataclass(frozen=True)
class Credentials:
    server_url: str = DEFAULT_SERVER
    access_token: str = ""
    refresh_token: str = ""
    device_id: str = ""
    user_id: str = ""
    email: str = ""
    display_name: str = ""

    @property
    def signed_in(self) -> bool:
        return bool(self.refresh_token)


class CredentialStore:
    def __init__(self, root: Path):
        self.path = Path(root) / FILE_NAME
        self._lock = threading.Lock()
        self._current = self._read()

    @property
    def current(self) -> Credentials:
        with self._lock:
            return self._current

    def _read(self) -> Credentials:
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
        except FileNotFoundError:
            return Credentials()
        except (OSError, ValueError):
            log.warning("Ignoring unreadable %s", self.path)
            return Credentials()
        if not isinstance(raw, dict):
            return Credentials()
        fields = Credentials.__dataclass_fields__
        return Credentials(**{key: str(value) for key, value in raw.items() if key in fields and value is not None})

    def _write(self, credentials: Credentials) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        fd, temp = tempfile.mkstemp(prefix=".cloud-", suffix=".json", dir=self.path.parent)
        try:
            os.chmod(temp, 0o600)  # mkstemp already uses 0600 on POSIX; no-op on Windows.
            with os.fdopen(fd, "w", encoding="utf-8") as stream:
                json.dump(asdict(credentials), stream, ensure_ascii=False, indent=1)
            os.replace(temp, self.path)
        except BaseException:
            try:
                os.unlink(temp)
            except OSError:
                pass
            raise
        try:
            os.chmod(self.path, 0o600)
        except OSError:
            pass

    def save(self, credentials: Credentials) -> None:
        with self._lock:
            self._current = credentials
            self._write(credentials)

    def update(self, **changes: str) -> Credentials:
        with self._lock:
            self._current = replace(self._current, **changes)
            self._write(self._current)
            return self._current

    def rotate(self, device_id: str, access_token: str, refresh_token: str) -> bool:
        """Persist a rotated token pair, unless the account was signed out meanwhile."""
        with self._lock:
            if not self._current.signed_in or self._current.device_id != device_id:
                return False
            self._current = replace(self._current, access_token=access_token, refresh_token=refresh_token)
            self._write(self._current)
            return True

    def clear(self) -> None:
        """Forget the account; keep the server URL for the next sign-in."""
        with self._lock:
            self._current = Credentials(server_url=self._current.server_url)
            self._write(self._current)
