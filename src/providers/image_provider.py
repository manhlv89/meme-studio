import base64
from pathlib import Path

from PIL import Image, ImageDraw

from config.settings import settings
from src.providers.base import ImageProvider
from src.providers.http_utils import request_with_retry


class OpenAICompatibleImage(ImageProvider):
    def __init__(self, base_url: str, api_key: str, model: str, size: str):
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        self.model = model
        self.size = size

    def generate_image(self, prompt: str, output_path: str) -> str:
        r = request_with_retry(
            "POST", f"{self.base_url}/images/generations",
            headers={"Authorization": f"Bearer {self.api_key}"},
            json={"model": self.model, "prompt": prompt, "size": self.size, "n": 1},
        )
        item = r.json()["data"][0]
        if item.get("b64_json"):
            data = base64.b64decode(item["b64_json"])
        elif item.get("url"):
            data = request_with_retry("GET", item["url"]).content
        else:
            raise RuntimeError("Provider ảnh không trả về dữ liệu ảnh.")
        out = Path(output_path)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_bytes(data)
        return str(out)


class MockImage(ImageProvider):
    """Ảnh placeholder offline khi chưa cấu hình provider ảnh."""

    def generate_image(self, prompt: str, output_path: str) -> str:
        from src.services.render_service import W, H, _load_font, _wrap

        img = Image.new("RGB", (W, H), "#E8F54A")
        draw = ImageDraw.Draw(img)
        font = _load_font("", 48)
        y = H // 2 - 150
        for line in _wrap(draw, "[PLACEHOLDER] " + prompt, font, W - 200)[:6]:
            draw.text((100, y), line, font=font, fill="black")
            y += 64
        out = Path(output_path)
        out.parent.mkdir(parents=True, exist_ok=True)
        img.save(out)
        return str(out)


def get_image_provider() -> ImageProvider:
    key = settings.image_api_key or settings.llm_api_key
    if key:
        base = settings.image_base_url or settings.llm_base_url
        return OpenAICompatibleImage(base, key, settings.image_model, settings.image_size)
    return MockImage()
