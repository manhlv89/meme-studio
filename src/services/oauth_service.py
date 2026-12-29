import time
import webbrowser
from http.server import BaseHTTPRequestHandler, HTTPServer
from typing import Dict
from urllib.parse import parse_qs, urlparse


def wait_for_callback(auth_url: str, redirect_uri: str, state: str, timeout: int = 180) -> Dict[str, str]:
    """Mở trình duyệt tới `auth_url` và chờ nền tảng gọi lại `redirect_uri` trên máy này.

    Server chỉ lắng nghe 127.0.0.1, chỉ nhận đúng đường dẫn của redirect_uri và kiểm tra `state`
    để chống giả mạo callback.
    """
    parsed = urlparse(redirect_uri)
    if not parsed.port:
        raise ValueError("Redirect URI cần có cổng, ví dụ http://localhost:8765/callback/tiktok")
    result: Dict[str, str] = {}

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            url = urlparse(self.path)
            if url.path != parsed.path:
                self.send_response(404)
                self.end_headers()
                return
            result.update({k: v[0] for k, v in parse_qs(url.query).items()})
            body = ("<html><head><meta charset='utf-8'></head><body>"
                    "Đã nhận phản hồi. Bạn có thể đóng tab này và quay lại Meme Studio."
                    "</body></html>").encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *args):  # không log URL (chứa code)
            pass

    server = HTTPServer(("127.0.0.1", parsed.port), Handler)
    server.timeout = 1
    try:
        webbrowser.open(auth_url)
        deadline = time.time() + timeout
        while not result and time.time() < deadline:
            server.handle_request()
    finally:
        server.server_close()

    if not result:
        raise TimeoutError("Hết thời gian chờ cấp quyền.")
    if result.get("state") != state:
        raise ValueError("Tham số state không khớp. Đã hủy kết nối để đảm bảo an toàn.")
    if "error" in result:
        raise ValueError(f"Nền tảng từ chối cấp quyền: {result.get('error_description') or result['error']}")
    if "code" not in result:
        raise ValueError("Callback không có mã xác thực.")
    return result
