import logging
import tempfile
from pathlib import Path
from typing import Callable, Optional

from PIL import Image, ImageDraw, ImageFont, ImageOps

from config.settings import settings
from src.core.schemas import Script
from src.utils import ffmpeg
from src.utils.subtitle import build_srt

log = logging.getLogger(__name__)

W, H, FPS = 1080, 1920, 30
FONT_CANDIDATES = [
    r"C:\Windows\Fonts\arialbd.ttf",
    r"C:\Windows\Fonts\segoeuib.ttf",
    "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
]


def _load_font(path: str, size: int) -> ImageFont.FreeTypeFont:
    for p in [path, settings.font_path] + FONT_CANDIDATES:
        if p and Path(p).exists():
            return ImageFont.truetype(p, size)
    return ImageFont.load_default()


def _wrap(draw, text, font, max_w):
    lines, cur = [], ""
    for word in text.split():
        test = f"{cur} {word}".strip()
        if draw.textlength(test, font=font) <= max_w or not cur:
            cur = test
        else:
            lines.append(cur)
            cur = word
    if cur:
        lines.append(cur)
    return lines


def _draw_subtitle(img: Image.Image, subtitle: str, font_path: str) -> None:
    if not subtitle:
        return
    draw = ImageDraw.Draw(img)
    font = _load_font(font_path, 72)
    lines = _wrap(draw, subtitle, font, W - 160)[:3]
    line_h = 90
    y = int(H * 0.68) - (len(lines) * line_h) // 2
    for line in lines:
        w = draw.textlength(line, font=font)
        draw.text(((W - w) / 2, y), line, font=font, fill="white",
                  stroke_width=6, stroke_fill="black")
        y += line_h


def compose_frame(image_path: Optional[str], subtitle: str, brand_color: str,
                  font_path: str, out_path: Path) -> None:
    if image_path and Path(image_path).exists():
        img = Image.open(image_path).convert("RGB")
        img = ImageOps.fit(img, (W, H), Image.LANCZOS)
    else:
        img = Image.new("RGB", (W, H), brand_color)
    _draw_subtitle(img, subtitle, font_path)
    img.save(out_path)


def subtitle_overlay(subtitle: str, font_path: str, out_path: Path) -> None:
    """PNG trong suốt chỉ chứa phụ đề, để chồng lên clip video."""
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    _draw_subtitle(img, subtitle, font_path)
    img.save(out_path)


def render_script(script: Script, brand_color: str, font_path: str, out_dir: Path,
                  progress: Optional[Callable[[int], None]] = None) -> Path:
    """Render MP4 1080x1920. Mỗi cảnh = 1 khung hình (ảnh + phụ đề) + audio tuỳ chọn."""
    err = ffmpeg.check_tools()
    if err:
        raise ffmpeg.FFmpegError(err)
    out_dir.mkdir(parents=True, exist_ok=True)
    scenes = script.scenes
    durations = []
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        clips = []
        for i, sc in enumerate(scenes):
            dur = sc.duration_seconds
            has_audio = bool(sc.audio_path and Path(sc.audio_path).exists())
            if has_audio:
                dur = max(dur, ffmpeg.audio_duration(sc.audio_path) + 0.2)
            durations.append(dur)
            clip = tmp / f"clip{i}.mp4"
            text = sc.subtitle or sc.dialogue
            audio_in = (["-i", sc.audio_path] if has_audio
                        else ["-f", "lavfi", "-i", "anullsrc=r=44100:cl=stereo"])
            audio_args = ["-af", "apad,aresample=44100", "-ac", "2",
                          "-c:a", "aac", "-b:a", "192k"]
            if sc.video_path and Path(sc.video_path).exists():
                # Clip chuyển động + phụ đề chồng lên. tpad giữ khung cuối nếu clip ngắn hơn.
                overlay = tmp / f"sub{i}.png"
                subtitle_overlay(text, font_path, overlay)
                args = [
                    "-i", sc.video_path, "-i", str(overlay), *audio_in,
                    "-filter_complex",
                    f"[0:v]scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},"
                    f"fps={FPS},tpad=stop_mode=clone:stop_duration={dur:.3f}[bg];"
                    "[bg][1:v]overlay=0:0,format=yuv420p[v]",
                    "-map", "[v]", "-map", "2:a",
                    "-t", f"{dur:.3f}", "-c:v", "libx264", "-r", str(FPS),
                    *audio_args, str(clip),
                ]
            else:
                frame = tmp / f"frame{i}.png"
                compose_frame(sc.image_path, text, brand_color, font_path, frame)
                args = [
                    "-loop", "1", "-framerate", str(FPS), "-i", str(frame), *audio_in,
                    "-t", f"{dur:.3f}", "-map", "0:v", "-map", "1:a",
                    "-c:v", "libx264", "-pix_fmt", "yuv420p", "-r", str(FPS),
                    *audio_args, "-shortest", str(clip),
                ]
            ffmpeg.run_ffmpeg(args)
            clips.append(clip)
            if progress:
                progress(int((i + 1) / len(scenes) * 90))

        listing = tmp / "list.txt"
        listing.write_text(
            "\n".join(f"file '{c.as_posix()}'" for c in clips), encoding="utf-8"
        )
        out = out_dir / "video.mp4"
        ffmpeg.run_ffmpeg([
            "-f", "concat", "-safe", "0", "-i", str(listing),
            "-c", "copy", "-movflags", "+faststart", str(out),
        ])
    srt = build_srt([s.subtitle or s.dialogue for s in scenes], durations)
    (out_dir / "subtitles.srt").write_text(srt, encoding="utf-8")

    info = ffmpeg.probe(str(out))
    v = next(s for s in info["streams"] if s["codec_type"] == "video")
    if (v["width"], v["height"]) != (W, H):
        raise ffmpeg.FFmpegError(f"Kích thước không hợp lệ: {v['width']}x{v['height']}")
    if progress:
        progress(100)
    return out
