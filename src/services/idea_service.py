from typing import List

from pydantic import ValidationError

from src.core.database import session_scope
from src.core.models import Channel, Idea
from src.core.schemas import IdeaDraft
from src.providers.llm_provider import get_llm_provider

PILLARS = [
    "Hội thoại vô tri", "Thế giới phi logic", "Gen Z relatable",
    "Bản tin vô tri", "Meme reaction", "Tương tác cộng đồng",
]
LEVELS = ["nhẹ", "vừa", "phi lý"]


def generate_ideas(pillar: str, topic: str, count: int, level: str) -> List[IdeaDraft]:
    with session_scope() as s:
        ch = s.query(Channel).first()
        channel_desc = f"{ch.name}: {ch.description}. Khán giả: {ch.audience}."
    system = (
        "Bạn là biên kịch meme vô tri cho TikTok tiếng Việt. "
        "Trả về JSON dạng {\"ideas\":[{\"title\",\"pillar\",\"summary\"}]}. "
        "Nội dung châm biếm phải rõ là hư cấu, không giả làm tin thật."
    )
    user = (
        f"Kênh: {channel_desc}\nTrụ cột: {pillar}\nChủ đề/từ khóa: {topic or 'tự do'}\n"
        f"Số ý tưởng: {count}\nĐộ vô tri: {level}"
    )
    data = get_llm_provider().complete_json("ideas", system, user)
    drafts = []
    for item in data.get("ideas", [])[:count]:
        try:
            drafts.append(IdeaDraft(**item))
        except ValidationError:
            continue
    return drafts


def save_ideas(drafts: List[IdeaDraft]) -> int:
    with session_scope() as s:
        existing = {t.lower() for (t,) in s.query(Idea.title).all()}
        n = 0
        for d in drafts:
            if d.title.lower() in existing:
                continue  # bỏ ý tưởng trùng
            s.add(Idea(title=d.title, pillar=d.pillar, summary=d.summary))
            existing.add(d.title.lower())
            n += 1
        return n
