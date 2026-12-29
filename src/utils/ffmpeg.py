import json
import subprocess
import sys
from typing import List

from config.settings import settings

_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0) if sys.platform == "win32" else 0


class FFmpegError(RuntimeError):
    pass


def _run(cmd: List[str]) -> str:
    try:
        p = subprocess.run(
            cmd, capture_output=True, text=True, encoding="utf-8",
            errors="replace", creationflags=_NO_WINDOW,
        )
    except FileNotFoundError:
        raise FFmpegError(
            f"Không tìm thấy '{cmd[0]}'. Hãy cài FFmpeg hoặc đặt FFMPEG_PATH/FFPROBE_PATH trong .env."
        )
    if p.returncode != 0:
        raise FFmpegError(f"{cmd[0]} lỗi:\n{p.stderr[-1500:]}")
    return p.stdout


def run_ffmpeg(args: List[str]) -> None:
    _run([settings.ffmpeg_path, "-y", "-hide_banner", "-loglevel", "error"] + args)


def probe(path: str) -> dict:
    out = _run([
        settings.ffprobe_path, "-v", "error", "-print_format", "json",
        "-show_format", "-show_streams", str(path),
    ])
    return json.loads(out)


def audio_duration(path: str) -> float:
    return float(probe(path)["format"]["duration"])


def check_tools() -> str:
    """Trả về chuỗi rỗng nếu ổn, ngược lại là thông báo lỗi."""
    try:
        _run([settings.ffmpeg_path, "-version"])
        _run([settings.ffprobe_path, "-version"])
        return ""
    except FFmpegError as e:
        return str(e)
