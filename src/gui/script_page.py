from typing import Optional

from PySide6.QtWidgets import (
    QAbstractItemView, QComboBox, QFileDialog, QHBoxLayout, QLineEdit, QMessageBox,
    QPushButton, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget,
)
from pydantic import ValidationError

from src.core.database import session_scope
from src.core.models import Project
from src.core.schemas import Script
from src.services import approval_service, script_service

COLS = ["#", "Giây", "Nhân vật", "Lời thoại / phụ đề", "Prompt hình", "Ảnh", "Audio"]


class ScriptPage(QWidget):
    """Sửa kịch bản + import ảnh/audio cho từng cảnh (V1 chưa gen tự động)."""

    def __init__(self):
        super().__init__()
        self.pid: Optional[int] = None
        self.script: Optional[Script] = None
        lay = QVBoxLayout(self)
        top = QHBoxLayout()
        self.combo = QComboBox()
        self.combo.currentIndexChanged.connect(self._combo_changed)
        top.addWidget(self.combo, 1)
        lay.addLayout(top)
        self.caption = QLineEdit()
        self.caption.setPlaceholderText("Caption")
        self.tags = QLineEdit()
        self.tags.setPlaceholderText("Hashtag, cách nhau bởi dấu cách")
        lay.addWidget(self.caption)
        lay.addWidget(self.tags)
        self.table = QTableWidget(0, len(COLS))
        self.table.setHorizontalHeaderLabels(COLS)
        self.table.horizontalHeader().setStretchLastSection(True)
        self.table.setColumnWidth(3, 320)
        self.table.setColumnWidth(4, 260)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        lay.addWidget(self.table)
        row = QHBoxLayout()
        for text, fn in [("Chọn ảnh cho cảnh", lambda: self.pick("image_path", "Ảnh (*.png *.jpg *.jpeg *.webp)")),
                         ("Chọn audio cho cảnh", lambda: self.pick("audio_path", "Audio (*.mp3 *.wav *.m4a *.aac)")),
                         ("Lưu kịch bản", self.save),
                         ("Duyệt kịch bản", self.approve)]:
            b = QPushButton(text)
            b.clicked.connect(fn)
            row.addWidget(b)
        lay.addLayout(row)
        self.reload_list()

    def reload_list(self, select: Optional[int] = None):
        self.combo.blockSignals(True)
        self.combo.clear()
        with session_scope() as s:
            for p in s.query(Project).order_by(Project.id.desc()).all():
                self.combo.addItem(f"#{p.id} {p.title} [{p.status}]", p.id)
        self.combo.blockSignals(False)
        if self.combo.count():
            idx = self.combo.findData(select) if select else 0
            self.combo.setCurrentIndex(max(idx, 0))
            self._combo_changed()
        else:
            self.pid, self.script = None, None
            self.table.setRowCount(0)

    def open_project(self, pid: int):
        self.reload_list(select=pid)

    def _combo_changed(self):
        self.pid = self.combo.currentData()
        if self.pid is None:
            return
        self.script = script_service.load_script(self.pid)
        self.caption.setText(self.script.caption)
        self.tags.setText(" ".join(self.script.hashtags))
        self.table.setRowCount(len(self.script.scenes))
        for r, sc in enumerate(self.script.scenes):
            cells = [str(sc.scene_number), str(sc.duration_seconds), sc.speaker,
                     sc.subtitle or sc.dialogue, sc.visual_prompt,
                     sc.image_path or "", sc.audio_path or ""]
            for c, val in enumerate(cells):
                self.table.setItem(r, c, QTableWidgetItem(val))

    def _collect(self) -> Script:
        for r, sc in enumerate(self.script.scenes):
            sc.duration_seconds = float(self.table.item(r, 1).text().replace(",", "."))
            sc.speaker = self.table.item(r, 2).text()
            text = self.table.item(r, 3).text()
            sc.dialogue = sc.subtitle = text
            sc.visual_prompt = self.table.item(r, 4).text()
            sc.image_path = self.table.item(r, 5).text() or None
            sc.audio_path = self.table.item(r, 6).text() or None
        self.script.caption = self.caption.text()
        self.script.hashtags = self.tags.text().split()
        return Script(**self.script.model_dump())  # validate lại

    def pick(self, field: str, flt: str):
        r = self.table.currentRow()
        if r < 0:
            QMessageBox.warning(self, "Meme Studio", "Hãy chọn một cảnh.")
            return
        path, _ = QFileDialog.getOpenFileName(self, "Chọn file", "", flt)
        if path:
            self.table.item(r, 5 if field == "image_path" else 6).setText(path)

    def save(self) -> bool:
        if self.pid is None:
            return False
        try:
            script_service.save_script(self.pid, self._collect())
            return True
        except (ValidationError, ValueError) as e:
            QMessageBox.critical(self, "Dữ liệu không hợp lệ", str(e))
            return False

    def approve(self):
        if self.save():
            approval_service.approve_script(self.pid)
            self.reload_list(select=self.pid)
            QMessageBox.information(self, "Meme Studio", "Đã duyệt kịch bản. Sang tab Render.")
