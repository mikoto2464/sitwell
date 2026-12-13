"""General settings: sound, help text and version."""
from __future__ import annotations

import sys
from pathlib import Path

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QCheckBox, QDialog, QPushButton, QTextBrowser, QVBoxLayout, QWidget

from sitwell_desktop import __version__
from sitwell_desktop.paths import help_file
from sitwell_desktop.ui.theme import label, section_layout


class SettingsPage(QWidget):
    sound_changed = Signal(bool)

    def __init__(self, sound: bool):
        super().__init__()
        layout = section_layout(self, "通用")
        self.sound_check = QCheckBox("提醒声音")
        self.sound_check.setChecked(sound)
        self.sound_check.toggled.connect(self.sound_changed.emit)
        layout.addWidget(self.sound_check)
        help_button = QPushButton("使用说明")
        help_button.clicked.connect(self.show_help)
        layout.addWidget(help_button, alignment=Qt.AlignLeft)
        layout.addWidget(label(f"坐伴 v{__version__}", "muted"))
        layout.addStretch()

    def show_help(self) -> None:
        path = help_file()
        if not path.is_file() and getattr(sys, "frozen", False):
            path = Path(sys.executable).parent / path.name
        dialog = QDialog(self)
        dialog.setWindowTitle("使用说明")
        dialog.resize(720, 560)
        col = QVBoxLayout(dialog)
        view = QTextBrowser()
        try:
            view.setPlainText(path.read_text(encoding="utf-8-sig"))
        except OSError:
            view.setPlainText("使用说明文件未找到。")
        col.addWidget(view)
        dialog.exec()
