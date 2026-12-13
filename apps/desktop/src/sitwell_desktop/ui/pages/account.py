"""Placeholder for the "账号与同步" page.

SYNC STEP: replace the body of ``AccountPage`` with login / account state and the
phone pairing QR code (``qrcode`` stays a dependency for that). The home card
summary is set via ``HomePage.set_summary("account", ...)``.
"""
from __future__ import annotations

from PySide6.QtWidgets import QWidget

from sitwell_desktop.ui.theme import card, label, section_layout

PLACEHOLDER = "即将接入云同步"


class AccountPage(QWidget):
    def __init__(self):
        super().__init__()
        outer = section_layout(self, "账号与同步")
        box, col = card()
        self.status = label(PLACEHOLDER, "dailySummary", True)
        col.addWidget(self.status)
        col.addWidget(label("登录后，喝水与起身提醒、今日记录和 AI 回顾将通过云端与手机同步。"
                            "目前所有数据只保存在这台电脑。", "muted", True))
        outer.addWidget(box)
        outer.addStretch(1)
