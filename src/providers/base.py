from abc import ABC, abstractmethod
from typing import Optional


class LLMProvider(ABC):
    @abstractmethod
    def complete_json(self, task: str, system: str, user: str) -> dict:
        """Trả về dict JSON. `task` là "ideas" hoặc "script" (dùng cho provider mẫu)."""
        raise NotImplementedError


class ImageProvider(ABC):
    @abstractmethod
    def generate_image(self, prompt: str, output_path: str) -> str:
        raise NotImplementedError


class TTSProvider(ABC):
    @abstractmethod
    def synthesize(self, text: str, voice_id: str, output_path: str) -> str:
        raise NotImplementedError


class VideoProvider(ABC):
    @abstractmethod
    def generate_video(self, prompt: str, output_path: str,
                       image_path: Optional[str] = None, duration: float = 4.0) -> str:
        """Tạo clip cho một cảnh. `image_path` là ảnh nguồn (image-to-video)."""
        raise NotImplementedError
