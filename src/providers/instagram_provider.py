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


class InstagramProvider(SocialProvider):
    """Đăng Reels lên tài khoản Instagram chuyên nghiệp qua Instagram API with Facebook Login.

    Dùng resumable upload (rupload.facebook.com) nên không cần host video công khai.
    Mỗi lần authorize có thể trả về nhiều tài khoản (mỗi Page liên kết một IG).
    """

    platform = "instagram"
    privacy_options = ["PUBLIC"]  # Content Publishing API không có tuỳ chọn riêng tư
    poll_interval_seconds = 60  # Meta khuyên kiểm tra mỗi phút

    @property
    def redirect_uri(self) -> str:
        return settings.meta_redirect_uri or f"http://localhost:{settings.oauth_port}/callback/instagram"

    @property
    def graph(self) -> str:
        return f"https://graph.facebook.com/{settings.meta_graph_version}"

    def _check_config(self) -> None:
        if not settings.meta_app_id or not settings.meta_app_secret:
            raise ValueError("Thiếu META_APP_ID / META_APP_SECRET trong .env.")

    def _get(self, path: str, token: str, **params) -> dict:
        r = request_with_retry("GET", f"{self.graph}/{path}", params=params,
                               headers={"Authorization": f"Bearer {token}"})
        return r.json()

    def authorize(self) -> List[AccountInfo]:
        self._check_config()
        state = secrets.token_urlsafe(24)
        url = f"https://www.facebook.com/{settings.meta_graph_version}/dialog/oauth?" + urlencode({
            "client_id": settings.meta_app_id,
            "redirect_uri": self.redirect_uri,
            "scope": settings.meta_scopes,
            "response_type": "code",
            "state": state,
        })
        cb = wait_for_callback(url, self.redirect_uri, state)
        short = request_with_retry("GET", f"{self.graph}/oauth/access_token", params={
            "client_id": settings.meta_app_id, "client_secret": settings.meta_app_secret,
            "redirect_uri": self.redirect_uri, "code": cb["code"],
        }).json()
        long = self._exchange_long_lived(short["access_token"])
        token = long["access_token"]
        expires_at = datetime.utcnow() + timedelta(seconds=int(long.get("expires_in", 60 * 24 * 3600)))

        pages = self._get("me/accounts", token,
                          fields="name,instagram_business_account{id,username}", limit=100)
        accounts = []
        for page in pages.get("data", []):
            ig = page.get("instagram_business_account")
            if not ig:
                continue
            accounts.append(AccountInfo(
                display_name=f"@{ig.get('username', ig['id'])}",
                creds=Creds(access_token=token, expires_at=expires_at, external_id=ig["id"],
                            extra={"page_name": page.get("name", "")}),
            ))
        if not accounts:
            raise RuntimeError(
                "Không tìm thấy tài khoản Instagram chuyên nghiệp nào liên kết với Page của bạn. "
                "Hãy chuyển IG sang Business/Creator và liên kết với một Facebook Page."
            )
        return accounts

    def _exchange_long_lived(self, token: str) -> dict:
        return request_with_retry("GET", f"{self.graph}/oauth/access_token", params={
            "grant_type": "fb_exchange_token", "client_id": settings.meta_app_id,
            "client_secret": settings.meta_app_secret, "fb_exchange_token": token,
        }).json()

    def ensure_token(self, creds: Creds) -> Tuple[Creds, bool]:
        if creds.expires_at and creds.expires_at - datetime.utcnow() > timedelta(days=7):
            return creds, False
        if creds.expires_at and creds.expires_at < datetime.utcnow():
            raise ValueError("Token Instagram đã hết hạn. Hãy kết nối lại tài khoản.")
        self._check_config()
        data = self._exchange_long_lived(creds.access_token)
        creds.access_token = data["access_token"]
        creds.expires_at = datetime.utcnow() + timedelta(seconds=int(data.get("expires_in", 60 * 24 * 3600)))
        return creds, True

    def start_publish(self, creds: Creds, video_path: str, caption: str,
                      privacy: str, duration: float) -> PublishResult:
        ig_id = creds.external_id
        limit = self._get(f"{ig_id}/content_publishing_limit", creds.access_token,
                          fields="quota_usage,config")
        for item in limit.get("data", []):
            cfg = item.get("config", {})
            if item.get("quota_usage", 0) >= cfg.get("quota_total", 100):
                raise RuntimeError("Tài khoản đã chạm giới hạn đăng bài qua API trong 24 giờ.")

        body = {"media_type": "REELS", "upload_type": "resumable", "caption": caption[:2200]}
        if settings.ai_content_label:
            body["is_ai_generated"] = "true"
        r = request_with_retry("POST", f"{self.graph}/{ig_id}/media", attempts=1,
                               headers={"Authorization": f"Bearer {creds.access_token}"}, data=body)
        container = r.json()["id"]

        size = Path(video_path).stat().st_size
        with open(video_path, "rb") as f:
            up = httpx.post(
                f"https://rupload.facebook.com/ig-api-upload/{settings.meta_graph_version}/{container}",
                content=f.read(), timeout=600,
                headers={"Authorization": f"OAuth {creds.access_token}",
                         "offset": "0", "file_size": str(size)},
            )
        if up.status_code >= 400 or not up.json().get("success", False):
            raise RuntimeError(f"Upload video Instagram lỗi: HTTP {up.status_code}")
        return PublishResult(status="PROCESSING", publish_id=container)

    def check_status(self, creds: Creds, publish_id: str) -> PublishResult:
        data = self._get(publish_id, creds.access_token, fields="status_code,status")
        code = data.get("status_code", "")
        if code == "FINISHED":
            # Container sẵn sàng: bước publish cuối
            r = request_with_retry(
                "POST", f"{self.graph}/{creds.external_id}/media_publish", attempts=1,
                headers={"Authorization": f"Bearer {creds.access_token}"},
                data={"creation_id": publish_id},
            )
            media_id = r.json()["id"]
            url = ""
            try:
                url = self._get(media_id, creds.access_token, fields="permalink").get("permalink", "")
            except Exception as e:
                log.warning("Không lấy được permalink: %s", type(e).__name__)
            return PublishResult(status="PUBLISHED", publish_id=publish_id, post_id=media_id, url=url)
        if code == "PUBLISHED":
            return PublishResult(status="PUBLISHED", publish_id=publish_id)
        if code in ("ERROR", "EXPIRED"):
            return PublishResult(status="FAILED", publish_id=publish_id,
                                 error=f"{code}: {data.get('status', '')}")
        return PublishResult(status="PROCESSING", publish_id=publish_id)

    def fetch_metrics(self, creds: Creds, post_ids: List[str]) -> Dict[str, Metrics]:
        out: Dict[str, Metrics] = {}
        wanted = {"views": "views", "reach": "reach", "likes": "likes", "comments": "comments",
                  "shares": "shares", "saved": "saves", "ig_reels_avg_watch_time": "avg_watch_seconds"}
        for pid in post_ids:
            m = Metrics()
            for metric, attr in wanted.items():
                # Gọi từng metric: một metric không hỗ trợ không làm hỏng các metric còn lại
                try:
                    data = self._get(f"{pid}/insights", creds.access_token, metric=metric)
                    values = data.get("data", [])
                    if values:
                        v = values[0].get("values", [{}])[0].get("value", values[0].get("total_value", {}).get("value", 0))
                        setattr(m, attr, v / 1000 if attr == "avg_watch_seconds" else int(v))  # ms -> giây
                except Exception as e:
                    log.info("Metric %s không khả dụng cho %s: %s", metric, pid, type(e).__name__)
            out[pid] = m
        return out
