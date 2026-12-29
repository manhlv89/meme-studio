import json
import shutil
from datetime import datetime
from pathlib import Path

from PIL import Image

from config.settings import settings
from src.core.database import session_scope
from src.core.models import (
    EXPORTED, GENERATION_FAILED, HUMAN_APPROVAL, READY_TO_PUBLISH, RENDER_FAILED, RENDERING,
    SCRIPT_APPROVED, SCRIPT_DRAFT, Channel, Project,
)
from src.core.schemas import Script
from src.services.render_service import render_script
from src.utils.file_manager import slugify


def set_status(project_id: int, status: str, error: str = "") -> None:
    with session_scope() as s:
        p = s.get(Project, project_id)
        p.status = status
        p.error = error


def approve_script(project_id: int) -> None:
    set_status(project_id, SCRIPT_APPROVED)


def render_project(project_id: int, progress=None) -> str:
    with session_scope() as s:
        p = s.get(Project, project_id)
        if p.status not in (SCRIPT_APPROVED, RENDER_FAILED, GENERATION_FAILED,
                            HUMAN_APPROVAL, READY_TO_PUBLISH):
            raise ValueError("Cần duyệt kịch bản trước khi render.")
        script = Script(**json.loads(p.script_json))
        ch = s.query(Channel).first()
        color, font = ch.brand_color, ch.font_path
        p.status = RENDERING
    out_dir = settings.output_dir / "drafts" / f"{project_id}-{slugify(script.title)}"
    try:
        video = render_script(script, color, font, out_dir, progress)
        thumb = out_dir / "thumbnail.jpg"
        # thumbnail = khung đầu của video, lấy từ cảnh đầu để khỏi gọi lại ffmpeg
        from src.services.render_service import compose_frame
        compose_frame(script.scenes[0].image_path, script.hook or script.title, color, font,
                      out_dir / "_thumb.png")
        Image.open(out_dir / "_thumb.png").convert("RGB").save(thumb, quality=90)
        (out_dir / "_thumb.png").unlink()
    except Exception as e:
        set_status(project_id, RENDER_FAILED, str(e))
        raise
    with session_scope() as s:
        p = s.get(Project, project_id)
        p.status = HUMAN_APPROVAL
        p.video_path = str(video)
        p.thumb_path = str(thumb)
        p.error = ""
    return str(video)


def approve_video(project_id: int) -> None:
    set_status(project_id, READY_TO_PUBLISH)


def reject_video(project_id: int) -> None:
    set_status(project_id, SCRIPT_DRAFT)


def export_package(project_id: int) -> str:
    """Gói đăng thủ công. Chỉ cho phép sau khi người dùng đã duyệt video."""
    with session_scope() as s:
        p = s.get(Project, project_id)
        if p.status not in (READY_TO_PUBLISH, EXPORTED):
            raise ValueError("Video chưa được duyệt.")
        script = Script(**json.loads(p.script_json))
        src = Path(p.video_path).parent
        dest = settings.output_dir / "approved" / (
            f"{datetime.now():%Y%m%d}-{project_id}-{slugify(script.title)}"
        )
        dest.mkdir(parents=True, exist_ok=True)
        for name in ("video.mp4", "thumbnail.jpg", "subtitles.srt"):
            if (src / name).exists():
                shutil.copy2(src / name, dest / name)
        text = script.caption + "\n\n" + " ".join(script.hashtags)
        (dest / "caption.txt").write_text(text, encoding="utf-8")
        (dest / "metadata.json").write_text(
            json.dumps(json.loads(script.model_dump_json()), ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        p.status = EXPORTED
        p.export_dir = str(dest)
        return str(dest)
