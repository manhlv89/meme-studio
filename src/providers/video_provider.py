from pathlib import Path
from typing import Optional

from src.providers.base import VideoProvider
from src.utils import ffmpeg

FPS = 30


class MotionVideoProvider(VideoProvider):
    """Biến ảnh tĩnh thành clip 9:16 có zoom chậm (Ken Burns) bằng FFmpeg.

    Đây là animation cục bộ, không phải mô hình text-to-video. Muốn dùng dịch vụ
    video AI thật, viết thêm một VideoProvider gọi API của nhà cung cấp đó.
    """

    def generate_video(self, prompt: str, output_path: str,
                       image_path: Optional[str] = None, duration: float = 4.0) -> str:
        if not image_path:
            raise ValueError("MotionVideoProvider cần ảnh nguồn.")
        frames = max(1, int(duration * FPS))
        vf = (
            "scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,"
            "scale=1620:2880,"
            f"zoompan=z='1+0.2*on/{frames}':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)'"
            f":d={frames}:s=1080x1920:fps={FPS},format=yuv420p"
        )
        out = Path(output_path)
        out.parent.mkdir(parents=True, exist_ok=True)
        ffmpeg.run_ffmpeg([
            "-i", image_path, "-vf", vf, "-t", f"{duration:.3f}",
            "-c:v", "libx264", "-r", str(FPS), "-an", str(out),
        ])
        return str(out)


def get_video_provider() -> VideoProvider:
    return MotionVideoProvider()
