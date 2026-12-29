from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime
from typing import Dict, List, Optional, Tuple


@dataclass
class Creds:
    access_token: str
    refresh_token: str = ""
    expires_at: Optional[datetime] = None
    refresh_expires_at: Optional[datetime] = None
    external_id: str = ""
    extra: dict = field(default_factory=dict)


@dataclass
class AccountInfo:
    display_name: str
    creds: Creds


@dataclass
class PublishResult:
    status: str  # PROCESSING | PUBLISHED | FAILED
    publish_id: str = ""
    post_id: str = ""
    url: str = ""
    error: str = ""


@dataclass
class Metrics:
    views: int = 0
    likes: int = 0
    comments: int = 0
    shares: int = 0
    saves: int = 0
    reach: int = 0
    avg_watch_seconds: float = 0.0


class SocialProvider(ABC):
    platform: str = ""
    privacy_options: List[str] = []
    poll_interval_seconds: int = 30

    @abstractmethod
    def authorize(self) -> List[AccountInfo]:
        """Chạy OAuth trong trình duyệt (chặn cho đến khi người dùng cấp quyền hoặc hết thời gian)."""

    @abstractmethod
    def ensure_token(self, creds: Creds) -> Tuple[Creds, bool]:
        """Làm mới token nếu sắp hết hạn. Trả về (creds, đã_đổi)."""

    @abstractmethod
    def start_publish(self, creds: Creds, video_path: str, caption: str,
                      privacy: str, duration: float) -> PublishResult:
        """Upload video và bắt đầu đăng. Nền tảng xử lý bất đồng bộ nên thường trả PROCESSING."""

    @abstractmethod
    def check_status(self, creds: Creds, publish_id: str) -> PublishResult:
        """Hỏi trạng thái. Có thể thực hiện bước publish cuối nếu nền tảng yêu cầu."""

    @abstractmethod
    def fetch_metrics(self, creds: Creds, post_ids: List[str]) -> Dict[str, Metrics]:
        """Chỉ trả về số liệu API thực sự cung cấp."""


def get_provider(platform: str) -> SocialProvider:
    if platform == "tiktok":
        from src.providers.tiktok_provider import TikTokProvider
        return TikTokProvider()
    if platform == "instagram":
        from src.providers.instagram_provider import InstagramProvider
        return InstagramProvider()
    raise ValueError(f"Nền tảng không được hỗ trợ: {platform}")
