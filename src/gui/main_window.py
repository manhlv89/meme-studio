from PySide6.QtWidgets import QHBoxLayout, QListWidget, QMainWindow, QStackedWidget, QWidget

from src.gui.dashboard_page import DashboardPage
from src.gui.ideas_page import IdeasPage
from src.gui.analytics_page import AnalyticsPage
from src.gui.publish_page import PublishPage
from src.gui.queue_page import QueuePage
from src.gui.render_page import RenderPage
from src.gui.script_page import ScriptPage
from src.gui.setup_page import SetupPage


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Meme Studio — NÃO CÁ VÀNG")
        self.resize(1200, 760)
        self.dashboard = DashboardPage()
        self.setup = SetupPage()
        self.ideas = IdeasPage()
        self.script = ScriptPage()
        self.queue = QueuePage()
        self.render = RenderPage()
        self.publish = PublishPage()
        self.analytics = AnalyticsPage()
        pages = [("Dashboard", self.dashboard), ("Channel Setup", self.setup),
                 ("Ideas", self.ideas), ("Scripts & Assets", self.script),
                 ("Job Queue", self.queue), ("Render & Export", self.render),
                 ("Publish Center", self.publish), ("Analytics", self.analytics)]
        nav = QListWidget()
        self.stack = QStackedWidget()
        for name, page in pages:
            nav.addItem(name)
            self.stack.addWidget(page)
        nav.currentRowChanged.connect(self._go)
        root = QWidget()
        lay = QHBoxLayout(root)
        lay.addWidget(nav, 1)
        lay.addWidget(self.stack, 5)
        self.setCentralWidget(root)
        self.nav = nav
        nav.setCurrentRow(0)
        self.ideas.project_created.connect(self._open_script)

    def _go(self, i):
        page = self.stack.widget(i)
        if page is self.dashboard:
            page.refresh()
        elif page is self.script:
            page.reload_list(select=page.pid)
        elif page is self.render:
            page.reload()
        elif page is self.publish:
            page.reload()
        elif page is self.analytics:
            page.refresh()
        elif page is self.queue:
            self.stack.setCurrentIndex(i)
            page.refresh()
        self.stack.setCurrentIndex(i)

    def _open_script(self, pid):
        self.script.open_project(pid)
        self.nav.setCurrentRow(3)
