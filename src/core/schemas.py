from typing import List, Optional

from pydantic import BaseModel, Field


class Scene(BaseModel):
    scene_number: int
    duration_seconds: float = Field(gt=0, le=15)
    visual_prompt: str = ""
    dialogue: str = ""
    speaker: str = "narrator"
    subtitle: str = ""
    sound_effect: str = ""
    image_path: Optional[str] = None  # V1: import thủ công, V2: provider tự điền
    audio_path: Optional[str] = None
    video_path: Optional[str] = None  # V2: clip chuyển động của cảnh


class Script(BaseModel):
    title: str
    series: str = ""
    language: str = "vi-VN"
    aspect_ratio: str = "9:16"
    target_duration_seconds: int = 22
    hook: str = ""
    scenes: List[Scene] = Field(min_length=1)
    caption: str = ""
    hashtags: List[str] = Field(default_factory=list)
    review_required: bool = True


class IdeaDraft(BaseModel):
    title: str
    pillar: str = ""
    summary: str = ""
