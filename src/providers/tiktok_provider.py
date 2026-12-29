import logging
import secrets
from datetime import datetime, timedelta
from pathlib import Path
from typing import Dict, List, Tuple
from urllib.parse import urlencode

import httpx

from config.settings import settings
from src.providers.http_utils import request_with_retry
from src.providers.social_provider import (
    AccountInfo, Creds, Metrics, PublishResult, SocialProvider,
)
from src.services.oauth_service import wait_for_callback

log = logging.getLogger(__name__)

BASE = "https://open.tiktokapis.com"
AUTH_URL = "https://www.tiktok.com/v2/auth/authorize/"
MB = 1024 * 1024


class TikTokProvider(SocialProvider):
    """TikTok Content Posting API (Direct Post, FILE_UPLOAD) qua OAuth chính thức.

    Chưa được kiểm chứng với tài liệu chính thức vào lúc viết (trang tài liệu không truy cập được).
    App chưa qua audit của TikTok chỉ đăng được ở chế độ SELF_ONLY (riêng tư).
    """

    platform = "tiktok"
    privacy_options = ["SELF_ONLY", "FOLLOWER_OF_CREATOR", "MUTUAL_FOLLOW_FRIENDS", "PUBLIC_TO_EVERYONE"]
    poll_interval_seconds = 20

    @property
    def redirect_uri(self) -> str:
        return settings.tiktok_redirect_uri or f"http://localhost:{settings.oauth_port}/callback/tiktok"

    def _check_config(self) -> None:
        if not settings.tiktok_client_key or not settings.tiktok_client_secret:
            raise ValueError("Thiếu TIKTOK_CLIENT_KEY / TIKTOK_CLIENT_SECRET trong .env.")

    @staticmethod
    def _api_error(data: dict) -> str:
        err = data.get("error") or {}
        if err.get("code") not in (None, "ok"):
            return f"{err.get('code')}: {err.get('message', '')}"
        return ""

    def _token_creds(self, data: dict) -> Creds:
        if "access_token" not in data:
            raise RuntimeError(f"TikTok từ chối cấp token: {data.get('error_description') or data.get('error') or data}")
        now = datetime.utcnow()
        return Creds(
            access_token=data["access_token"],
            refresh_token=data.get("refresh_token", ""),
            expires_at=now + timedelta(seconds=int(data.get("expires_in", 0))),
            refresh_expires_at=now + timedelta(seconds=int(data.get("refresh_expires_in", 0))),
            external_id=data.get("open_id", ""),
        )

    def authorize(self) -> List[AccountInfo]:
        self._check_config()
        state = secrets.token_urlsafe(24)
        url = AUTH_URL + "?" + urlencode({
            "client_key": settings.tiktok_client_key,
            "scope": settings.tiktok_scopes,
            "response_type": "code",
            "redirect_uri": self.redirect_uri,
            "state": state,
        })
        cb = wait_for_callback(url, self.redirect_uri, state)
        r = request_with_retry("POST", f"{BASE}/v2/oauth/token/", attempts=1, data={
            "client_key": settings.tiktok_client_key,
            "client_secret": settings.tiktok_client_secret,
            "code": cb["code"],
            "grant_type": "authorization_code",
            "redirect_uri": self.redirect_uri,
        })
        creds = self._token_creds(r.json())
        name = f"TikTok {creds.external_id[:8]}"
        try:
            info = request_with_retry(
                "GET", f"{BASE}/v2/user/info/", params={"fields": "open_id,display_name"},
                headers={"Authorization": f"Bearer {creds.access_token}"}, attempts=1,
            ).json()
            name = (info.get("data", {}).get("user", {}).get("display_name")) or name
        except Exception as e:
            log.warning("Không lấy được tên TikTok: %s", type(e).__name__)
        return [AccountInfo(display_name=name, creds=creds)]

    def ensure_token(self, creds: Creds) -> Tuple[Creds, bool]:
        if creds.expires_at and creds.expires_at - datetime.utcnow() > timedelta(minutes=10):
            return creds, False
        if not creds.refresh_token:
            raise ValueError("Token TikTok hết hạn và không có refresh token. Hãy kết nối lại tài khoản.")
        if creds.refresh_expires_at and creds.refresh_expires_at < datetime.utcnow():
            raise ValueError("Phiên TikTok đã hết hạn hoàn toàn. Hãy kết nối lại tài khoản.")
        self._check_config()
        r = request_with_retry("POST", f"{BASE}/v2/oauth/token/", attempts=1, data={
            "client_key": settings.tiktok_client_key,
            "client_secret": settings.tiktok_client_secret,
            "grant_type": "refresh_token",
            "refresh_token": creds.refresh_token,
        })
        new = self._token_creds(r.json())
        new.external_id = new.external_id or creds.external_id
        return new, True

    def _post(self, creds: Creds, path: str, body: dict) -> dict:
        r = request_with_retry(
            "POST", f"{BASE}{path}", attempts=1,
            headers={"Authorization": f"Bearer {creds.access_token}",
                     "Content-Type": "application/json; charset=UTF-8"},
            json=body,
        )
        data = r.json()
        err = self._api_error(data)
        if err:
            raise RuntimeError(f"TikTok API lỗi {err}")
        return data.get("data", {})

    def start_publish(self, creds: Creds, video_path: str, caption: str,
                      privacy: str, duration: float) -> PublishResult:
        info = self._post(creds, "/v2/post/publish/creator_info/query/", {})
        allowed = info.get("privacy_level_options") or []
        if privacy not in allowed:
            raise ValueError(f"Chế độ '{privacy}' không khả dụng cho tài khoản này. Cho phép: {', '.join(allowed) or 'không có'}.")
        max_dur = info.get("max_video_post_duration_sec")
        if max_dur and duration > max_dur:
            raise ValueError(f"Video dài {duration:.0f}s, vượt giới hạn {max_dur}s của tài khoản.")

        size = Path(video_path).stat().st_size
        if size <= 64 * MB:
            chunk, count = size, 1
        else:
            chunk = 32 * MB
            count = size // chunk  # chunk cuối nhận phần dư
        post_info = {"title": caption[:2200], "privacy_level": privacy}
        if settings.ai_content_label:
            post_info["is_aigc"] = True
        data = self._post(creds, "/v2/post/publish/video/init/", {
            "post_info": post_info,
            "source_info": {"source": "FILE_UPLOAD", "video_size": size,
                            "chunk_size": chunk, "total_chunk_count": count},
        })
        publish_id, upload_url = data["publish_id"], data["upload_url"]

        with open(video_path, "rb") as f:
            for i in range(count):
                start = i * chunk
                end = size - 1 if i == count - 1 else start + chunk - 1
                f.seek(start)
                body = f.read(end - start + 1)
                resp = httpx.put(upload_url, content=body, timeout=300, headers={
                    "Content-Type": "video/mp4",
                    "Content-Range": f"bytes {start}-{end}/{size}",
                })
                if resp.status_code not in (200, 201, 206):
                    raise RuntimeError(f"Upload chunk {i + 1}/{count} lỗi HTTP {resp.status_code}")
        return PublishResult(status="PROCESSING", publish_id=publish_id)

    def check_status(self, creds: Creds, publish_id: str) -> PublishResult:
        data = self._post(creds, "/v2/post/publish/status/fetch/", {"publish_id": publish_id})
        status = data.get("status", "")
        if status == "PUBLISH_COMPLETE":
            ids = data.get("publicaly_available_post_id") or data.get("publicly_available_post_id") or []
            post_id = str(ids[0]) if ids else ""
            return PublishResult(status="PUBLISHED", publish_id=publish_id, post_id=post_id)
        if status == "FAILED":
            return PublishResult(status="FAILED", publish_id=publish_id,
                                 error=data.get("fail_reason", "unknown"))
        return PublishResult(status="PROCESSING", publish_id=publish_id)

    def fetch_metrics(self, creds: Creds, post_ids: List[str]) -> Dict[str, Metrics]:
        out: Dict[str, Metrics] = {}
        ids = [p for p in post_ids if p]
        for i in range(0, len(ids), 20):
            r = request_with_retry(
                "POST", f"{BASE}/v2/video/query/",
                params={"fields": "id,view_count,like_count,comment_count,share_count"},
                headers={"Authorization": f"Bearer {creds.access_token}"},
                json={"filters": {"video_ids": ids[i:i + 20]}}, attempts=2,
            )
            data = r.json()
            err = self._api_error(data)
            if err:
                raise RuntimeError(f"TikTok API lỗi {err}")
            for v in data.get("data", {}).get("videos", []):
                out[str(v["id"])] = Metrics(
                    views=v.get("view_count", 0), likes=v.get("like_count", 0),
                    comments=v.get("comment_count", 0), shares=v.get("share_count", 0),
                )
        return out
