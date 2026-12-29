from PySide6.QtWidgets import (
    QHBoxLayout, QLabel, QMessageBox, QPushButton, QTableWidget, QTableWidgetItem,
    QTextEdit, QVBoxLayout, QWidget,
)

from src.gui.workers import Worker
from src.services import analytics_service, idea_service, publish_service
from src.core.schemas import IdeaDraft


class AnalyticsPage(QWidget):
    """Chỉ hiển thị số liệu thực sự lấy được từ API hoặc do bạn nhập tay."""

    def __init__(self):
        super().__init__()
        lay = QVBoxLayout(self)
        row = QHBoxLayout()
        self.sync_btn = QPushButton("Đồng bộ số liệu từ nền tảng")
        self.sync_btn.clicked.connect(self.sync)
        self.suggest_btn = QPushButton("Đề xuất nội dung theo hiệu suất")
        self.suggest_btn.clicked.connect(self.suggest)
        row.addWidget(self.sync_btn)
        row.addWidget(self.suggest_btn)
        lay.addLayout(row)
        self.summary = QLabel()
        lay.addWidget(self.summary)
        lay.addWidget(QLabel("Theo series"))
        self.series = QTableWidget(0, 5)
        self.series.setHorizontalHeaderLabels(["Series", "Bài", "Bài có số liệu", "Views TB", "Tương tác TB"])
        self.series.horizontalHeader().setStretchLastSection(True)
        lay.addWidget(self.series)
        lay.addWidget(QLabel("Bài tốt nhất"))
        self.top = QTableWidget(0, 6)
        self.top.setHorizontalHeaderLabels(["Video", "Series", "Views", "Thích", "Bình luận", "Chia sẻ"])
        self.top.horizontalHeader().setStretchLastSection(True)
        lay.addWidget(self.top)
        manual = QPushButton("Nhập số liệu thủ công cho bài đã chọn (bảng trên)…")
        manual.clicked.connect(self.manual_metrics)
        lay.addWidget(manual)
        self.out = QTextEdit()
        self.out.setReadOnly(True)
        self.out.setFixedHeight(120)
        lay.addWidget(self.out)
        self.refresh()

    def refresh(self):
        t = analytics_service.totals()
        self.summary.setText(
            f"Bài đã đăng: {t['posts']} (có số liệu: {t['with_metrics']}) | Views: {t['views']} | "
            f"Thích: {t['likes']} | Bình luận: {t['comments']} | Chia sẻ: {t['shares']}")
        data = analytics_service.by_series()
        self.series.setRowCount(len(data))
        for r, d in enumerate(data):
            vals = [d["series"], d["posts"], d["with_metrics"], f"{d['avg_views']:.0f}", f"{d['engagement'] * 100:.1f}%"]
            for c, v in enumerate(vals):
                self.series.setItem(r, c, QTableWidgetItem(str(v)))
        self._top = analytics_service.top_posts()
        self.top.setRowCount(len(self._top))
        for r, d in enumerate(self._top):
            vals = [d["title"], d["series"], d["views"], d["likes"], d["comments"], d["shares"]]
            for c, v in enumerate(vals):
                self.top.setItem(r, c, QTableWidgetItem(str(v)))

    def sync(self):
        self.sync_btn.setEnabled(False)
        self.w = Worker(publish_service.sync_metrics)
        self.w.done.connect(lambda n: self._sync_done(f"Đã cập nhật {n} bài."))
        self.w.failed.connect(lambda m: self._sync_done(f"Lỗi: {m}"))
        self.w.start()

    def _sync_done(self, msg):
        self.sync_btn.setEnabled(True)
        self.refresh()
        self.out.setPlainText(msg + "\nChỉ các chỉ số API cung cấp mới được lưu. Với TikTok, số liệu cần quyền video.list; "
                              "bài đăng thủ công cần nhập tay.")

    def manual_metrics(self):
        from PySide6.QtWidgets import QInputDialog
        r = self.top.currentRow()
        if r < 0:
            QMessageBox.warning(self, "Meme Studio", "Hãy chọn một bài trong bảng 'Bài tốt nhất'.")
            return
        vals = []
        for label in ("Views", "Thích", "Bình luận", "Chia sẻ"):
            v, ok = QInputDialog.getInt(self, "Số liệu thủ công", label, 0, 0, 10**9)
            if not ok:
                return
            vals.append(v)
        publish_service.save_manual_metrics(self._top[r]["post_id"], *vals)
        self.refresh()

    def suggest(self):
        self.suggest_btn.setEnabled(False)
        self.out.setPlainText("Đang phân tích…")
        self.w = Worker(analytics_service.suggest_content, 5)
        self.w.done.connect(self._suggested)
        self.w.failed.connect(self._suggest_failed)
        self.w.start()

    def _suggest_failed(self, msg):
        self.suggest_btn.setEnabled(True)
        self.out.setPlainText(msg)

    def _suggested(self, ideas):
        self.suggest_btn.setEnabled(True)
        drafts = []
        for i in ideas:
            try:
                drafts.append(IdeaDraft(**i))
            except Exception:
                continue
        n = idea_service.save_ideas(drafts)
        self.out.setPlainText(f"Đã lưu {n} ý tưởng mới vào tab Ideas:\n" +
                              "\n".join(f"- {d.title}: {d.summary}" for d in drafts))
