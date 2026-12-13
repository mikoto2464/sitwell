"""Observation records: sessions, their events, alert feedback, CSV export and clearing."""
from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QComboBox,
    QFileDialog,
    QHBoxLayout,
    QHeaderView,
    QMessageBox,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from sitwell_desktop.paths import data_root
from sitwell_desktop.ui.format import EVENT_NAMES, LEGACY_MODE_NAMES, VERDICT_NAMES, duration, local_date, source_name
from sitwell_desktop.ui.session import PostureSession
from sitwell_desktop.ui.theme import card, heading, label, table

FILTERS = ("camera", "demo", None)  # Matches the filter combo order.


def _fill(target: QTableWidget, rows: list[tuple[object, list[str]]]) -> None:
    target.setRowCount(0)
    for i, (key, values) in enumerate(rows):
        target.insertRow(i)
        for j, value in enumerate(values):
            item = QTableWidgetItem(value)
            if key is not None:
                item.setData(Qt.UserRole, key)
            target.setItem(i, j, item)


class RecordsPage(QWidget):
    status = Signal(str, bool)
    history_cleared = Signal()
    review_requested = Signal(int, str)  # alert event id, verdict

    def __init__(self, session: PostureSession):
        super().__init__()
        self.session = session
        self.store = session.store
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(16)
        layout.addLayout(heading("观察记录"))
        toolbar = QHBoxLayout()
        self.filter_combo = QComboBox()
        self.filter_combo.addItems(["仅真实摄像头", "仅演示数据", "全部记录"])
        self.filter_combo.currentIndexChanged.connect(self.refresh)
        toolbar.addWidget(self.filter_combo)
        refresh = QPushButton("刷新")
        refresh.clicked.connect(self.refresh)
        toolbar.addWidget(refresh)
        toolbar.addStretch()
        export = QPushButton("导出 CSV")
        export.clicked.connect(self.export)
        toolbar.addWidget(export)
        clear = QPushButton("清空历史")
        clear.clicked.connect(self.clear_history)
        toolbar.addWidget(clear)
        layout.addLayout(toolbar)
        frame, col = card()
        col.addWidget(label("观察会话 · 最近 100 条", "cardTitle"))
        self.session_table = table(["开始时间", "数据来源", "起始模式", "有效观察", "偏离累计", "提醒", "状态"])
        self.session_table.itemSelectionChanged.connect(self._selected_session)
        col.addWidget(self.session_table)
        layout.addWidget(frame, 3)
        frame, col = card()
        self.event_heading = label("选择一条会话查看事件", "cardTitle")
        col.addWidget(self.event_heading)
        self.events_table = table(["发生时间", "类型", "事件说明", "会话内时间"])
        self.events_table.horizontalHeader().setSectionResizeMode(2, QHeaderView.Stretch)
        col.addWidget(self.events_table)
        layout.addWidget(frame, 2)
        frame, col = card()
        row = QHBoxLayout()
        row.addWidget(label("坐姿提醒反馈 · 最近 100 条", "cardTitle"))
        row.addStretch()
        for text, verdict in (("选中：有用", "useful"), ("选中：误报", "false_alarm")):
            button = QPushButton(text)
            button.clicked.connect(lambda _=False, value=verdict: self._review_selected(value))
            row.addWidget(button)
        col.addLayout(row)
        self.review_table = table(["时间", "来源", "触发原因", "反馈"])
        col.addWidget(self.review_table)
        layout.addWidget(frame, 2)

    def source_filter(self) -> str | None:
        return FILTERS[self.filter_combo.currentIndex()]

    def refresh(self, *_) -> None:
        self.refresh_feedback()
        self.session.checkpoint()
        rows = self.store.sessions(self.source_filter())
        _fill(self.session_table, [(row["id"], [
            local_date(row["started_at"]), source_name(row["source"]),
            LEGACY_MODE_NAMES.get(row["mode"], "统一坐姿"), duration(row["valid_seconds"]),
            duration(row["deviation_seconds"]), str(row["alerts"]),
            "异常中断" if row["ended_at"] == "interrupted" else "已结束" if row["ended_at"] else "进行中"]) for row in rows])
        if rows:
            self.session_table.selectRow(0)
        else:
            self.events_table.setRowCount(0)
            self.event_heading.setText("还没有此类记录；开启一次观察后会显示在这里")

    def refresh_feedback(self) -> None:
        _fill(self.review_table, [(row["id"], [
            local_date(row["created_at"]), "演示" if row["source"] == "demo" else source_name(row["source"]),
            row["detail"], VERDICT_NAMES.get(row["verdict"], "待反馈")]) for row in self.store.alert_reviews(self.source_filter())])

    def select_alert(self, event_id: int | None) -> bool:
        """Select (and scroll to) an alert row in the feedback table, widening the filter if needed."""
        if event_id is None:
            return False
        for attempt in range(2):
            for row in range(self.review_table.rowCount()):
                item = self.review_table.item(row, 0)
                if item is not None and item.data(Qt.UserRole) == event_id:
                    self.review_table.selectRow(row)
                    self.review_table.scrollToItem(item)
                    self.review_table.setFocus()
                    return True
            if attempt == 0 and self.source_filter() is not None:
                self.filter_combo.setCurrentIndex(FILTERS.index(None))  # Triggers refresh().
        return False

    def _selected_session(self) -> None:
        items = self.session_table.selectedItems()
        if not items:
            return
        session_id = items[0].data(Qt.UserRole)
        self.event_heading.setText(f"会话 #{session_id} · 最近 100 条事件")
        _fill(self.events_table, [(None, [
            local_date(row["created_at"]), EVENT_NAMES.get(row["kind"], row["kind"]), row["detail"],
            duration(row["elapsed_seconds"])]) for row in self.store.events(session_id)])

    def _review_selected(self, verdict: str) -> None:
        selected = self.review_table.selectedItems()
        if selected:
            self.review_requested.emit(selected[0].data(Qt.UserRole), verdict)

    def export(self) -> None:
        self.session.checkpoint()
        path, _ = QFileDialog.getSaveFileName(self, "导出观察记录", str(data_root() / "观察记录.csv"), "CSV (*.csv)")
        if not path:
            return
        try:
            count = self.store.export(Path(path), self.source_filter())
        except OSError as exc:
            self.status.emit(f"导出失败：{exc}", True)
            return
        self.status.emit(f"已导出 {count} 条会话记录：{path}。source 列保留 camera / demo 来源标识。", False)

    def clear_history(self) -> None:
        if self.session.busy:
            self.status.emit("请先结束守护，再清空历史记录。", False)
            return
        answer = QMessageBox.question(self, "清空历史记录", "将删除会话、行为时间和 AI 回顾，偏好设置保留。未登录时今日确认次数保留；已登录时云端记录（含今日确认次数）也会一并清空。是否继续？",
                                      QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
        if answer == QMessageBox.Yes:
            self.store.clear_history()
            self.history_cleared.emit()
            self.refresh()
            self.status.emit("历史记录已清空。", False)
