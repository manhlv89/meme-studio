from PySide6.QtCore import Signal
from PySide6.QtWidgets import (
    QComboBox, QHBoxLayout, QLabel, QLineEdit, QListWidget, QListWidgetItem,
    QMessageBox, QPushButton, QSpinBox, QVBoxLayout, QWidget,
)

from src.core.database import session_scope
from src.core.models import Idea
from src.gui.workers import Worker
from src.services import idea_service, script_service


class IdeasPage(QWidget):
    project_created = Signal(int)

    def __init__(self):
        super().__init__()
        lay = QVBoxLayout(self)
        row = QHBoxLayout()
        self.pillar = QComboBox()
        self.pillar.addItems(idea_service.PILLARS)
        self.topic = QLineEdit()
        self.topic.setPlaceholderText("Chủ đề / từ khóa (tuỳ chọn)")
        self.count = QSpinBox()
        self.count.setRange(1, 30)
        self.count.setValue(5)
        self.level = QComboBox()
        self.level.addItems(idea_service.LEVELS)
        self.level.setCurrentIndex(1)
        self.gen_btn = QPushButton("Tạo ý tưởng")
        self.gen_btn.clicked.connect(self.generate)
        for w in (self.pillar, self.topic, QLabel("Số lượng"), self.count,
                  QLabel("Độ vô tri"), self.level, self.gen_btn):
            row.addWidget(w)
        lay.addLayout(row)
        self.list = QListWidget()
        lay.addWidget(self.list)
        self.make_btn = QPushButton("Tạo kịch bản từ ý tưởng đã chọn")
        self.make_btn.clicked.connect(self.make_script)
        lay.addWidget(self.make_btn)
        self.refresh()

    def refresh(self):
        self.list.clear()
        with session_scope() as s:
            for i in s.query(Idea).order_by(Idea.id.desc()).all():
                tag = " [ĐÃ DÙNG]" if i.status == "USED" else ""
                item = QListWidgetItem(f"{i.title} ({i.pillar}){tag}\n   {i.summary}")
                item.setData(256, i.id)
                self.list.addItem(item)

    def _busy(self, busy: bool):
        self.gen_btn.setEnabled(not busy)
        self.make_btn.setEnabled(not busy)

    def _fail(self, msg):
        self._busy(False)
        QMessageBox.critical(self, "Lỗi", msg)

    def generate(self):
        self._busy(True)
        self.w = Worker(idea_service.generate_ideas, self.pillar.currentText(),
                        self.topic.text(), self.count.value(), self.level.currentText())
        self.w.done.connect(self._generated)
        self.w.failed.connect(self._fail)
        self.w.start()

    def _generated(self, drafts):
        n = idea_service.save_ideas(drafts)
        self._busy(False)
        self.refresh()
        QMessageBox.information(self, "Meme Studio", f"Đã lưu {n} ý tưởng mới.")

    def make_script(self):
        item = self.list.currentItem()
        if not item:
            QMessageBox.warning(self, "Meme Studio", "Hãy chọn một ý tưởng.")
            return
        self._busy(True)
        self.w = Worker(script_service.create_project_from_idea, item.data(256))
        self.w.done.connect(self._script_done)
        self.w.failed.connect(self._fail)
        self.w.start()

    def _script_done(self, project_id):
        self._busy(False)
        self.refresh()
        self.project_created.emit(project_id)
