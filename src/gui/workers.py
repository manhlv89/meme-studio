from PySide6.QtCore import QThread, Signal


class Worker(QThread):
    """Chạy hàm nặng (LLM, FFmpeg) ngoài GUI thread."""

    progress = Signal(int)
    done = Signal(object)
    failed = Signal(str)

    def __init__(self, fn, *args, with_progress=False):
        super().__init__()
        self.fn, self.args, self.with_progress = fn, args, with_progress

    def run(self):
        try:
            if self.with_progress:
                result = self.fn(*self.args, progress=self.progress.emit)
            else:
                result = self.fn(*self.args)
            self.done.emit(result)
        except Exception as e:  # hiển thị lỗi cho người dùng
            self.failed.emit(str(e))
