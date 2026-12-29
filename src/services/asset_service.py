import logging
from pathlib import Path
from typing import Callable, Optional

from config.settings import settings
from src.providers.image_provider import get_image_provider
from src.providers.tts_provider import get_tts_provider
from src.providers.video_provider import get_video_provider
from src.services import script_service
from src.utils import ffmpeg

log = logging.getLogger(__name__)


def _exists(p: Optional[str]) -> bool:
    return bool(p) and Path(p).exists()


def generate_assets(project_id: int, progress: Optional[Callable[[int], None]] = None) -> None:
    """Tạo ảnh, giọng đọc và clip chuyển động cho các cảnh còn thiếu.

    Asset đã có (nhập tay hoặc tạo ở lần chạy trước) được giữ nguyên, nên job
    retry chỉ làm tiếp phần còn lại. Script được lưu sau mỗi cảnh.
    """
    script = script_service.load_script(project_id)
    image_p, tts_p, video_p = get_image_provider(), get_tts_provider(), get_video_provider()
    base = settings.data_dir / "projects" / str(project_id) / "assets"
    voices = [v.strip() for v in settings.tts_voices.split(",") if v.strip()] or ["alloy"]
    speakers: dict = {}
    total = len(script.scenes)

    for i, sc in enumerate(script.scenes):
        tag = f"scene{sc.scene_number:02d}"
        voice = voices[speakers.setdefault(sc.speaker, len(speakers)) % len(voices)]

        if not _exists(sc.image_path):
            prompt = settings.image_style_prefix + sc.visual_prompt
            sc.image_path = image_p.generate_image(prompt, str(base / f"{tag}.png"))
            sc.video_path = None  # ảnh mới thì clip cũ không còn đúng

        if not _exists(sc.audio_path) and sc.dialogue.strip():
            sc.audio_path = tts_p.synthesize(sc.dialogue, voice, str(base / f"{tag}.mp3"))

        if settings.motion_enabled and not _exists(sc.video_path):
            dur = sc.duration_seconds
            if _exists(sc.audio_path):
                dur = max(dur, ffmpeg.audio_duration(sc.audio_path) + 0.2)
            sc.video_path = video_p.generate_video(
                sc.visual_prompt, str(base / f"{tag}.mp4"),
                image_path=sc.image_path, duration=dur,
            )

        script_service.save_script(project_id, script)
        log.info("Project %s: xong asset cảnh %s", project_id, sc.scene_number)
        if progress:
            progress(int((i + 1) / total * 100))
