"""Run on-demand inference outside the UI process and publish the latest review."""
from datetime import datetime
import logging
from pathlib import Path
import re
import sqlite3
import tempfile

from PySide6.QtCore import QObject, QProcess, QTimer, Qt, Signal
from PySide6.QtWidgets import QPushButton

from sitwell_desktop.review.facts import model_input, review_input, review_response
from sitwell_desktop.paths import review_model_root


class ReviewPanel(QObject):
    status_changed = Signal(str)

    def __init__(self, window, saved):
        super().__init__(window)
        from sitwell_desktop.ui.main_window import card, label

        self.window = window
        self.store = window.store
        self.result = saved if isinstance(saved, dict) else {}
        self.widget, content = card()
        self.text = label("", "dailySummary", True)
        self.text.setTextFormat(Qt.TextFormat.PlainText)
        content.addWidget(self.text)
        self.button = QPushButton("生成今日回顾")
        self.button.setObjectName("primary")
        self.button.clicked.connect(self.generate)
        content.addWidget(self.button, alignment=Qt.AlignLeft)
        self.process = QProcess(self)
        self.process.finished.connect(self._finished)
        self.process.errorOccurred.connect(self._process_error)
        self.timeout = QTimer(self)
        self.timeout.setSingleShot(True)
        self.timeout.timeout.connect(self._timeout)
        self._request = None
        self._prompt = None
        self.available = all(path.is_file() for path in self.paths())
        self.button.setVisible(self.available)
        self.day_changed()

    @staticmethod
    def paths():
        root = review_model_root()
        return root / "llama-completion.exe", root / "qwen3-0.6b-q4.gguf"

    def snapshot(self):
        return self.result if self.result.get("date") == self.window.today else {}

    def home_status(self):
        if self._request is not None:
            return "正在生成…"
        result = self.snapshot()
        if result:
            return f"今日 {result['generated_at']} 已生成"
        return "今日尚未生成" if self.available else "当前版本未含回顾模型"

    def day_changed(self):
        self.status_changed.emit(self.home_status())
        if self._request is None:
            result = self.snapshot()
            message = f"生成于 {result['generated_at']}\n\n{result['text']}" if result else (
                "根据今天的坐姿观察、喝水和起身记录生成建议。" if self.available
                else "当前版本未含回顾模型。使用含 Qwen 的电脑版本可生成今日回顾。")
            self.text.setText(message)
            self.button.setText("重新生成" if result else "生成今日回顾")

    def generate(self):
        if self._request is not None or self.process.state() != QProcess.ProcessState.NotRunning:
            return
        window = self.window
        window._wellbeing_tick()
        day = window.today
        health, alerts = self.store.review_events(day)
        summary = self.store.today_camera_summary(window.session_id if window.active and window.source == "camera" else None,
                                                  window.engine)
        review = review_input(summary, window.health_counts, health, alerts)
        if review is None:
            self.text.setText("今天还没有可用记录。完成一次坐姿观察、喝水或活动后再生成。")
            return
        runtime, model = self.paths()
        if not runtime.is_file() or not model.is_file():
            self.text.setText("本地模型组件缺失，请使用完整的坐伴电脑端。")
            return
        prompt, grammar = model_input(*review)
        try:
            with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", delete=False, suffix=".txt") as stream:
                self._prompt = Path(stream.name)
                stream.write(prompt)
        except OSError:
            self._reset("无法创建回顾任务，请稍后重试。")
            return
        self._request = day, review
        self.button.setEnabled(False)
        self.text.setText("正在电脑上生成回顾…")
        self.status_changed.emit(self.home_status())
        self.timeout.start(45_000)
        self.process.setWorkingDirectory(str(runtime.parent))
        self.process.start(str(runtime), [
            "-m", str(model), "-f", str(self._prompt), "-c", "1024", "-b", "128", "-t", "2",
            "-n", "24", "--temp", "0", "--grammar", grammar, "--no-conversation",
            "--no-display-prompt", "--simple-io", "--prio", "-1",
        ])

    def _finished(self, code, status):
        raw = bytes(self.process.readAllStandardOutput()).decode("utf-8", errors="replace")
        diagnostics = bytes(self.process.readAllStandardError()).decode("utf-8", errors="replace")
        if self._request is None:
            self._remove_prompt()
            self.button.setEnabled(True)
            return
        day, review = self._request
        if day != self.window.today:
            self._reset()
            return
        try:
            if code or status != QProcess.ExitStatus.NormalExit:
                raise ValueError("Inference process failed")
            text = review_response(re.sub(r"\x1b\[[0-?]*[ -/]*[@-~]", "", raw), review)
            result = {"date": day, "generated_at": datetime.now().strftime("%H:%M"), "text": text}
            self.store.save_settings({"daily_review": result})
        except (OSError, ValueError, sqlite3.Error):
            logging.warning("Daily review inference failed (exit %s): %s", code, diagnostics[-2200:])
            self._reset("本地模型暂时无法生成回顾，请重试。")
            return
        self.result = result
        self._reset()

    def _process_error(self, error):
        if error == QProcess.ProcessError.FailedToStart:
            self._reset("无法启动本地模型，请检查电脑端文件。")

    def _timeout(self):
        self.stop()
        self.text.setText("生成超时，请稍后重试。")

    def _reset(self, message=None):
        self._request = None
        self.timeout.stop()
        idle = self.process.state() == QProcess.ProcessState.NotRunning
        if idle:
            self._remove_prompt()
        self.button.setEnabled(idle)
        if message:
            self.text.setText(message)
            self.status_changed.emit(self.home_status())
        else:
            self.day_changed()

    def _remove_prompt(self):
        if self._prompt is not None:
            try:
                self._prompt.unlink(missing_ok=True)
            except OSError:
                logging.warning("Unable to remove temporary daily review prompt")
            self._prompt = None

    def stop(self, wait=False):
        self._request = None
        if self.process.state() != QProcess.ProcessState.NotRunning:
            self.process.kill()
            if wait:
                self.process.waitForFinished(1000)
        self._reset()

    def clear(self):
        self.result = {}
        self.stop()
