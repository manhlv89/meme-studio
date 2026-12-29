import sys

from PySide6.QtWidgets import QApplication

from src.core.database import init_db
from src.utils.logging_config import setup_logging


def main() -> int:
    setup_logging()
    init_db()
    from src.gui.main_window import MainWindow  # import sau init_db

    app = QApplication(sys.argv)
    from src.core.job_runner import JobRunner, PublishRunner

    runners = [JobRunner(), PublishRunner()]
    for r in runners:
        r.start()
    window = MainWindow()
    window.show()
    code = app.exec()
    for r in runners:
        r.stop()
    return code


if __name__ == "__main__":
    sys.exit(main())
