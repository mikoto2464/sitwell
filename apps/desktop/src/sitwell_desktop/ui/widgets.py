"""Custom-painted widgets: camera preview, severity sparkline and home illustration."""
from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QImage, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QSizePolicy, QWidget

from sitwell_desktop.ui.theme import HELD_POINT_COLOR, LIVE_POINT_COLOR


def marker_color(point) -> str:
    return HELD_POINT_COLOR if getattr(point, "held", False) else LIVE_POINT_COLOR


class VideoCanvas(QWidget):
    """Mirrored camera frame with landmarks; held (retained) points are orange and dashed."""

    def __init__(self):
        super().__init__()
        self.setMinimumSize(440, 300)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.image = None
        self.points = []
        self.is_demo = False
        self.tracking = False
        self.caption = "摄像头尚未开启"
        self.reference_y = None

    def set_frame(self, image: QImage | None, points: list, caption: str, demo: bool = False,
                  reference_y: float | None = None) -> None:
        self.image = image
        self.points = points
        self.caption = caption
        self.is_demo = demo
        self.tracking = True
        self.reference_y = reference_y
        self.update()

    def clear(self, caption: str = "摄像头尚未开启") -> None:
        self.image, self.points = None, []
        self.tracking = False
        self.is_demo = False
        self.caption = caption
        self.reference_y = None
        self.update()

    def paintEvent(self, _event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        area = QRectF(self.rect())
        p.setPen(Qt.NoPen)
        p.setBrush(QColor("#182e3c"))
        p.drawRoundedRect(area, 10, 10)
        if self.image is not None:
            fitted = self.image.size().scaled(self.size(), Qt.KeepAspectRatio)
            r = QRectF((self.width() - fitted.width()) / 2, (self.height() - fitted.height()) / 2, fitted.width(), fitted.height())
            p.drawImage(r, self.image)
        else:
            r = area.adjusted(25, 18, -25, -18)
            p.setPen(QPen(QColor("#254352"), 1))
            for x in range(0, self.width(), 36):
                p.drawLine(x, 0, x, self.height())
            for y in range(0, self.height(), 36):
                p.drawLine(0, y, self.width(), y)

        if self.reference_y is not None and self.tracking:
            p.setPen(QPen(QColor("#c6ddf0"), 1, Qt.DashLine))
            yy = r.y() + self.reference_y * r.height()
            p.drawLine(QPointF(r.x() + r.width() * 0.18, yy), QPointF(r.x() + r.width() * 0.82, yy))

        if self.points:
            connections = [(11, 12), (11, 13), (13, 15), (12, 14), (14, 16), (11, 23), (12, 24), (23, 24), (0, 7), (0, 8), (0, 2), (0, 5), (2, 5)]
            if self.is_demo and min(self.points[11].visibility, self.points[12].visibility) > .6:
                p.setPen(QPen(QColor("#355361"), 48, Qt.SolidLine, Qt.RoundCap))
                a, b = self.points[11], self.points[12]
                midx = (a.x + b.x) / 2
                p.drawLine(QPointF(r.x() + midx * r.width(), r.y() + 0.50 * r.height()), QPointF(r.x() + midx * r.width(), r.y() + 0.95 * r.height()))
                nose = self.points[0]
                p.setBrush(QColor("#355361"))
                p.setPen(Qt.NoPen)
                p.drawEllipse(QPointF(r.x() + nose.x * r.width(), r.y() + (nose.y + 0.01) * r.height()), r.width() * 0.065, r.height() * 0.095)
            for a, b in connections:
                if min(self.points[a].visibility, self.points[b].visibility) < 0.6:
                    continue
                x, y = self.points[a], self.points[b]
                retained = getattr(x, "held", False) or getattr(y, "held", False)
                p.setPen(QPen(QColor(HELD_POINT_COLOR if retained else LIVE_POINT_COLOR), 2.4,
                              Qt.DashLine if retained else Qt.SolidLine, Qt.RoundCap))
                p.drawLine(QPointF(r.x() + x.x * r.width(), r.y() + x.y * r.height()), QPointF(r.x() + y.x * r.width(), r.y() + y.y * r.height()))
            p.setPen(QPen(QColor("#173841"), 2))
            for i in (0, 2, 5, 7, 8, 11, 12, 13, 14, 15, 16):
                v = self.points[i]
                if v.visibility > 0.6:
                    p.setBrush(QColor(marker_color(v)))
                    p.drawEllipse(QPointF(r.x() + v.x * r.width(), r.y() + v.y * r.height()), 4.0, 4.0)
        elif not self.tracking:
            p.setPen(QPen(QColor("#708d9d"), 2))
            center = QPointF(self.width() / 2, self.height() / 2 - 20)
            p.drawRoundedRect(QRectF(center.x() - 34, center.y() - 25, 68, 50), 9, 9)
            p.drawEllipse(center, 12, 12)
            p.setPen(QColor("#b4c6cf"))
            p.setFont(QFont("Microsoft YaHei UI", 11))
            p.drawText(QRectF(0, center.y() + 40, self.width(), 35), Qt.AlignCenter, "你的画面只留在这台电脑")

        p.setPen(Qt.NoPen)
        p.setBrush(QColor(12, 27, 37, 200))
        p.drawRoundedRect(QRectF(14, 14, 210, 29), 6, 6)
        p.setPen(QColor("#ffe0a3" if self.is_demo else "#bde8d7"))
        p.setFont(QFont("Microsoft YaHei UI", 9))
        tag = "演示数据 · 非摄像头检测" if self.is_demo else "LOCAL ONLY  /  本机处理"
        p.drawText(QRectF(24, 14, 205, 29), Qt.AlignVCenter, tag)
        p.setBrush(QColor(12, 27, 37, 200))
        p.setPen(Qt.NoPen)
        p.drawRoundedRect(QRectF(14, self.height() - 44, self.width() - 28, 30), 5, 5)
        p.setPen(QColor("#d4e3e9"))
        p.drawText(QRectF(25, self.height() - 44, self.width() - 50, 30), Qt.AlignVCenter, self.caption)


class Sparkline(QWidget):
    """Last 90 seconds of deviation severity; gaps (None) stay visible as gaps."""

    LENGTH = 90

    def __init__(self):
        super().__init__()
        self.values: list[float | None] = []
        self.setMinimumHeight(55)
        self.setMaximumHeight(70)

    def append(self, value: float | None) -> None:
        self.values = (self.values + [value])[-self.LENGTH:]
        self.update()

    def reset(self) -> None:
        self.values.clear()
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        w, h = self.width(), self.height() - 5
        p.setPen(QPen(QColor("#d9e3e7"), 1, Qt.DashLine))
        p.drawLine(0, int(h * 0.55), w, int(h * 0.55))
        if not self.values:
            p.setPen(QColor("#91a1ac"))
            p.drawText(self.rect(), Qt.AlignCenter, "开启后显示相对变化趋势")
            return
        # Draw segments separately so missing observations cannot look like recovery.
        previous = None
        for i, v in enumerate(self.values[-90:]):
            if v is None:
                previous = None
                continue
            q = QPointF(i * w / 89, h - min(2.0, v) / 2 * (h - 6))
            p.setPen(QPen(QColor("#37694f" if v <= 1 else "#d99449"), 2))
            if previous is not None:
                p.drawLine(previous, q)
            previous = q


class PostureIllustration(QWidget):
    """A schematic of the head and shoulders watched by the posture tool."""

    def __init__(self):
        super().__init__()
        self.setFixedSize(216, 158)
        self.setAttribute(Qt.WA_TransparentForMouseEvents)

    def paintEvent(self, _event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        center = QPointF(108, 79)
        painter.setBrush(Qt.NoBrush)
        painter.setPen(QPen(QColor("#377779"), 1))
        painter.drawEllipse(center, 77, 77)
        painter.drawEllipse(center, 65, 65)
        painter.setBrush(QColor("#2c6668"))
        painter.setPen(Qt.NoPen)
        painter.drawEllipse(center, 54, 54)

        outline = QPainterPath(QPointF(70, 113))
        outline.cubicTo(72, 96, 80, 89, 97, 86)
        outline.cubicTo(101, 83, 102, 78, 102, 74)
        outline.lineTo(114, 74)
        outline.cubicTo(114, 78, 115, 83, 119, 86)
        outline.cubicTo(136, 89, 144, 96, 146, 113)
        painter.setPen(QPen(QColor("#a5d7d0"), 2, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        painter.setBrush(Qt.NoBrush)
        painter.drawPath(outline)
        painter.drawEllipse(QRectF(90, 37, 36, 40))

        guides = QPainterPath()
        for x, y, inward, down in ((60, 32, 1, 1), (156, 32, -1, 1),
                                   (60, 122, 1, -1), (156, 122, -1, -1)):
            guides.moveTo(x, y + 12 * down)
            guides.lineTo(x, y)
            guides.lineTo(x + 12 * inward, y)
        painter.setPen(QPen(QColor("#80c8be"), 1.5, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        painter.drawPath(guides)
        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor("#c0f0de"))
        for x, y in ((101, 54), (115, 54), (108, 62), (82, 94), (134, 94)):
            painter.drawEllipse(QPointF(x, y), 2.7, 2.7)
