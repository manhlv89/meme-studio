import logging
from datetime import datetime, timedelta
from typing import Optional

from sqlalchemy import or_

from src.core.database import session_scope
from src.core.models import (
    GENERATION_FAILED, RENDER_FAILED, SCRIPT_APPROVED, Job, Project,
)

log = logging.getLogger(__name__)

MAX_ATTEMPTS = 3
BACKOFF_SECONDS = 10  # lần retry n chờ BACKOFF * 2^(n-1) giây
ACTIVE = ("QUEUED", "RUNNING")
ENQUEUEABLE = (SCRIPT_APPROVED, GENERATION_FAILED, RENDER_FAILED)


def enqueue_pipeline(project_id: int) -> int:
    with session_scope() as s:
        p = s.get(Project, project_id)
        if p.status not in ENQUEUEABLE:
            raise ValueError(f"Project đang ở trạng thái {p.status}. Cần duyệt kịch bản trước.")
        if s.query(Job).filter(Job.project_id == project_id, Job.status.in_(ACTIVE)).first():
            raise ValueError("Project đã có job đang chờ hoặc đang chạy.")
        job = Job(project_id=project_id, kind="PIPELINE")
        s.add(job)
        s.flush()
        return job.id


def enqueue_batch(limit: int = 5) -> int:
    """Đưa tối đa `limit` project đã duyệt kịch bản (cũ nhất trước) vào hàng đợi."""
    with session_scope() as s:
        ids = [pid for (pid,) in s.query(Project.id)
               .filter(Project.status == SCRIPT_APPROVED).order_by(Project.id).all()]
    count = 0
    for pid in ids:
        if count >= limit:
            break
        try:
            enqueue_pipeline(pid)
            count += 1
        except ValueError:
            continue
    return count


def retry_failed() -> int:
    with session_scope() as s:
        n = 0
        for job in s.query(Job).filter(Job.status == "FAILED").all():
            if s.get(Project, job.project_id).status not in ENQUEUEABLE:
                continue
            job.status, job.attempts, job.error, job.next_run_at = "QUEUED", 0, "", None
            n += 1
        return n


def recover_interrupted() -> None:
    """Job đang RUNNING khi app bị tắt đột ngột thì chạy lại."""
    with session_scope() as s:
        for job in s.query(Job).filter(Job.status == "RUNNING").all():
            job.status = "QUEUED"


def claim_next() -> Optional[int]:
    now = datetime.utcnow()
    with session_scope() as s:
        job = (s.query(Job)
               .filter(Job.status == "QUEUED",
                       or_(Job.next_run_at.is_(None), Job.next_run_at <= now))
               .order_by(Job.id).first())
        if job is None:
            return None
        job.status = "RUNNING"
        job.attempts += 1
        job.progress = 0
        return job.id


def _set_progress(job_id: int, value: int) -> None:
    with session_scope() as s:
        s.get(Job, job_id).progress = value


def execute(job_id: int) -> None:
    # import muộn để tránh vòng phụ thuộc khi nạp module
    from src.services import approval_service, asset_service

    with session_scope() as s:
        pid = s.get(Job, job_id).project_id
    try:
        asset_service.generate_assets(pid, lambda v: _set_progress(job_id, v // 2))
        approval_service.render_project(pid, lambda v: _set_progress(job_id, 50 + v // 2))
    except Exception as e:
        log.exception("Job %s lỗi", job_id)
        with session_scope() as s:
            job = s.get(Job, job_id)
            job.error = str(e)[:1500]
            if job.attempts >= MAX_ATTEMPTS:
                job.status = "FAILED"
                p = s.get(Project, pid)
                if p.status != RENDER_FAILED:
                    p.status = GENERATION_FAILED
                p.error = job.error
            else:
                job.status = "QUEUED"
                delay = BACKOFF_SECONDS * 2 ** (job.attempts - 1)
                job.next_run_at = datetime.utcnow() + timedelta(seconds=delay)
        return
    with session_scope() as s:
        job = s.get(Job, job_id)
        job.status, job.progress, job.error = "DONE", 100, ""
