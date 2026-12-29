import json
import logging
import time

import httpx

from config.settings import settings
from src.providers.base import LLMProvider

log = logging.getLogger(__name__)


class OpenAICompatibleLLM(LLMProvider):
    def __init__(self, base_url: str, api_key: str, model: str, timeout: float = 90.0):
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        self.model = model
        self.timeout = timeout

    def complete_json(self, task: str, system: str, user: str) -> dict:
        payload = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            "response_format": {"type": "json_object"},
            "temperature": 1.0,
        }
        headers = {"Authorization": f"Bearer {self.api_key}"}
        last_err = None
        for attempt in range(3):
            try:
                r = httpx.post(
                    f"{self.base_url}/chat/completions",
                    json=payload,
                    headers=headers,
                    timeout=self.timeout,
                )
                r.raise_for_status()
                content = r.json()["choices"][0]["message"]["content"]
                return json.loads(content)
            except (httpx.HTTPError, KeyError, json.JSONDecodeError) as e:
                last_err = e
                log.warning("LLM lỗi lần %d: %s", attempt + 1, type(e).__name__)
                time.sleep(2 ** attempt)
        raise RuntimeError(f"LLM thất bại sau 3 lần thử: {last_err}")


class MockLLM(LLMProvider):
    """Dữ liệu mẫu offline khi chưa cấu hình LLM_API_KEY."""

    def complete_json(self, task: str, system: str, user: str) -> dict:
        if task == "ideas":
            return {
                "ideas": [
                    {"title": "Chiếc ví xin nghỉ việc", "pillar": "Hội thoại vô tri",
                     "summary": "Ví tiền đình công vì chủ tiêu quá nhiều."},
                    {"title": "Đồng hồ báo thức nổi giận", "pillar": "Hội thoại vô tri",
                     "summary": "Bị tắt 7 lần mỗi sáng nên nghỉ việc."},
                    {"title": "Não và trái tim họp lúc 2 giờ sáng", "pillar": "Gen Z relatable",
                     "summary": "Não muốn ngủ, tim muốn check online của crush."},
                    {"title": "Mèo làm giáo viên", "pillar": "Thế giới phi logic",
                     "summary": "Lớp học do mèo chủ nhiệm."},
                    {"title": "Định ngủ sớm nhưng lướt video", "pillar": "Gen Z relatable",
                     "summary": "10 giờ tối thành 4 giờ sáng."},
                ]
            }
        return {
            "title": "Chiếc ví xin nghỉ việc",
            "series": "Nếu đồ vật biết nói",
            "target_duration_seconds": 22,
            "hook": "Khi chiếc ví của bạn quyết định nói chuyện...",
            "scenes": [
                {"scene_number": 1, "duration_seconds": 3, "speaker": "narrator",
                 "visual_prompt": "Yellow wallet character with big eyes on a table",
                 "dialogue": "Khi chiếc ví của bạn quyết định nói chuyện...",
                 "subtitle": "Khi chiếc ví của bạn quyết định nói chuyện..."},
                {"scene_number": 2, "duration_seconds": 4, "speaker": "owner",
                 "visual_prompt": "Student happily holding salary",
                 "dialogue": "Lương vừa về, hôm nay ăn mừng!",
                 "subtitle": "Lương vừa về, hôm nay ăn mừng!"},
                {"scene_number": 3, "duration_seconds": 3, "speaker": "wallet",
                 "visual_prompt": "Wallet excited",
                 "dialogue": "Tuyệt vời! Chúng ta giàu rồi!",
                 "subtitle": "Tuyệt vời! Chúng ta giàu rồi!"},
                {"scene_number": 4, "duration_seconds": 4, "speaker": "owner",
                 "visual_prompt": "Bills piling up: rent, electricity, water, wifi",
                 "dialogue": "Để tao trả tiền nhà, điện, nước, mạng...",
                 "subtitle": "Để tao trả tiền nhà, điện, nước, mạng..."},
                {"scene_number": 5, "duration_seconds": 4, "speaker": "wallet",
                 "visual_prompt": "Wallet shocked, empty",
                 "dialogue": "Khoan! Tao chưa kịp tận hưởng cuộc đời!",
                 "subtitle": "Khoan! Tao chưa kịp tận hưởng cuộc đời!"},
                {"scene_number": 6, "duration_seconds": 3, "speaker": "narrator",
                 "visual_prompt": "Empty table, wallet gone",
                 "dialogue": "Ví đã đăng xuất.", "subtitle": "Ví đã đăng xuất."},
            ],
            "caption": "Ví tiền của bạn có còn sống không? 😭",
            "hashtags": ["#memesvietnam", "#haihuoc", "#vovitri"],
        }


def get_llm_provider() -> LLMProvider:
    if settings.llm_api_key:
        return OpenAICompatibleLLM(settings.llm_base_url, settings.llm_api_key, settings.llm_model)
    return MockLLM()
