import json

from src.core.database import session_scope
from src.core.models import SCRIPT_DRAFT, Channel, Idea, Project
from src.core.schemas import Script
from src.providers.llm_provider import get_llm_provider

SCHEMA_HINT = """{
 "title": str, "series": str, "target_duration_seconds": int, "hook": str,
 "scenes": [{"scene_number": int, "duration_seconds": number, "visual_prompt": str,
             "dialogue": str, "speaker": str, "subtitle": str, "sound_effect": str}],
 "caption": str, "hashtags": [str]
}"""


def create_project_from_idea(idea_id: int) -> int:
    with session_scope() as s:
        idea = s.get(Idea, idea_id)
        ch = s.query(Channel).first()
        target = ch.target_duration_seconds
        system = (
            "Bạn là biên kịch video ngắn TikTok tiếng Việt, 9:16. "
            f"Trả về JSON đúng schema sau, không thêm trường khác:\n{SCHEMA_HINT}\n"
            "Mỗi cảnh 2-5 giây, phụ đề ngắn tối đa 2 dòng, có hook và cú twist cuối."
        )
        user = (
            f"Ý tưởng: {idea.title}\nTóm tắt: {idea.summary}\nTrụ cột: {idea.pillar}\n"
            f"Tổng thời lượng mục tiêu: {target} giây.\nCTA mặc định: {ch.default_cta}"
        )
        data = get_llm_provider().complete_json("script", system, user)
        script = Script(**data)
        if not script.hashtags and ch.default_hashtags:
            script.hashtags = ch.default_hashtags.split()
        p = Project(idea_id=idea.id, title=script.title or idea.title,
                    status=SCRIPT_DRAFT, script_json=script.model_dump_json())
        idea.status = "USED"
        s.add(p)
        s.flush()
        return p.id


def load_script(project_id: int) -> Script:
    with session_scope() as s:
        return Script(**json.loads(s.get(Project, project_id).script_json))


def save_script(project_id: int, script: Script) -> None:
    with session_scope() as s:
        p = s.get(Project, project_id)
        p.script_json = script.model_dump_json()
        p.title = script.title
