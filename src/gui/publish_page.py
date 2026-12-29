from datetime import datetime

from PySide6.QtCore import QDateTime, QTimer
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QDateTimeEdit, QGroupBox, QHBoxLayout, QInputDialog, QLabel,
    QLineEdit, QMessageBox, QPlainTextEdit, QPushButton, QTableWidget, QTableWidgetItem,
    QVBoxLayout, QWidget,
)

from src.core.database import session_scope
from src.core.models import EXPORTED, PUBLISHED, READY_TO_PUBLISH, Project
from src.core.schemas import Script
from src.gui.workers import Worker
from src.services import publish_service
import json

COLS = ["Post", "Video", "Nền tảng", "Tài khoản", "Hiển thị", "Giờ đăng", "Trạng thái", "URL", "Lỗi"]


class PublishPage(QWidget):
    def __init__(self):
        super().__init__()
        lay = QVBoxLayout(self)

        acc_box = QGroupBox("Tài khoản (OAuth)")
        acc_lay = QHBoxLayout(acc_box)
        self.acc_label = QLabel()
        self.acc_label.setWordWrap(True)
        acc_lay.addWidget(self.acc_label, 1)
        self.btn_tt = QPushButton("Kết nối TikTok")
        self.btn_tt.clicked.connect(lambda: self.connect("tiktok"))
        self.btn_ig = QPushButton("Kết nối Instagram")
        self.btn_ig.clicked.connect(lambda: self.connect("instagram"))
        btn_dc = QPushButton("Ngắt kết nối…")
        btn_dc.clicked.connect(self.disconnect)
        for b in (self.btn_tt, self.btn_ig, btn_dc):
            acc_lay.addWidget(b)
        lay.addWidget(acc_box)

        form = QGroupBox("Lên lịch đăng")
        f = QVBoxLayout(form)
        row1 = QHBoxLayout()
        self.project = QComboBox()
        self.project.currentIndexChanged.connect(self._project_changed)
        self.account = QComboBox()
        self.account.currentIndexChanged.connect(self._account_changed)
        self.privacy = QComboBox()
        row1.addWidget(self.project, 2)
        row1.addWidget(self.account, 2)
        row1.addWidget(self.privacy, 1)
        f.addLayout(row1)
        self.caption = QPlainTextEdit()
        self.caption.setFixedHeight(70)
        f.addWidget(self.caption)
        row2 = QHBoxLayout()
        self.now_check = QCheckBox("Đăng ngay")
        self.when = QDateTimeEdit(QDateTime.currentDateTime().addSecs(3600))
        self.when.setCalendarPopup(True)
        self.when.setDisplayFormat("dd/MM/yyyy HH:mm")
        self.now_check.toggled.connect(lambda c: self.when.setEnabled(not c))
        sched = QPushButton("Lên lịch")
        sched.clicked.connect(self.schedule)
        row2.addWidget(self.now_check)
        row2.addWidget(self.when)
        row2.addWidget(sched)
        f.addLayout(row2)
        lay.addWidget(form)

        self.table = QTableWidget(0, len(COLS))
        self.table.setHorizontalHeaderLabels(COLS)
        self.table.horizontalHeader().setStretchLastSection(True)
        lay.addWidget(self.table)

        row3 = QHBoxLayout()
        for text, fn in [("Hủy bài đã lên lịch", self.cancel), ("Thử lại bài lỗi", self.retry),
                         ("Ghi nhận đăng thủ công…", self.manual)]:
            b = QPushButton(text)
            b.clicked.connect(fn)
            row3.addWidget(b)
        lay.addLayout(row3)

        self.timer = QTimer(self)
        self.timer.timeout.connect(self.refresh_table)
        self.timer.start(5000)
        self.reload()

    # ---- dữ liệu ----
    def reload(self):
        self._accounts = publish_service.list_accounts()
        self.acc_label.setText(
            "\n".join(f"{a['platform']}: {a['name']}" for a in self._accounts)
            or "Chưa kết nối tài khoản nào. Cần khai báo app trong .env trước (xem README).")
        self.account.blockSignals(True)
        self.account.clear()
        for a in self._accounts:
            self.account.addItem(f"{a['platform']} — {a['name']}", a["id"])
        self.account.blockSignals(False)
        self._account_changed()

        self.project.blockSignals(True)
        self.project.clear()
        with session_scope() as s:
            for p in s.query(Project).filter(
                    Project.status.in_((READY_TO_PUBLISH, EXPORTED, PUBLISHED))).order_by(Project.id.desc()):
                self.project.addItem(f"#{p.id} {p.title}", p.id)
        self.project.blockSignals(False)
        self._project_changed()
        self.refresh_table()

    def _account_changed(self):
        self.privacy.clear()
        idx = self.account.currentIndex()
        if idx >= 0:
            self.privacy.addItems(publish_service.privacy_options(self._accounts[idx]["platform"]))

    def _project_changed(self):
        pid = self.project.currentData()
        if pid is None:
            self.caption.setPlainText("")
            return
        with session_scope() as s:
            script = Script(**json.loads(s.get(Project, pid).script_json))
        self.caption.setPlainText((script.caption + "\n" + " ".join(script.hashtags)).strip())

    def refresh_table(self):
        if not self.isVisible():
            return
        posts = publish_service.list_posts()
        self.table.setRowCount(len(posts))
        for r, p in enumerate(posts):
            when = p["scheduled_at"].strftime("%d/%m %H:%M") if p["scheduled_at"] else ""
            vals = [str(p["id"]), p["project"], p["platform"], p["account"], p["privacy"], when,
                    p["status"], p["url"], p["error"]]
            for c, v in enumerate(vals):
                self.table.setItem(r, c, QTableWidgetItem(v))

    def _selected_post(self):
        r = self.table.currentRow()
        if r < 0:
            QMessageBox.warning(self, "Meme Studio", "Hãy chọn một dòng trong bảng.")
            return None
        return int(self.table.item(r, 0).text())

    # ---- thao tác ----
    def connect(self, platform: str):
        self.btn_tt.setEnabled(False)
        self.btn_ig.setEnabled(False)
        QMessageBox.information(self, "Meme Studio",
                                "Trình duyệt sẽ mở để bạn đăng nhập và cấp quyền. Có tối đa 3 phút.")
        self.w = Worker(publish_service.connect_account, platform)
        self.w.done.connect(self._connected)
        self.w.failed.connect(self._connect_failed)
        self.w.start()

    def _enable_connect(self):
        self.btn_tt.setEnabled(True)
        self.btn_ig.setEnabled(True)

    def _connected(self, n):
        self._enable_connect()
        self.reload()
        QMessageBox.information(self, "Meme Studio", f"Đã kết nối {n} tài khoản.")

    def _connect_failed(self, msg):
        self._enable_connect()
        QMessageBox.critical(self, "Kết nối thất bại", msg)

    def disconnect(self):
        if not self._accounts:
            return
        names = [f"{a['platform']} — {a['name']}" for a in self._accounts]
        choice, ok = QInputDialog.getItem(self, "Ngắt kết nối", "Chọn tài khoản:", names, 0, False)
        if ok:
            publish_service.disconnect_account(self._accounts[names.index(choice)]["id"])
            self.reload()

    def schedule(self):
        pid, acc = self.project.currentData(), self.account.currentData()
        if pid is None or acc is None:
            QMessageBox.warning(self, "Meme Studio", "Cần chọn video đã duyệt và tài khoản đã kết nối.")
            return
        when = None if self.now_check.isChecked() else self.when.dateTime().toPython()
        if when is not None and when < datetime.now():
            QMessageBox.warning(self, "Meme Studio", "Giờ đăng đã qua. Hãy chọn thời điểm trong tương lai hoặc 'Đăng ngay'.")
            return
        if QMessageBox.question(
                self, "Xác nhận",
                f"Đăng video này lên tài khoản đã chọn ({self.privacy.currentText()}) "
                f"{'ngay bây giờ' if when is None else 'lúc ' + when.strftime('%d/%m/%Y %H:%M')}?"
                "\nBạn đã xem và duyệt video này.") != QMessageBox.Yes:
            return
        try:
            publish_service.schedule_post(pid, acc, self.caption.toPlainText(),
                                          self.privacy.currentText(), when)
        except Exception as e:
            QMessageBox.critical(self, "Lỗi", str(e))
            return
        self.refresh_table()

    def _run(self, fn):
        pid = self._selected_post()
        if pid is None:
            return
        try:
            fn(pid)
        except Exception as e:
            QMessageBox.critical(self, "Lỗi", str(e))
        self.refresh_table()

    def cancel(self):
        self._run(publish_service.cancel_post)

    def retry(self):
        self._run(publish_service.retry_post)

    def manual(self):
        pid = self.project.currentData()
        if pid is None:
            return
        url, ok = QInputDialog.getText(self, "Đăng thủ công", "Dán URL bài đã đăng:")
        if ok and url.strip():
            try:
                publish_service.record_manual_post(pid, url)
            except Exception as e:
                QMessageBox.critical(self, "Lỗi", str(e))
            self.refresh_table()
