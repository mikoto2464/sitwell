"""UI and clocks without any camera access or actual desktop notifications."""
import json
import os
from pathlib import Path
import sys
from unittest.mock import patch

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from sitwell_desktop import __version__
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ["SITWELL_DATA_DIR"] = str(ROOT / "tmp" / f"v{__version__}-wellbeing-ui")

from PySide6.QtCore import QByteArray
from PySide6.QtGui import QFont, QFontDatabase
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication
from sitwell_desktop.ui.main_window import MainWindow


def main():
    app = QApplication.instance() or QApplication([])
    if not QFontDatabase.families():
        for name in ("msyh.ttc", "msyhbd.ttc", "segoeui.ttf"):
            path = Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts" / name
            if path.exists():
                QFontDatabase.addApplicationFontFromData(QByteArray(path.read_bytes()))
    app.setFont(QFont("Microsoft YaHei UI", 10))
    now, notices = [100.], []
    with patch("sitwell_desktop.ui.dashboard.time.monotonic", side_effect=lambda: now[0]):
        window = MainWindow()
        window.timer.stop()
        window._notify_wellbeing = lambda *args: notices.append(args)
        # Make this visual check repeatable even when its isolated preferences exist.
        for widgets in window.reminder_widgets.values():
            widgets["enabled"].setChecked(True)
        window.reminder_widgets["water"]["minutes"].setValue(30)
        window.reminder_widgets["move"]["minutes"].setValue(45)
        window.water_reminder.restart(100)
        window.move_reminder.restart(100)
        window.health_counts = dict(water_count=0, move_count=0)
        window.show()
        def screenshot(name):
            QTest.qWait(190)
            app.processEvents()
            assert window.grab().save(str(ROOT / "output" / f"SitWell-{__version__}-{name}.png"))
        try:
            assert not window.active and window.calibration_dialog is None and window.worker is None
            screenshot("home")
            window.resize(1120, 740)
            screenshot("home-compact")
            scroll = window.pages.widget(0)
            assert scroll.horizontalScrollBar().maximum() == 0
            window.resize(1380, 900)
            for index, name in ((window.PAGE_POSTURE, "posture"), (window.PAGE_HEALTH, "health")):
                window._page(index)
                screenshot(name)
                window.resize(1120, 740)
                screenshot(name+"-compact")
                assert window.pages.widget(index).horizontalScrollBar().maximum() == 0
                window.resize(1380, 900)
            window._page(window.PAGE_HOME)
            for key, index in (("posture", window.PAGE_POSTURE), ("health", window.PAGE_HEALTH),
                               ("records", window.PAGE_RECORDS), ("link", window.PAGE_LINK),
                               ("settings", window.PAGE_SETTINGS)):
                assert window.home_summaries[key].text()
                window.home_links[key].click()
                assert window.pages.currentIndex() == index
                window.home_button.click()
                assert window.pages.currentIndex() == window.PAGE_HOME
            now[0] = 2800
            window._tick()
            assert window.water_reminder.due and window.move_reminder.due
            window._page(window.PAGE_HEALTH)
            screenshot("health-due")
            count = len(notices)
            window._tick()
            assert len(notices) == count
            window._snooze_health("water")
            assert not window.water_reminder.due
            window._acknowledge_health("move")
            window._acknowledge_health("water")
            assert window.health_counts["water_count"] == window.health_counts["move_count"] == 1
            window._page(window.PAGE_LINK)
            screenshot("link")
            window._page(window.PAGE_SETTINGS)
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
