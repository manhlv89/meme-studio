from datetime import datetime
from typing import Optional

from sqlalchemy import DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

# Trạng thái project (rút gọn từ workflow trong spec)
SCRIPT_DRAFT = "SCRIPT_DRAFT"
SCRIPT_APPROVED = "SCRIPT_APPROVED"
RENDERING = "RENDERING"
RENDER_FAILED = "RENDER_FAILED"
GENERATION_FAILED = "GENERATION_FAILED"
HUMAN_APPROVAL = "HUMAN_APPROVAL"  # đã render, chờ người duyệt
READY_TO_PUBLISH = "READY_TO_PUBLISH"
EXPORTED = "EXPORTED"


class Base(DeclarativeBase):
    pass


class Channel(Base):
    __tablename__ = "channels"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(200), default="")
    description: Mapped[str] = mapped_column(Text, default="")
    language: Mapped[str] = mapped_column(String(20), default="vi-VN")
    audience: Mapped[str] = mapped_column(String(200), default="")
    brand_color: Mapped[str] = mapped_column(String(20), default="#E8F54A")
    font_path: Mapped[str] = mapped_column(String(500), default="")
    target_duration_seconds: Mapped[int] = mapped_column(Integer, default=22)
    default_cta: Mapped[str] = mapped_column(String(300), default="")
    default_hashtags: Mapped[str] = mapped_column(String(500), default="")


class Idea(Base):
    __tablename__ = "ideas"
    id: Mapped[int] = mapped_column(primary_key=True)
    title: Mapped[str] = mapped_column(String(300))
    pillar: Mapped[str] = mapped_column(String(100), default="")
    summary: Mapped[str] = mapped_column(Text, default="")
    status: Mapped[str] = mapped_column(String(20), default="NEW")  # NEW / USED
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class Project(Base):
    __tablename__ = "projects"
    id: Mapped[int] = mapped_column(primary_key=True)
    idea_id: Mapped[Optional[int]] = mapped_column(ForeignKey("ideas.id"), nullable=True)
    title: Mapped[str] = mapped_column(String(300))
    status: Mapped[str] = mapped_column(String(30), default=SCRIPT_DRAFT)
    script_json: Mapped[str] = mapped_column(Text, default="{}")
    video_path: Mapped[str] = mapped_column(String(500), default="")
    thumb_path: Mapped[str] = mapped_column(String(500), default="")
    export_dir: Mapped[str] = mapped_column(String(500), default="")
    error: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=datetime.utcnow, onupdate=datetime.utcnow
    )


class Job(Base):
    """Hàng đợi V2. status: QUEUED / RUNNING / DONE / FAILED."""

    __tablename__ = "jobs"
    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id"))
    kind: Mapped[str] = mapped_column(String(30))
    status: Mapped[str] = mapped_column(String(20), default="QUEUED")
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    progress: Mapped[int] = mapped_column(Integer, default=0)
    next_run_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    error: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


# ---------- V3: mạng xã hội ----------
PUBLISHED = "PUBLISHED"  # trạng thái project sau khi có ít nhất một bài đăng thành công


class SocialAccount(Base):
    """Token được mã hóa (Fernet) trước khi lưu. Xem src/core/secrets.py."""

    __tablename__ = "social_accounts"
    id: Mapped[int] = mapped_column(primary_key=True)
    platform: Mapped[str] = mapped_column(String(20))  # tiktok / instagram
    display_name: Mapped[str] = mapped_column(String(200), default="")
    external_id: Mapped[str] = mapped_column(String(100), default="")
    access_token_enc: Mapped[str] = mapped_column(Text, default="")
    refresh_token_enc: Mapped[str] = mapped_column(Text, default="")
    expires_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    refresh_expires_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    extra: Mapped[str] = mapped_column(Text, default="{}")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class Post(Base):
    """status: SCHEDULED / PUBLISHING / PROCESSING / PUBLISHED / FAILED / CANCELED.
    Thời gian trong bảng này là giờ địa phương (naive)."""

    __tablename__ = "posts"
    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id"))
    account_id: Mapped[Optional[int]] = mapped_column(ForeignKey("social_accounts.id"), nullable=True)
    platform: Mapped[str] = mapped_column(String(20), default="")  # tiktok / instagram / manual
    caption: Mapped[str] = mapped_column(Text, default="")
    privacy: Mapped[str] = mapped_column(String(40), default="SELF_ONLY")
    scheduled_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    status: Mapped[str] = mapped_column(String(20), default="SCHEDULED")
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    publish_id: Mapped[str] = mapped_column(String(200), default="")
    post_id: Mapped[str] = mapped_column(String(200), default="")
    url: Mapped[str] = mapped_column(String(500), default="")
    error: Mapped[str] = mapped_column(Text, default="")
    started_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    next_poll_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    published_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class PostMetric(Base):
    __tablename__ = "post_metrics"
    id: Mapped[int] = mapped_column(primary_key=True)
    post_id: Mapped[int] = mapped_column(ForeignKey("posts.id"))
    fetched_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.now)
    views: Mapped[int] = mapped_column(Integer, default=0)
    likes: Mapped[int] = mapped_column(Integer, default=0)
    comments: Mapped[int] = mapped_column(Integer, default=0)
    shares: Mapped[int] = mapped_column(Integer, default=0)
    saves: Mapped[int] = mapped_column(Integer, default=0)
    reach: Mapped[int] = mapped_column(Integer, default=0)
    avg_watch_seconds: Mapped[float] = mapped_column(default=0.0)
