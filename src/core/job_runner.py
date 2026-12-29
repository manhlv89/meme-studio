import logging
import threading

from src.core import job_queue

log = logging.getLogger(__name__)


class JobRunner(threading.Thread):
    """Chạy lần lượt từng job nền (một job tại một thời điểm) để tránh quá tải API và FFmpeg."""

    def __init__(self):
        super().__init__(daemon=True)
        self._stop_event = threading.Event()

    def stop(self) -> None:
        self._stop_event.set()

    def run(self) -> None:
        job_queue.recover_interrupted()
        while not self._stop_event.is_set():
            try:
                job_id = job_queue.claim_next()
                if job_id is None:
                    self._stop_event.wait(2.0)
                    continue
                job_queue.execute(job_id)
            except Exception:
                log.exception("JobRunner lỗi")
                self._stop_event.wait(5.0)


class PublishRunner(threading.Thread):
    """Luồng riêng cho đăng bài, để render dài không làm trễ lịch đăng.

    Mỗi 15 giây: gửi các bài đến hạn và hỏi trạng thái các bài đang xử lý.
    Mỗi 6 giờ: đồng bộ số liệu từ API."""

    METRICS_EVERY = 6 * 3600

    def __init__(self):
        super().__init__(daemon=True)
        self._stop_event = threading.Event()

    def stop(self) -> None:
        self._stop_event.set()

    def run(self) -> None:
        from src.services import publish_service

        publish_service.recover_interrupted_posts()
        last_metrics = 0.0
        import time
        while not self._stop_event.is_set():
            try:
                publish_service.process_due_posts()
                if time.time() - last_metrics > self.METRICS_EVERY:
                    last_metrics = time.time()
                    publish_service.sync_metrics()
            except Exception:
                log.exception("PublishRunner lỗi")
            self._stop_event.wait(15.0)
