"""Render real desktop-app screens offscreen (no camera, no personal data).

S2: calibration dialog in demo mode (synthetic figure).
S5: 账号与同步 page signed in to an in-process server with demo@example.com, QR code shown,
    and a second (phone) device registered so the device list shows both.

Run from repo root:  QT_SCALE_FACTOR=2 uv run python docs/screenshots/capture_app.py
"""
from __future__ import annotations

import os
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).parent
REPO = HERE.parent.parent
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ["SITWELL_DATA_DIR"] = tempfile.mkdtemp(prefix="sitwell-shots-")
sys.path.insert(0, str(REPO / "apps" / "desktop" / "tests"))

from cloud_support import PASSWORD, Server  # noqa: E402
from PySide6.QtGui import QFont  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from sitwell_desktop.posture.engine import extract_features  # noqa: E402
from sitwell_desktop.ui.main_window import MainWindow  # noqa: E402
from sitwell_desktop.ui.pages import Page  # noqa: E402
from sitwell_desktop.vision.demo import demo_points  # noqa: E402

EMAIL = "demo@example.com"


def settle(app, ms=150):
    QTest.qWait(ms)
    app.processEvents()


def save(widget, name):
    path = HERE / name
    assert widget.grab().save(str(path)), path
    print("saved", path)


def calibration(app, window):
    window.show_page(Page.POSTURE)
    window.start(demo=True)

    def feed(now, phase=0):
        points, _ = demo_points(phase)
        features, reason = extract_features(points, 640, 480)
        window.session.consume(features, reason, now, points)
        app.processEvents()

    feed(0)
    settle(app)
    save(window.calibration.dialog, "S2a-校准第一步.png")
    window.calibration.start_capture()
    for i in range(43):
        feed(.1 + i * .1)
    assert window.calibration.dialog.stage == "problem"
    settle(app)
    save(window.calibration.dialog, "S2b-校准第二步.png")
    window.calibration.dialog.reject()
    window.stop()
    settle(app)


def account(app, window, server):
    def wait(until, timeout=10.0):
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            window.cloud.tick(time.monotonic())
            app.processEvents()
            if until():
                return
            time.sleep(0.02)
        raise AssertionError("condition not reached")

    page = window.account_page
    window.show_page(Page.ACCOUNT)
    page.email_edit.setText(EMAIL)
    page.password_edit.setText(PASSWORD)
    page.name_edit.setText("演示用户")
    page.register_button.click()
    wait(lambda: window.cloud.status.signed_in)
    server.phone(EMAIL)  # a phone signs in to the same account
    last = [0.0]

    def two_devices():
        if time.monotonic() - last[0] > 0.5:
            last[0] = time.monotonic()
            page.load_devices()
        return page.me is not None and len(page.me.devices) == 2

    wait(two_devices)
    page.link_button.click()
    wait(lambda: page.link is not None)
    wait(lambda: "已全部上传" in page.status.text() or "在线" in page.status.text(), timeout=5)
    settle(app, 300)
    page.adjustSize()
    settle(app, 200)
    save(page, "S5-账号与同步.png")  # whole page content, not just the visible viewport


def main():
    app = QApplication.instance() or QApplication([])
    app.setFont(QFont("Noto Sans CJK SC", 10))
    server = Server(Path(tempfile.mkdtemp(prefix="sitwell-srv-")))
    window = MainWindow()
    window.timer.stop()
    window.cloud.engine.http_factory = server.factory
    window.show()
    window.resize(1440, 900)
    settle(app, 300)
    try:
        calibration(app, window)
        account(app, window, server)
    finally:
        window.shutdown_now()
        server.close()


if __name__ == "__main__":
    main()
