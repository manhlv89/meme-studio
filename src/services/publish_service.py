import json
import logging
from datetime import datetime, timedelta
from pathlib import Path
from typing import List, Optional

from src.core import secrets
from src.core.database import session_scope
from src.core.models import (
    EXPORTED, PUBLISHED, READY_TO_PUBLISH, Post, PostMetric, Project, SocialAccount,
)
from src.core.schemas import Script
from src.providers.social_provider import Creds, get_provider
from src.utils import ffmpeg

log = logging.getLogger(__name__)

MAX_START_ATTEMPTS = 3
PROCESSING_TIMEOUT = timedelta(minutes=30)
APPROVED_STATUSES = (READY_TO_PUBLISH, EXPORTED, PUBLISHED)


# ---------- tài khoản ----------
def _to_creds(acc: SocialAccount) -> Creds:
    return Creds(
        access_token=secrets.decrypt(acc.access_token_enc),
        refresh_token=secrets.decrypt(acc.refresh_token_enc),
        expires_at=acc.expires_at, refresh_expires_at=acc.refresh_expires_at,
        external_id=acc.external_id, extra=json.loads(acc.extra or "{}"),
    )


def _store_creds(acc: SocialAccount, creds: Creds) -> None:
    acc.access_token_enc = secrets.encrypt(creds.access_token)
    acc.refresh_token_enc = secrets.encrypt(creds.refresh_token)
    acc.expires_at, acc.refresh_expires_at = creds.expires_at, creds.refresh_expires_at
    acc.external_id = creds.external_id
    acc.extra = json.dumps(creds.extra)


def connect_account(platform: str) -> int:
    """Chạy OAuth (chặn tối đa vài phút, gọi từ worker thread). Trả về số tài khoản đã lưu."""
    infos = get_provider(platform).authorize()
    with session_scope() as s:
        for info in infos:
            acc = (s.query(SocialAccount)
                   .filter_by(platform=platform, external_id=info.creds.external_id).first()
                   or SocialAccount(platform=platform))
            acc.display_name = info.display_name
            _store_creds(acc, info.creds)
            s.add(acc)
    return len(infos)


def disconnect_account(account_id: int) -> None:
    """Xóa token khỏi máy. Chưa gọi API thu hồi quyền, nên người dùng cũng nên gỡ quyền app trong cài đặt nền tảng."""
    with session_scope() as s:
        acc = s.get(SocialAccount, account_id)
        if acc:
            for post in s.query(Post).filter(Post.account_id == account_id,
                                             Post.status == "SCHEDULED").all():
                post.status, post.error = "CANCELED", "Tài khoản đã ngắt kết nối."
            s.delete(acc)


def list_accounts() -> List[dict]:
    with session_scope() as s:
        return [{"id": a.id, "platform": a.platform, "name": a.display_name,
                 "expires_at": a.expires_at} for a in s.query(SocialAccount).all()]


def privacy_options(platform: str) -> List[str]:
    return get_provider(platform).privacy_options


# ---------- lên lịch ----------
def schedule_post(project_id: int, account_id: int, caption: str, privacy: str,
                  scheduled_at: Optional[datetime]) -> int:
    """Tạo bài đăng. `scheduled_at` là giờ địa phương; None nghĩa là đăng ngay."""
    with session_scope() as s:
        p = s.get(Project, project_id)
        if p.status not in APPROVED_STATUSES:
            raise ValueError("Video chưa được duyệt. Hãy duyệt ở tab Render & Export trước.")
        if not p.video_path or not Path(p.video_path).exists():
            raise ValueError("Không tìm thấy file video của project.")
        acc = s.get(SocialAccount, account_id)
        if acc is None:
            raise ValueError("Tài khoản không tồn tại.")
        if privacy not in get_provider(acc.platform).privacy_options:
            raise ValueError(f"Chế độ hiển thị '{privacy}' không hợp lệ cho {acc.platform}.")
        if not caption.strip():
            raise ValueError("Caption không được để trống.")
        post = Post(project_id=project_id, account_id=account_id, platform=acc.platform,
                    caption=caption, privacy=privacy,
                    scheduled_at=scheduled_at or datetime.now(), status="SCHEDULED")
        s.add(post)
        s.flush()
        return post.id


def cancel_post(post_id: int) -> None:
    with session_scope() as s:
        post = s.get(Post, post_id)
        if post.status != "SCHEDULED":
            raise ValueError("Chỉ hủy được bài đang ở trạng thái SCHEDULED.")
        post.status = "CANCELED"


def retry_post(post_id: int) -> None:
    with session_scope() as s:
        post = s.get(Post, post_id)
        if post.status != "FAILED":
            raise ValueError("Chỉ thử lại được bài đã FAILED.")
        if post.publish_id:
            raise ValueError("Bài này đã được gửi lên nền tảng trước đó. Hãy kiểm tra trên nền tảng "
                             "để tránh đăng trùng, rồi dùng 'Ghi nhận đăng thủ công' nếu cần.")
        post.status, post.attempts, post.error = "SCHEDULED", 0, ""
        post.scheduled_at = datetime.now()


def record_manual_post(project_id: int, url: str, posted_at: Optional[datetime] = None,
                       platform: str = "manual") -> int:
    """Ghi nhận bài đăng thủ công (fallback khi chưa có quyền API)."""
    with session_scope() as s:
        p = s.get(Project, project_id)
        if p.status not in APPROVED_STATUSES:
            raise ValueError("Video chưa được duyệt.")
        post = Post(project_id=project_id, platform=platform, status="PUBLISHED", url=url.strip(),
                    published_at=posted_at or datetime.now(), scheduled_at=posted_at)
        s.add(post)
        p.status = PUBLISHED
        s.flush()
        return post.id


def list_posts(limit: int = 200) -> List[dict]:
    with session_scope() as s:
        titles = {p.id: p.title for p in s.query(Project).all()}
        names = {a.id: a.display_name for a in s.query(SocialAccount).all()}
        rows = s.query(Post).order_by(Post.id.desc()).limit(limit).all()
        return [{"id": r.id, "project": titles.get(r.project_id, ""), "platform": r.platform,
                 "account": names.get(r.account_id, ""), "privacy": r.privacy,
                 "scheduled_at": r.scheduled_at, "status": r.status, "url": r.url,
                 "error": r.error} for r in rows]


# ---------- vòng xử lý (gọi từ JobRunner) ----------
def recover_interrupted_posts() -> None:
    """Bài đang PUBLISHING lúc app tắt: không thử lại tự động vì có thể đã đăng, tránh đăng trùng."""
    with session_scope() as s:
        for post in s.query(Post).filter(Post.status == "PUBLISHING").all():
            post.status = "FAILED"
            post.error = ("App bị tắt giữa lúc đăng. Hãy kiểm tra trên nền tảng xem bài đã lên chưa "
                          "trước khi thử lại.")


def process_due_posts() -> None:
    now = datetime.now()
    with session_scope() as s:
        due = [i for (i,) in s.query(Post.id).filter(
            Post.status == "SCHEDULED", Post.scheduled_at <= now).order_by(Post.scheduled_at).all()]
        polling = [i for (i,) in s.query(Post.id).filter(
            Post.status == "PROCESSING", Post.next_poll_at <= now).all()]
    for pid in due:
        _start(pid)
    for pid in polling:
        _poll(pid)


def _load_creds(s, acc: SocialAccount):
    provider = get_provider(acc.platform)
    creds, changed = provider.ensure_token(_to_creds(acc))
    if changed:
        _store_creds(acc, creds)
        s.flush()
    return provider, creds


def _fail(post_id: int, message: str, retry: bool = False) -> None:
    with session_scope() as s:
        post = s.get(Post, post_id)
        post.error = message[:1500]
        if retry and post.attempts < MAX_START_ATTEMPTS:
            post.status = "SCHEDULED"
            post.scheduled_at = datetime.now() + timedelta(minutes=2 ** post.attempts)
        else:
            post.status = "FAILED"


def _start(post_id: int) -> None:
    with session_scope() as s:
        post = s.get(Post, post_id)
        if post.status != "SCHEDULED":
            return
        post.status, post.started_at = "PUBLISHING", datetime.now()
        post.attempts += 1
        proj = s.get(Project, post.project_id)
        acc = s.get(SocialAccount, post.account_id) if post.account_id else None
        if acc is None:
            post.status, post.error = "FAILED", "Tài khoản không còn tồn tại."
            return
        video, caption, privacy = proj.video_path, post.caption, post.privacy
        platform = acc.platform
    try:
        with session_scope() as s:
            provider, creds = _load_creds(s, s.get(SocialAccount, acc.id))
        duration = float(ffmpeg.probe(video)["format"]["duration"])
        res = provider.start_publish(creds, video, caption, privacy, duration)
    except (ValueError, PermissionError) as e:
        _fail(post_id, str(e))  # lỗi cấu hình/dữ liệu: thử lại cũng vô ích
        return
    except Exception as e:
        log.exception("Đăng bài %s lỗi", post_id)
        _fail(post_id, f"{platform}: {e}", retry=True)
        return
    with session_scope() as s:
        post = s.get(Post, post_id)
        post.status = "PROCESSING"
        post.publish_id = res.publish_id
        post.error = ""
        post.next_poll_at = datetime.now() + timedelta(seconds=provider.poll_interval_seconds)


def _poll(post_id: int) -> None:
    with session_scope() as s:
        post = s.get(Post, post_id)
        acc = s.get(SocialAccount, post.account_id) if post.account_id else None
        started, publish_id = post.started_at, post.publish_id
        if acc is None:
            post.status, post.error = "FAILED", "Tài khoản không còn tồn tại."
            return
        acc_id = acc.id
    try:
        with session_scope() as s:
            provider, creds = _load_creds(s, s.get(SocialAccount, acc_id))
        res = provider.check_status(creds, publish_id)
    except Exception as e:
        log.exception("Kiểm tra trạng thái bài %s lỗi", post_id)
        if started and datetime.now() - started > PROCESSING_TIMEOUT:
            _fail(post_id, f"Quá thời gian chờ xử lý: {e}")
        else:
            with session_scope() as s:
                s.get(Post, post_id).next_poll_at = datetime.now() + timedelta(minutes=2)
        return
    with session_scope() as s:
        post = s.get(Post, post_id)
        if res.status == "PUBLISHED":
            post.status, post.post_id, post.url = "PUBLISHED", res.post_id, res.url
            post.published_at, post.error = datetime.now(), ""
            s.get(Project, post.project_id).status = PUBLISHED
        elif res.status == "FAILED":
            post.status, post.error = "FAILED", res.error
        elif started and datetime.now() - started > PROCESSING_TIMEOUT:
            post.status, post.error = "FAILED", "Nền tảng xử lý quá lâu (trên 30 phút)."
        else:
            post.next_poll_at = datetime.now() + timedelta(seconds=provider.poll_interval_seconds)


# ---------- số liệu ----------
def sync_metrics() -> int:
    """Lấy số liệu cho các bài đã đăng có post_id. Trả về số bài được cập nhật."""
    updated = 0
    with session_scope() as s:
        by_acc: dict = {}
        for post in s.query(Post).filter(Post.status == "PUBLISHED", Post.post_id != "",
                                         Post.account_id.isnot(None)).all():
            by_acc.setdefault(post.account_id, []).append((post.id, post.post_id))
    for acc_id, items in by_acc.items():
        try:
            with session_scope() as s:
                provider, creds = _load_creds(s, s.get(SocialAccount, acc_id))
            data = provider.fetch_metrics(creds, [pid for _, pid in items])
        except Exception as e:
            log.warning("Đồng bộ số liệu tài khoản %s lỗi: %s", acc_id, e)
            continue
        with session_scope() as s:
            for post_id, ext_id in items:
                m = data.get(ext_id)
                if m is None:
                    continue
                s.add(PostMetric(post_id=post_id, views=m.views, likes=m.likes,
                                 comments=m.comments, shares=m.shares, saves=m.saves,
                                 reach=m.reach, avg_watch_seconds=m.avg_watch_seconds))
                updated += 1
    return updated


def save_manual_metrics(post_id: int, views: int, likes: int, comments: int, shares: int) -> None:
    with session_scope() as s:
        s.add(PostMetric(post_id=post_id, views=views, likes=likes,
                         comments=comments, shares=shares))


def script_of(project: Project) -> Script:
    return Script(**json.loads(project.script_json))
