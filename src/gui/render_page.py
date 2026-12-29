from pathlib import Path
from typing import Optional

from PySide6.QtCore import QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QComboBox, QHBoxLayout, QLabel, QMessageBox, QProgressBar, QPushButton,
    QVBoxLayout, QWidget,
)

from src.core.database import session_scope
from src.core.models import Project
from src.gui.workers import Worker
from src.services import approval_service


class RenderPage(QWidget):
    """Render, xem trước, duyệt và xuất gói đăng thủ công."""

    def __init__(self):
        super().__init__()
        lay = QVBoxLayout(self)
        self.combo = QComboBox()
        self.combo.currentIndexChanged.connect(self._update_info)
        lay.addWidget(self.combo)
        self.info = QLabel()
        self.info.setWordWrap(True)
        lay.addWidget(self.info)
        self.bar = QProgressBar()
        lay.addWidget(self.bar)
        row = QHBoxLayout()
        self.btns = {}
        for key, text, fn in [
            ("render", "Render MP4", self.render),
            ("preview", "Xem trước", self.preview),
            ("approve", "Duyệt video", self.approve),
            ("reject", "Từ chối (về bản nháp)", self.reject),
            ("export", "Xuất gói đăng thủ công", self.export),
        ]:
            b = QPushButton(text)
            b.clicked.connect(fn)
            row.addWidget(b)
            self.btns[key] = b
        lay.addLayout(row)
        lay.addStretch()
        self.reload()

    @property
    def pid(self) -> Optional[int]:
        return self.combo.currentData()

    def reload(self):
        cur = self.pid
        self.combo.blockSignals(True)
        self.combo.clear()
        with session_scope() as s:
            for p in s.query(Project).order_by(Project.id.desc()).all():
                self.combo.addItem(f"#{p.id} {p.title} [{p.status}]", p.id)
        i = self.combo.findData(cur)
        self.combo.setCurrentIndex(max(i, 0))
        self.combo.blockSignals(False)
        self._update_info()

    def _project(self):
        with session_scope() as s:
            return s.get(Project, self.pid) if self.pid else None

    def _update_info(self):
        p = self._project()
        if not p:
            self.info.setText("Chưa có project.")
            return
        text = f"Trạng thái: {p.status}"
        if p.video_path:
            text += f"\nVideo: {p.video_path}"
        if p.export_dir:
            text += f"\nĐã xuất: {p.export_dir}"
        if p.error:
            text += f"\nLỗi: {p.error}"
        self.info.setText(text)

    def _fail(self, msg):
        self.btns["render"].setEnabled(True)
        self.reload()
        QMessageBox.critical(self, "Lỗi", msg)

    def render(self):
        if not self.pid:
            return
        self.btns["render"].setEnabled(False)
        self.bar.setValue(0)
        self.w = Worker(approval_service.render_project, self.pid, with_progress=True)
        self.w.progress.connect(self.bar.setValue)
        self.w.done.connect(self._rendered)
        self.w.failed.connect(self._fail)
        self.w.start()

    def _rendered(self, _):
        self.btns["render"].setEnabled(True)
        self.reload()
        QMessageBox.information(self, "Meme Studio", "Render xong. Hãy xem trước rồi duyệt.")

    def preview(self):
        p = self._project()
        if p and p.video_path and Path(p.video_path).exists():
            QDesktopServices.openUrl(QUrl.fromLocalFile(p.video_path))
        else:
            QMessageBox.warning(self, "Meme Studio", "Chưa có video để xem.")

    def _act(self, fn, msg):
        if not self.pid:
            return
        try:
            result = fn(self.pid)
        except Exception as e:
            QMessageBox.critical(self, "Lỗi", str(e))
            return
        self.reload()
        QMessageBox.information(self, "Meme Studio", msg.format(result))

    def approve(self):
        self._act(approval_service.approve_video, "Đã duyệt video.")

    def reject(self):
        self._act(approval_service.reject_video, "Đã chuyển về bản nháp.")

    def export(self):
        self._act(approval_service.export_package, "Đã xuất vào:\n{}")
        p = self._project()
        if p and p.export_dir:
            QDesktopServices.openUrl(QUrl.fromLocalFile(p.export_dir))
