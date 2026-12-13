"""Real event-loop/process exit, local activation, and disappearing tray recovery."""
import json
import os
import subprocess
import sys
import time
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
import pytest
from PySide6.QtWidgets import QApplication, QSystemTrayIcon

from sitwell_desktop.instance import InstanceGate
from sitwell_desktop.ui.main_window import MainWindow

ROOT = Path(__file__).resolve().parent.parent


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def window(app, tmp_path, monkeypatch):
    monkeypatch.setenv("SITWELL_DATA_DIR", str(tmp_path))
    w = MainWindow()
    w.timer.stop()
    yield w
    w.request_exit()


@pytest.mark.parametrize("available,visible", [(False, True), (True, False)])
def test_lost_background_entry_restores_window_without_starting_camera(window, monkeypatch, available, visible):
    w = window
    w.show()
    w.hide()
    monkeypatch.setattr(QSystemTrayIcon, "isSystemTrayAvailable", lambda: available)
    monkeypatch.setattr(w.tray.icon, "isVisible", lambda: visible)
    w._check_background_access(time.monotonic())
    assert w.isVisible() and not w.session.active and w.session.worker is None


def test_available_tray_keeps_background_hidden_and_shutdown_is_not_revived(window, monkeypatch):
    w = window
    w.show()
    monkeypatch.setattr(QSystemTrayIcon, "isSystemTrayAvailable", lambda: True)
    monkeypatch.setattr(w.tray.icon, "isVisible", lambda: True)
    assert w.background() and not w.isVisible()
    w._check_background_access(time.monotonic())
    assert not w.isVisible()
    assert w.activate_existing_window() and w.isVisible()
    w.request_exit()
    assert not w.activate_existing_window()


def test_shutdown_waits_for_worker_and_only_announces_completion_once(window, monkeypatch):
    from PySide6.QtCore import QTimer
    w = window
    w.show()
    completed, retries = [], []
    class Worker:
        def requestInterruption(self): pass
        def deleteLater(self): pass
    worker = Worker()
    w.session.worker = worker
    w.shutdown_ready.connect(lambda: completed.append(True))
    monkeypatch.setattr(QTimer, "singleShot", lambda delay, *args: retries.append((delay, args[-1])))
    w.request_exit()
    assert not w.closed and not completed and not retries
    assert w.store.load_settings() is not None
    w.session._worker_finished()
    next(callback for delay, callback in retries if delay == 0)()
    assert w.closed and completed == [True]
    w.close()
    assert completed == [True]
    w.session.worker = None


@pytest.mark.parametrize("path", ["direct", "close_choice"])
def test_completed_shutdown_exits_real_loop_and_releases_lock(app, tmp_path, path):
    code = r'''
import sys
from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication
from sitwell_desktop.instance import InstanceGate
from sitwell_desktop.paths import data_root
from sitwell_desktop.ui.main_window import MainWindow
app = QApplication([])
app.setQuitOnLastWindowClosed(False)  # Reproduce the invisible, locked event-loop state.
gate = InstanceGate(data_root())
assert gate.acquire()
w = MainWindow()
w.shutdown_ready.connect(app.quit)
w.show()
if sys.argv[1] == "close_choice":
    QApplication.platformName = staticmethod(lambda: "windows")
    w.tray.icon.isVisible = lambda: True
    def choose_exit():
        box = QApplication.activeModalWidget()
        next(b for b in box.buttons() if b.text() == "退出坐伴").click()
    def close():
        QTimer.singleShot(50, choose_exit)
        w.close()
    QTimer.singleShot(100, close)
else:
    QTimer.singleShot(100, w.request_exit)
app.exec()
assert w.closed and w.session.worker is None
gate.close()
'''
    env = {**os.environ, "SITWELL_DATA_DIR": str(tmp_path), "QT_QPA_PLATFORM": "offscreen"}
    result = subprocess.run([sys.executable, "-c", code, path], cwd=ROOT, env=env,
                            capture_output=True, text=True, timeout=8)
    assert result.returncode == 0, result.stderr
    gate = InstanceGate(tmp_path)
    assert gate.acquire()
    gate.close()


def test_second_process_activates_existing_hidden_window_and_exits_cleanly(app, tmp_path):
    ready = tmp_path / "ready"
    marker = tmp_path / "activation.json"
    code = r'''
import json, sys
from pathlib import Path
from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication
from sitwell_desktop.instance import InstanceGate
from sitwell_desktop.paths import data_root
from sitwell_desktop.ui.main_window import MainWindow
app = QApplication([])
app.setQuitOnLastWindowClosed(False)
gate = InstanceGate(data_root())
assert gate.acquire()
w = MainWindow()
w.timer.stop()
w.shutdown_ready.connect(app.quit)
w.show()
w.hide()
def activate():
    restored = w.activate_existing_window()
    Path(sys.argv[2]).write_text(json.dumps(dict(visible=w.isVisible(), camera_off=w.session.worker is None, guard_off=not w.session.active)))
    QTimer.singleShot(200, w.request_exit)
    return restored
gate.serve(activate)
Path(sys.argv[1]).write_text("ready")
app.exec()
gate.close()
'''
    env = {**os.environ, "SITWELL_DATA_DIR": str(tmp_path), "QT_QPA_PLATFORM": "offscreen"}
    with (tmp_path / "child.log").open("w") as log:
        process = subprocess.Popen([sys.executable, "-c", code, str(ready), str(marker)], cwd=ROOT,
                                   env=env, stdout=log, stderr=log)
        try:
            deadline = time.monotonic()+6
            while not ready.exists() and process.poll() is None and time.monotonic() < deadline:
                time.sleep(.02)
            assert ready.exists()
            second = InstanceGate(tmp_path)
            assert not second.acquire()
            assert second.activate_existing()
            assert json.loads(marker.read_text()) == dict(visible=True, camera_off=True, guard_off=True)
            assert process.wait(timeout=5) == 0
            assert second.acquire()
            second.close()
        finally:
            if process.poll() is None:
                process.kill()
                process.wait()


def test_distinct_data_directories_are_independent_and_old_lock_is_not_removed(app, tmp_path):
    other = tmp_path / "other"
    other.mkdir()
    first, second, independent = InstanceGate(tmp_path), InstanceGate(tmp_path), InstanceGate(other)
    try:
        assert first.acquire() and independent.acquire()
        assert not second.acquire()
        assert not second.activate_existing(timeout_ms=100)
        assert not second.acquire()  # No forced unlock of a living legacy process.
    finally:
        first.close()
        independent.close()
