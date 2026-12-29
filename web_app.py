"""Meme Studio Web: giao diện trình duyệt dùng lại services của bản desktop.

Chạy: python web_app.py  ->  http://127.0.0.1:8000
Chỉ lắng nghe localhost vì app chưa có đăng nhập.
"""
import json
from contextlib import asynccontextmanager
from pathlib import Path
from typing import List, Optional

import uvicorn
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field, ValidationError

from src.core import job_queue
from src.core.database import init_db, session_scope
from src.core.job_runner import JobRunner
from src.core.models import Channel, Idea, Job, Project
from src.core.schemas import Script
from src.services import approval_service, idea_service, script_service
from src.utils.logging_config import setup_logging

STATIC = Path(__file__).resolve().parent / "src" / "web" / "static"


@asynccontextmanager
async def lifespan(app: FastAPI):
    setup_logging()
    init_db()
    runner = JobRunner()
    runner.start()
    yield
    runner.stop()


app = FastAPI(title="Meme Studio Web", lifespan=lifespan)


def _err(e: Exception, code: int = 400):
    raise HTTPException(code, str(e))


# ---------- Channel ----------
CHANNEL_FIELDS = ["name", "description", "language", "audience", "brand_color",
                  "font_path", "target_duration_seconds", "default_cta", "default_hashtags"]


class ChannelIn(BaseModel):
    name: str = ""
    description: str = ""
    language: str = "vi-VN"
    audience: str = ""
    brand_color: str = Field("#E8F54A", pattern=r"^#[0-9A-Fa-f]{6}$")
    font_path: str = ""
    target_duration_seconds: int = Field(22, ge=5, le=90)
    default_cta: str = ""
    default_hashtags: str = ""


@app.get("/api/channel")
def get_channel():
    with session_scope() as s:
        ch = s.query(Channel).first()
        return {f: getattr(ch, f) for f in CHANNEL_FIELDS}


@app.put("/api/channel")
def put_channel(body: ChannelIn):
    with session_scope() as s:
        ch = s.query(Channel).first()
        for f in CHANNEL_FIELDS:
            setattr(ch, f, getattr(body, f))
    return {"ok": True}


# ---------- Dashboard ----------
@app.get("/api/dashboard")
def dashboard():
    with session_scope() as s:
        by_status = {}
        for p in s.query(Project).all():
            by_status[p.status] = by_status.get(p.status, 0) + 1
        return {
            "ideas": s.query(Idea).count(),
            "ideas_new": s.query(Idea).filter(Idea.status == "NEW").count(),
            "projects": by_status,
            "jobs_active": s.query(Job).filter(Job.status.in_(job_queue.ACTIVE)).count(),
            "jobs_failed": s.query(Job).filter(Job.status == "FAILED").count(),
        }


# ---------- Ideas ----------
class GenerateIn(BaseModel):
    pillar: str = idea_service.PILLARS[0]
    topic: str = ""
    count: int = Field(5, ge=1, le=10)
    level: str = "vừa"


@app.get("/api/meta")
def meta():
    return {"pillars": idea_service.PILLARS, "levels": idea_service.LEVELS}


@app.get("/api/ideas")
def list_ideas():
    with session_scope() as s:
        return [{"id": i.id, "title": i.title, "pillar": i.pillar, "summary": i.summary,
                 "status": i.status}
                for i in s.query(Idea).order_by(Idea.id.desc()).all()]


@app.post("/api/ideas/generate")
def generate_ideas(body: GenerateIn):
    try:
        drafts = idea_service.generate_ideas(body.pillar, body.topic, body.count, body.level)
        saved = idea_service.save_ideas(drafts)
    except Exception as e:
        _err(e, 502)
    return {"generated": len(drafts), "saved": saved}


@app.post("/api/ideas/{idea_id}/script")
def idea_to_script(idea_id: int):
    with session_scope() as s:
        if s.get(Idea, idea_id) is None:
            raise HTTPException(404, "Không tìm thấy ý tưởng")
    try:
        return {"project_id": script_service.create_project_from_idea(idea_id)}
    except (ValidationError, ValueError) as e:
        _err(e, 502)
    except Exception as e:
        _err(e, 502)


# ---------- Projects / Scripts ----------
def _project_dict(p: Project) -> dict:
    return {"id": p.id, "title": p.title, "status": p.status, "error": p.error,
            "has_video": bool(p.video_path and Path(p.video_path).exists()),
            "has_thumb": bool(p.thumb_path and Path(p.thumb_path).exists()),
            "export_dir": p.export_dir,
            "updated_at": p.updated_at.isoformat() if p.updated_at else None}


def _get_project(project_id: int) -> Project:
    with session_scope() as s:
        p = s.get(Project, project_id)
        if p is None:
            raise HTTPException(404, "Không tìm thấy project")
        return p


@app.get("/api/projects")
def list_projects():
    with session_scope() as s:
        return [_project_dict(p) for p in s.query(Project).order_by(Project.id.desc()).all()]


@app.get("/api/projects/{project_id}/script")
def get_script(project_id: int):
    _get_project(project_id)
    return json.loads(script_service.load_script(project_id).model_dump_json())


@app.put("/api/projects/{project_id}/script")
def put_script(project_id: int, script: Script):
    p = _get_project(project_id)
    if p.status not in ("SCRIPT_DRAFT",):
        raise HTTPException(409, f"Không sửa được khi project ở trạng thái {p.status}")
    script_service.save_script(project_id, script)
    return {"ok": True}


def _action(fn, project_id: int):
    _get_project(project_id)
    try:
        fn(project_id)
    except ValueError as e:
        _err(e, 409)
    return {"ok": True}


@app.post("/api/projects/{project_id}/approve-script")
def approve_script(project_id: int):
    return _action(approval_service.approve_script, project_id)


@app.post("/api/projects/{project_id}/enqueue")
def enqueue(project_id: int):
    return _action(job_queue.enqueue_pipeline, project_id)


@app.post("/api/projects/{project_id}/approve-video")
def approve_video(project_id: int):
    p = _get_project(project_id)
    if p.status != "HUMAN_APPROVAL":
        raise HTTPException(409, "Video chưa render xong hoặc đã được xử lý")
    return _action(approval_service.approve_video, project_id)


@app.post("/api/projects/{project_id}/reject-video")
def reject_video(project_id: int):
    p = _get_project(project_id)
    if p.status != "HUMAN_APPROVAL":
        raise HTTPException(409, "Video không ở trạng thái chờ duyệt")
    return _action(approval_service.reject_video, project_id)


@app.post("/api/projects/{project_id}/export")
def export(project_id: int):
    _get_project(project_id)
    try:
        return {"dir": approval_service.export_package(project_id)}
    except ValueError as e:
        _err(e, 409)


@app.get("/api/projects/{project_id}/video")
def video(project_id: int):
    p = _get_project(project_id)
    if not p.video_path or not Path(p.video_path).exists():
        raise HTTPException(404, "Chưa có video")
    return FileResponse(p.video_path, media_type="video/mp4")


@app.get("/api/projects/{project_id}/thumbnail")
def thumbnail(project_id: int):
    p = _get_project(project_id)
    if not p.thumb_path or not Path(p.thumb_path).exists():
        raise HTTPException(404, "Chưa có thumbnail")
    return FileResponse(p.thumb_path, media_type="image/jpeg")


# ---------- Queue ----------
@app.get("/api/jobs")
def jobs():
    with session_scope() as s:
        titles = {p.id: p.title for p in s.query(Project).all()}
        return [{"id": j.id, "project_id": j.project_id,
                 "title": titles.get(j.project_id, ""), "status": j.status,
                 "attempts": j.attempts, "max_attempts": job_queue.MAX_ATTEMPTS,
                 "progress": j.progress, "error": j.error}
                for j in s.query(Job).order_by(Job.id.desc()).limit(100).all()]


@app.post("/api/queue/batch")
def batch():
    return {"queued": job_queue.enqueue_batch(5)}


@app.post("/api/queue/retry")
def retry():
    return {"requeued": job_queue.retry_failed()}


# ---------- Static ----------
@app.get("/")
def index():
    return FileResponse(STATIC / "index.html")


if __name__ == "__main__":
    uvicorn.run(app, host="127.0.0.1", port=8000)
