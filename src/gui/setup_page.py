from PySide6.QtWidgets import (
    QFormLayout, QLineEdit, QMessageBox, QPlainTextEdit, QPushButton, QSpinBox, QWidget,
)

from src.core.database import session_scope
from src.core.models import Channel


class SetupPage(QWidget):
    FIELDS = ["name", "audience", "language", "brand_color", "font_path",
              "default_cta", "default_hashtags"]

    def __init__(self):
        super().__init__()
        form = QFormLayout(self)
        self.edits = {f: QLineEdit() for f in self.FIELDS}
        labels = {"name": "Tên kênh", "audience": "Đối tượng", "language": "Ngôn ngữ",
                  "brand_color": "Màu thương hiệu (#RRGGBB)", "font_path": "Đường dẫn font (.ttf)",
                  "default_cta": "CTA mặc định", "default_hashtags": "Hashtag mặc định"}
        for f in self.FIELDS:
            form.addRow(labels[f], self.edits[f])
        self.desc = QPlainTextEdit()
        self.desc.setFixedHeight(80)
        form.addRow("Mô tả kênh", self.desc)
        self.duration = QSpinBox()
        self.duration.setRange(5, 90)
        form.addRow("Độ dài mục tiêu (giây)", self.duration)
        btn = QPushButton("Lưu")
        btn.clicked.connect(self.save)
        form.addRow(btn)
        self.load()

    def load(self):
        with session_scope() as s:
            ch = s.query(Channel).first()
            for f in self.FIELDS:
                self.edits[f].setText(getattr(ch, f))
            self.desc.setPlainText(ch.description)
            self.duration.setValue(ch.target_duration_seconds)

    def save(self):
        with session_scope() as s:
            ch = s.query(Channel).first()
            for f in self.FIELDS:
                setattr(ch, f, self.edits[f].text().strip())
            ch.description = self.desc.toPlainText().strip()
            ch.target_duration_seconds = self.duration.value()
        QMessageBox.information(self, "Meme Studio", "Đã lưu cấu hình kênh.")
