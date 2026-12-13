"""Short visual transitions that leave widget geometry and hit targets fixed."""
from PySide6.QtCore import QEasingCurve, QPoint, QPropertyAnimation
from PySide6.QtWidgets import QGraphicsOpacityEffect, QStackedWidget


def fade_in(widget, duration=160, start_opacity=.72):
    if not widget.isVisible():
        return
    effect = widget.graphicsEffect()
    if effect is None:
        effect = QGraphicsOpacityEffect(widget)
        widget.setGraphicsEffect(effect)
        animation = QPropertyAnimation(effect, b"opacity", effect)
        animation.setEasingCurve(QEasingCurve.Type.OutCubic)
        animation.finished.connect(lambda: effect.setEnabled(False))
        effect.transition = animation
    animation = effect.transition
    animation.stop()
    effect.setOpacity(start_opacity)
    effect.setEnabled(True)
    animation.setDuration(duration)
    animation.setStartValue(start_opacity)
    animation.setEndValue(1.0)
    animation.start()


class PageStack(QStackedWidget):
    """Slide the live page so its controls move with the content."""

    def __init__(self):
        super().__init__()
        self._slide = QPropertyAnimation(parent=self)
        self._slide.setPropertyName(b"pos")
        self._slide.setDuration(180)
        self._slide.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._slide.finished.connect(self.finish_transition)

    def enter(self, backwards):
        if not self.isVisible():
            return
        page = self.currentWidget()
        origin = self.contentsRect().topLeft()
        start = origin + QPoint(-14 if backwards else 14, 0)
        self._slide.setTargetObject(page)
        self._slide.setStartValue(start)
        self._slide.setEndValue(origin)
        fade_in(page, duration=180, start_opacity=.76)
        self._slide.start()

    def finish_transition(self):
        page = self._slide.targetObject()
        if page is None:
            return
        self._slide.stop()
        self._slide.setTargetObject(None)
        page.move(self.contentsRect().topLeft())
        effect = page.graphicsEffect()
        if isinstance(effect, QGraphicsOpacityEffect):
            effect.transition.stop()
            effect.setEnabled(False)

    def resizeEvent(self, event):
        self.finish_transition()
        super().resizeEvent(event)
