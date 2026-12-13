"""System tray icon, its menu, and notifications that remember their own target page."""
from __future__ import annotations

from dataclasses import dataclass

from PySide6.QtCore import QObject, Qt, Signal
from PySide6.QtGui import QColor, QFont, QIcon, QPainter, QPixmap
from PySide6.QtWidgets import QMenu, QSystemTrayIcon, QWidget

from sitwell_desktop.ui.theme import TEAL


@dataclass(frozen=True)
class Notification:
    title: str
    text: str
    page: int
    alert_id: int | None = None


def app_icon() -> QIcon:
    pixmap = QPixmap(40, 40)
    pixmap.fill(QColor(TEAL))
    painter = QPainter(pixmap)
    painter.setPen(QColor("white"))
    painter.setFont(QFont("Segoe UI", 23, QFont.Bold))
    painter.drawText(pixmap.rect(), Qt.AlignCenter, "S")
    painter.end()
    return QIcon(pixmap)


class TrayController(QObject):
    """Owns the tray icon. Emits intent signals; the main window decides what they do."""

    restore_requested = Signal()
    guard_requested = Signal()
    quiet_requested = Signal()
    feedback_requested = Signal()
    exit_requested = Signal()
    notification_clicked = Signal(object)  # Notification

    def __init__(self, icon: QIcon, menu_parent: QWidget):
        super().__init__(menu_parent)
        self.icon = QSystemTrayIcon(icon, self)
        self.icon.setToolTip("坐伴 SitWell")
        menu = QMenu(menu_parent)
        menu.addAction("返回坐伴", self.restore_requested.emit)
        self.guard_action = menu.addAction("开始坐姿守护…", self.guard_requested.emit)
        self.quiet_action = menu.addAction("免打扰 30 分钟")
        self.quiet_action.setCheckable(True)
        self.quiet_action.triggered.connect(lambda *_: self.quiet_requested.emit())
        self.feedback_action = menu.addAction("反馈最近一次坐姿提醒", self.feedback_requested.emit)
        menu.addSeparator()
        menu.addAction("退出坐伴", self.exit_requested.emit)
        self.menu = menu
        self.icon.setContextMenu(menu)
        self.icon.activated.connect(self._activated)
        self.icon.messageClicked.connect(self._message_clicked)
        # Qt reports clicks only for the balloon currently shown, which is the last one.
        self.last_notification: Notification | None = None
        if QSystemTrayIcon.isSystemTrayAvailable():
            self.icon.show()

    def available(self) -> bool:
        return self.icon.isVisible() and QSystemTrayIcon.isSystemTrayAvailable()

    def notify(self, notification: Notification) -> bool:
        if not self.icon.isVisible():
            return False
        self.last_notification = notification
        self.icon.showMessage(notification.title, notification.text, QSystemTrayIcon.MessageIcon.Information, 5000)
        return True

    def sync(self, guard_active: bool, quiet: bool, has_alert: bool) -> None:
        self.quiet_action.setChecked(quiet)
        self.guard_action.setText("暂停坐姿守护（释放相机）" if guard_active else "开始坐姿守护…")
        self.feedback_action.setEnabled(has_alert)

    def hide(self) -> None:
        self.icon.hide()

    def _activated(self, reason) -> None:
        if reason in (QSystemTrayIcon.ActivationReason.Trigger, QSystemTrayIcon.ActivationReason.DoubleClick):
            self.restore_requested.emit()

    def _message_clicked(self) -> None:
        if self.last_notification is not None:
            self.notification_clicked.emit(self.last_notification)
        else:
            self.restore_requested.emit()
