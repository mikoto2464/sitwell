"""Long-running offscreen desktop app signed in to a real server, for cross-device screenshots.

Logs in as demo@example.com at SERVER, starts a demo-mode guard (calibrated, skips step 2),
keeps syncing. Touch /tmp/emu/grab-<name> to save the current window (or a page) as
docs/screenshots/<name>.png. Touch /tmp/emu/quit to exit.

    QT_SCALE_FACTOR=2 uv run python docs/screenshots/desktop_live.py
"""
from __future__ import annotations

import os
import tempfile
from pathlib import Path

HERE = Path(__file__).parent
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ["SITWELL_DATA_DIR"] = tempfile.mkdtemp(prefix="sitwell-live-")

from PySide6.QtCore import QTimer  # noqa: E402
from PySide6.QtGui import QFont  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from sitwell_desktop.ui.main_window import MainWindow  # noqa: E402
from sitwell_desktop.ui.pages import Page  # noqa: E402

SERVER = os.environ.get("SITWELL_SERVER", "http://127.0.0.1:8000")
TRIGGERS = Path("/tmp/emu")
PAGES = {"health": Page.HEALTH, "home": Page.HOME, "account": Page.ACCOUNT, "posture": Page.POSTURE}


def main():
    app = QApplication.instance() or QApplication([])
    app.setFont(QFont("Noto Sans CJK SC", 10))
    window = MainWindow()
    window.show()
    window.resize(1440, 900)
    page = window.account_page
    page.server_edit.setText(SERVER)
    page.email_edit.setText("demo@example.com")
    page.password_edit.setText("demo-password-1")
    page.login_button.click()
    state = {"calibrated": False}

    def poll():
        cal = window.calibration
        if window.cloud.status.signed_in and not window.session.active:
            window.start(demo=True)
        elif cal.dialog is not None and not cal.dialog.collecting and window.session.engine.baseline is None:
            cal.start_capture()
        elif cal.dialog is not None and window.session.engine.baseline is not None and not state["calibrated"]:
            cal.finish()
            state["calibrated"] = True
            print("guard calibrated", flush=True)
        for trigger in TRIGGERS.glob("grab-*"):
            name = trigger.name[5:]
            trigger.unlink()
            key = name.split("@")[1] if "@" in name else None
            if key in PAGES:
                window.show_page(PAGES[key])
                app.processEvents()
            out = HERE / f"{name.split('@')[0]}.png"
            QTimer.singleShot(400, lambda out=out: print("saved", out, window.grab().save(str(out)), flush=True))
        if (TRIGGERS / "quit").exists():
            (TRIGGERS / "quit").unlink()
            window.shutdown_now()
            app.quit()

    timer = QTimer()
    timer.timeout.connect(poll)
    timer.start(200)
    app.exec()


if __name__ == "__main__":
    main()
