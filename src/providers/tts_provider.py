import wave
from pathlib import Path

from config.settings import settings
from src.providers.base import TTSProvider
from src.providers.http_utils import request_with_retry


class OpenAICompatibleTTS(TTSProvider):
    def __init__(self, base_url: str, api_key: str, model: str):
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        self.model = model

    def synthesize(self, text: str, voice_id: str, output_path: str) -> str:
        r = request_with_retry(
            "POST", f"{self.base_url}/audio/speech",
            headers={"Authorization": f"Bearer {self.api_key}"},
            json={"model": self.model, "input": text, "voice": voice_id,
                  "response_format": "mp3"},
        )
        out = Path(output_path).with_suffix(".mp3")
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_bytes(r.content)
        return str(out)


class MockTTS(TTSProvider):
    """File WAV im lặng, độ dài ước lượng theo số ký tự. Dùng để chạy thử pipeline."""

    def synthesize(self, text: str, voice_id: str, output_path: str) -> str:
        out = Path(output_path).with_suffix(".wav")
        out.parent.mkdir(parents=True, exist_ok=True)
        rate = 22050
        seconds = max(1.0, len(text) * 0.06)
        with wave.open(str(out), "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(rate)
            w.writeframes(b"\x00\x00" * int(rate * seconds))
        return str(out)


def get_tts_provider() -> TTSProvider:
    key = settings.tts_api_key or settings.llm_api_key
    if key:
        base = settings.tts_base_url or settings.llm_base_url
        return OpenAICompatibleTTS(base, key, settings.tts_model)
    return MockTTS()
