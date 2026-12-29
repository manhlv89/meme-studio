from PySide6.QtCore import QTimer
from PySide6.QtWidgets import (
    QHBoxLayout, QMessageBox, QPushButton, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget,
)

from src.core import job_queue
from src.core.database import session_scope
from src.core.models import Job, Project

COLS = ["Job", "Project", "Trạng thái", "Lần thử", "Tiến độ", "Lỗi"]


class QueuePage(QWidget):
    """Hàng đợi job nền. Tự làm mới mỗi 2 giây khi đang hiển thị."""

    def __init__(self):
        super().__init__()
        lay = QVBoxLayout(self)
        row = QHBoxLayout()
        batch = QPushButton("Tạo batch 5 video (từ kịch bản đã duyệt)")
        batch.clicked.connect(self.batch)
        retry = QPushButton("Retry job lỗi")
        retry.clicked.connect(self.retry)
        row.addWidget(batch)
        row.addWidget(retry)
        lay.addLayout(row)
        self.table = QTableWidget(0, len(COLS))
        self.table.setHorizontalHeaderLabels(COLS)
        self.table.horizontalHeader().setStretchLastSection(True)
        lay.addWidget(self.table)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.refresh)
        self.timer.start(2000)
        self.refresh()

    def refresh(self):
        if not self.isVisible():
            return
        with session_scope() as s:
            jobs = s.query(Job).order_by(Job.id.desc()).limit(100).all()
            titles = {p.id: p.title for p in s.query(Project).all()}
        self.table.setRowCount(len(jobs))
        for r, j in enumerate(jobs):
            vals = [str(j.id), f"#{j.project_id} {titles.get(j.project_id, '')}", j.status,
                    f"{j.attempts}/{job_queue.MAX_ATTEMPTS}", f"{j.progress}%", j.error or ""]
            for c, v in enumerate(vals):
                self.table.setItem(r, c, QTableWidgetItem(v))

    def batch(self):
        n = job_queue.enqueue_batch(5)
        self.refresh()
        QMessageBox.information(
            self, "Meme Studio",
            f"Đã đưa {n} video vào hàng đợi." if n else
            "Không có kịch bản nào đã duyệt đang chờ. Hãy duyệt kịch bản ở tab Scripts & Assets.")

    def retry(self):
        n = job_queue.retry_failed()
        self.refresh()
        QMessageBox.information(self, "Meme Studio", f"Đã đưa lại {n} job vào hàng đợi.")
