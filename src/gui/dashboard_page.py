from PySide6.QtWidgets import QLabel, QVBoxLayout, QWidget

from src.core.database import session_scope
from src.core.models import Idea, Project
from src.utils import ffmpeg


class DashboardPage(QWidget):
    def __init__(self):
        super().__init__()
        lay = QVBoxLayout(self)
        title = QLabel("NÃO CÁ VÀNG — Meme Studio")
        title.setStyleSheet("font-size: 24px; font-weight: bold;")
        lay.addWidget(title)
        self.stats = QLabel()
        self.warn = QLabel()
        self.warn.setStyleSheet("color: #b00020;")
        self.warn.setWordWrap(True)
        lay.addWidget(self.stats)
        lay.addWidget(self.warn)
        lay.addStretch()
        self.refresh()

    def refresh(self):
        with session_scope() as s:
            ideas = s.query(Idea).count()
            projects = s.query(Project).all()
        count = lambda st: sum(1 for p in projects if p.status == st)
        self.stats.setText(
            f"Ý tưởng: {ideas}\n"
            f"Kịch bản nháp: {count('SCRIPT_DRAFT')}\n"
            f"Kịch bản đã duyệt: {count('SCRIPT_APPROVED')}\n"
            f"Video chờ duyệt: {count('HUMAN_APPROVAL')}\n"
            f"Sẵn sàng đăng: {count('READY_TO_PUBLISH')}\n"
            f"Đã xuất: {count('EXPORTED')}\n"
            f"Render lỗi: {count('RENDER_FAILED')}"
        )
        self.warn.setText(ffmpeg.check_tools())
