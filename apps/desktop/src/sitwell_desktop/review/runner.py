"""On-demand local review generation: llama.cpp in a QProcess, result kept per day.

The model only *selects* among grounded candidates built by ``review.facts``.
"""
from __future__ import annotations

import logging
import os
import re
import sqlite3
import sys
import tempfile
import threading
from collections.abc import Callable
from datetime import datetime
from pathlib import Path
from typing import Any

from PySide6.QtCore import QObject, QProcess, QTimer, Signal

from sitwell_desktop.paths import data_root, review_model_root
from sitwell_desktop.review import download
from sitwell_desktop.review.facts import model_input, review_input, review_response
from sitwell_desktop.storage import Store

MODEL_NAME = download.LEGACY_MODEL_FILE
_ANSI = re.compile(r"\x1b\[[0-?]*[ -/]*[@-~]")
log = logging.getLogger(__name__)


def runtime_name() -> str:
    return "llama-completion.exe" if os.name == "nt" else "llama-completion"


def download_root() -> Path:
    """Writable place for downloaded review assets (the bundle dir is read-only when frozen)."""
    return data_root() / "review-model" if getattr(sys, "frozen", False) else review_model_root()


def review_roots() -> list[Path]:
    roots = [review_model_root(), data_root() / "review-model"]
    return list(dict.fromkeys(roots))


def review_paths(root: Path | None = None) -> tuple[Path, Path]:
    """(llama-completion executable, GGUF model). Without ``root``, search bundled and downloaded copies;
    missing parts resolve to their default location."""
    roots = review_roots() if root is None else [root]
    base = roots[0]
    runtime = download.find_runtime(roots) or base / runtime_name()
    model = download.find_model(roots) or base / MODEL_NAME
    return runtime, model


class LlamaRunner(QObject):
    """Run one llama-completion request with a prompt file, grammar and timeout."""

    succeeded = Signal(str)  # stdout without ANSI escapes
    failed = Signal(str)     # user-facing message
    idle = Signal()          # The process has exited (also after stop()).
    TIMEOUT_MS = 45_000

    def __init__(self, parent: QObject | None = None):
        super().__init__(parent)
        self.process = QProcess(self)
        self.process.finished.connect(self._finished)
        self.process.errorOccurred.connect(self._error)
        self.timeout = QTimer(self)
        self.timeout.setSingleShot(True)
        self.timeout.timeout.connect(self._timed_out)
        self._prompt: Path | None = None
        self._expected = False

    @property
    def running(self) -> bool:
        return self.process.state() != QProcess.ProcessState.NotRunning

    def start(self, runtime: Path, model: Path, prompt: str, grammar: str) -> bool:
        if self.running:
            return False
        try:
            with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", delete=False, suffix=".txt") as stream:
                self._prompt = Path(stream.name)
                stream.write(prompt)
        except OSError:
            self._remove_prompt()
            self.failed.emit("无法创建回顾任务，请稍后重试。")
            return False
        self._expected = True
        self.timeout.start(self.TIMEOUT_MS)
        self.process.setWorkingDirectory(str(runtime.parent))
        self.process.start(str(runtime), [
            "-m", str(model), "-f", str(self._prompt), "-c", "1024", "-b", "128", "-t", "2",
            "-n", "24", "--temp", "0", "--grammar", grammar, "--no-conversation",
            "--no-display-prompt", "--simple-io", "--prio", "-1",
        ])
        return True

    def stop(self, wait: bool = False) -> None:
        """Abandon the request; no result or error is reported for it."""
        self._expected = False
        self.timeout.stop()
        if self.running:
            self.process.kill()
            if wait:
                self.process.waitForFinished(1000)
        if not self.running:
            self._remove_prompt()

    def _finished(self, code: int, status: QProcess.ExitStatus) -> None:
        self.timeout.stop()
        raw = bytes(self.process.readAllStandardOutput()).decode("utf-8", errors="replace")
        diagnostics = bytes(self.process.readAllStandardError()).decode("utf-8", errors="replace")
        self._remove_prompt()
        if not self._expected:
            self.idle.emit()
            return
        self._expected = False
        if code or status != QProcess.ExitStatus.NormalExit:
            log.warning("Daily review inference failed (exit %s): %s", code, diagnostics[-2200:])
            self.failed.emit("本地模型暂时无法生成回顾，请重试。")
            return
        self.succeeded.emit(_ANSI.sub("", raw))

    def _error(self, error: QProcess.ProcessError) -> None:
        if error == QProcess.ProcessError.FailedToStart and self._expected:
            self._expected = False
            self.timeout.stop()
            self._remove_prompt()
            self.failed.emit("无法启动本地模型，请检查电脑端文件。")

    def _timed_out(self) -> None:
        self.stop()
        self.failed.emit("生成超时，请稍后重试。")

    def _remove_prompt(self) -> None:
        if self._prompt is not None:
            try:
                self._prompt.unlink(missing_ok=True)
            except OSError:
                log.warning("Unable to remove temporary daily review prompt")
            self._prompt = None


class DailyReview(QObject):
    """Today's review result and generation state. Renders nothing itself."""

    changed = Signal()
    _download_progress = Signal(str, int, int)  # emitted from the download thread (queued to GUI)
    _download_done = Signal(str)                # "" on success, otherwise a user-facing error

    def __init__(self, store: Store, saved: Any, today: Callable[[], str], parent: QObject | None = None):
        super().__init__(parent)
        self.store = store
        self.today = today
        self.result: dict[str, str] = saved if isinstance(saved, dict) else {}
        self.message: str | None = None  # Transient progress/error text.
        self._request: tuple[str, tuple] | None = None
        self.runner = LlamaRunner(self)
        self.runner.succeeded.connect(self._succeeded)
        self.runner.failed.connect(self._failed)
        self.runner.idle.connect(self.changed.emit)
        self.available = all(path.is_file() for path in review_paths())
        self._download: threading.Thread | None = None
        self._cancel = threading.Event()
        self._pending_generate: tuple[dict[str, int], dict[str, int]] | None = None
        self.download_text = ""
        self._download_progress.connect(self._on_download_progress)
        self._download_done.connect(self._on_download_done)

    @property
    def generating(self) -> bool:
        return self._request is not None

    @property
    def downloading(self) -> bool:
        return self._download is not None and self._download.is_alive()

    @property
    def busy(self) -> bool:
        return self.generating or self.runner.running or self.downloading

    def download(self) -> None:
        """Fetch missing model/runner in the background (Hugging Face + llama.cpp release)."""
        if self.downloading:
            return
        self._cancel.clear()
        self.download_text = "正在准备下载…"
        self._show(self.download_text)

        def work() -> None:
            try:
                download.ensure_assets(review_roots(), download_root(), self._download_progress.emit, self._cancel.is_set)
            except download.DownloadError as exc:
                self._download_done.emit(str(exc))
            except Exception as exc:  # noqa: BLE001 - report anything unexpected to the UI, keep the app alive
                log.exception("Review asset download failed")
                self._download_done.emit(f"下载失败：{exc}")
            else:
                self._download_done.emit("")

        self._download = threading.Thread(target=work, name="review-download", daemon=True)
        self._download.start()

    def cancel_download(self) -> None:
        self._cancel.set()

    def _on_download_progress(self, stage: str, done: int, total: int) -> None:
        mb = 1024 * 1024
        self.download_text = (f"{stage}：{done / mb:.0f} / {total / mb:.0f} MB（{done * 100 // total}%）" if total
                              else f"{stage}：{done / mb:.0f} MB")
        self.message = self.download_text
        self.changed.emit()

    def _on_download_done(self, error: str) -> None:
        self._download = None
        self.available = all(path.is_file() for path in review_paths())
        if error or not self.available:
            self._pending_generate = None
            self._show(error or "下载完成但组件仍不完整，请重试。")
            return
        pending, self._pending_generate = self._pending_generate, None
        self._show("回顾模型已就绪。")
        if pending is not None:
            self.generate(*pending)

    def snapshot(self) -> dict[str, str]:
        return self.result if self.result.get("date") == self.today() else {}

    def home_status(self) -> str:
        if self.generating:
            return "正在生成…"
        result = self.snapshot()
        if result:
            return f"今日 {result['generated_at']} 已生成"
        if self.downloading:
            return "正在下载回顾模型…"
        return "今日尚未生成" if self.available else "当前版本未含回顾模型"

    def text(self) -> str:
        if self.message:
            return self.message
        result = self.snapshot()
        if result:
            return f"生成于 {result['generated_at']}\n\n{result['text']}"
        return ("根据今天的坐姿观察、喝水和起身记录生成建议。" if self.available
                else "本机还没有回顾模型。点击下方按钮从 Hugging Face 下载 Qwen3-0.6B（约 610 MB）"
                     "及 llama.cpp 运行器，之后即可在本机生成今日回顾。")

    def generate(self, summary: dict[str, int], counts: dict[str, int]) -> None:
        if self.busy:
            return
        runtime, model = review_paths()
        if not runtime.is_file() or not model.is_file():
            # Missing assets: download them (Hugging Face / llama.cpp release), then generate automatically.
            self._pending_generate = (summary, counts)
            self.download()
            return
        day = self.today()
        health, alerts = self.store.review_events(day)
        review = review_input(summary, counts, health, alerts)
        if review is None:
            self._show("今天还没有可用记录。完成一次坐姿观察、喝水或活动后再生成。")
            return
        prompt, grammar = model_input(*review)
        self._request = day, review
        if self.runner.start(runtime, model, prompt, grammar):
            self._show("正在电脑上生成回顾…")

    def _succeeded(self, raw: str) -> None:
        if self._request is None:
            return
        day, review = self._request
        if day != self.today():
            self._show(None)
            return
        try:
            text = review_response(raw, review)
            result = {"date": day, "generated_at": datetime.now().strftime("%H:%M"), "text": text}
            self.store.save_settings({"daily_review": result})
        except (OSError, ValueError, sqlite3.Error):
            log.warning("Daily review output rejected: %r", raw[-400:])
            self._failed("本地模型暂时无法生成回顾，请重试。")
            return
        self.result = result
        self._show(None)

    def _failed(self, message: str) -> None:
        self._show(message)

    def _show(self, message: str | None) -> None:
        self._request = None
        self.message = message
        self.changed.emit()

    def day_changed(self) -> None:
        if not self.generating:
            self.message = None
        self.changed.emit()

    def stop(self, wait: bool = False) -> None:
        self.cancel_download()
        self.runner.stop(wait)
        self._show(None)

    def clear(self) -> None:
        self.result = {}
        self.stop()
