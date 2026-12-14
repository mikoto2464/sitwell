"""AI daily review card; renders ``review.runner.DailyReview`` state."""
from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QPushButton, QWidget

from sitwell_desktop.review.runner import DailyReview
from sitwell_desktop.ui.theme import card, label, section_layout


class ReviewPanel(QWidget):
    generate_requested = Signal()

    def __init__(self, review: DailyReview):
        super().__init__()
        self.review = review
        outer = section_layout(self, "AI 今日回顾")
        box, content = card()
        self.text = label("", "dailySummary", True)
        self.text.setTextFormat(Qt.TextFormat.PlainText)
        content.addWidget(self.text)
        self.button = QPushButton("生成今日回顾")
        self.button.setObjectName("primary")
        self.button.clicked.connect(self.generate_requested.emit)
        content.addWidget(self.button, alignment=Qt.AlignLeft)
        outer.addWidget(box)
        outer.addStretch(1)
        review.changed.connect(self.render)
        self.render()

    def render(self) -> None:
        review = self.review
        self.text.setText(review.text())
        self.button.setEnabled(not review.busy)
        if review.downloading:
            self.button.setText("正在下载…")
        elif not review.available:
            self.button.setText("下载回顾模型并生成")
        else:
            self.button.setText("重新生成" if review.snapshot() else "生成今日回顾")
