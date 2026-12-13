"""UI and clocks without any camera access or actual desktop notifications."""
import json
import os
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parent.parent
from sitwell_desktop import __version__

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ["SITWELL_DATA_DIR"] = str(ROOT / "tmp" / f"v{__version__}-wellbeing-ui")

from PySide6.QtCore import QByteArray
from PySide6.QtGui import QFont, QFontDatabase
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from sitwell_desktop.ui.main_window import MainWindow
from sitwell_desktop.ui.pages import Page

(ROOT / "output").mkdir(parents=True, exist_ok=True)  # screenshots


def main():
    app = QApplication.instance() or QApplication([])
    if not QFontDatabase.families():
        for name in ("msyh.ttc", "msyhbd.ttc", "segoeui.ttf"):
            path = Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts" / name
            if path.exists():
                QFontDatabase.addApplicationFontFromData(QByteArray(path.read_bytes()))
    app.setFont(QFont("Microsoft YaHei UI", 10))
    now, notices = [100.], []
    with patch("sitwell_desktop.ui.main_window.time.monotonic", side_effect=lambda: now[0]):
        window = MainWindow()
        window.timer.stop()
        window.health.due.connect(notices.append)
        # Make this visual check repeatable even when its isolated preferences exist.
        for widgets in window.health_page.cards.values():
            widgets.enabled.setChecked(True)
        window.health_page.cards["water"].minutes.setValue(30)
        window.health_page.cards["move"].minutes.setValue(45)
        window.health.model.reminders["water"].restart(100)
        window.health.model.reminders["move"].restart(100)
        window.health.model.counts.update(water_count=0, move_count=0)
        window.show()
        def screenshot(name):
            QTest.qWait(190)
            app.processEvents()
            assert window.grab().save(str(ROOT / "output" / f"SitWell-{__version__}-{name}.png"))
        try:
            assert not window.session.active and window.calibration.dialog is None and window.session.worker is None
            screenshot("home")
            window.resize(1120, 740)
            screenshot("home-compact")
            scroll = window.pages.widget(0)
            assert scroll.horizontalScrollBar().maximum() == 0
            window.resize(1380, 900)
            for index, name in ((Page.POSTURE, "posture"), (Page.HEALTH, "health")):
                window.show_page(index)
                screenshot(name)
                window.resize(1120, 740)
                screenshot(name+"-compact")
                assert window.pages.widget(index).horizontalScrollBar().maximum() == 0
                window.resize(1380, 900)
            window.show_page(Page.HOME)
            for key, index in (("posture", Page.POSTURE), ("health", Page.HEALTH),
                               ("records", Page.RECORDS), ("account", Page.ACCOUNT),
                               ("settings", Page.SETTINGS)):
                assert window.home_page.summaries[key].text()
                window.home_page.cards[key].click()
                assert window.pages.currentIndex() == index
                window.home_button.click()
                assert window.pages.currentIndex() == Page.HOME
            now[0] = 2800
            window._tick()
            assert window.health.model.reminders["water"].due and window.health.model.reminders["move"].due
            window.show_page(Page.HEALTH)
            screenshot("health-due")
            count = len(notices)
            window._tick()
            assert len(notices) == count
            window.health.snooze("water")
            assert not window.health.model.reminders["water"].due
            window.health.acknowledge("move")
            window.health.acknowledge("water")
            assert window.health.model.counts["water_count"] == window.health.model.counts["move_count"] == 1
            window.show_page(Page.ACCOUNT)
            screenshot("account")
            window.show_page(Page.SETTINGS)
            screenshot("settings")
            assert not window.store.sessions()
            report = dict(passed=True, source="isolated UI, simulated monotonic clock, no webcam or delivered notifications",
                checks=["quiet startup", "six separate pages", "five live menu cards", "card navigation and back", "compact pages have no horizontal scroll", "due reminder is latched",
                        "five minute snooze", "self-reported counts", "no posture session created"])
            output = ROOT / "output" / f"verification-v{__version__}"
            output.mkdir(parents=True, exist_ok=True)
            (output / "wellbeing-ui.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
            print(json.dumps(report))
        finally:
            window.close()


if __name__ == "__main__":
    main()
