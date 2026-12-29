import logging
import time

import httpx

log = logging.getLogger(__name__)
RETRYABLE = {429, 500, 502, 503, 504}


def request_with_retry(method: str, url: str, attempts: int = 3,
                       timeout: float = 120.0, **kwargs) -> httpx.Response:
    """Retry có exponential backoff với lỗi mạng và 429/5xx. Không log header (có API key)."""
    last = None
    for i in range(attempts):
        try:
            r = httpx.request(method, url, timeout=timeout, **kwargs)
            if r.status_code in RETRYABLE:
                raise httpx.HTTPStatusError("retryable", request=r.request, response=r)
            if r.status_code >= 400:
                raise RuntimeError(f"HTTP {r.status_code}: {r.text[:300]}")
            return r
        except (httpx.TransportError, httpx.HTTPStatusError) as e:
            last = e
            log.warning("Request lỗi lần %d/%d: %s", i + 1, attempts, type(e).__name__)
            if i < attempts - 1:
                time.sleep(2 ** i)
    raise RuntimeError(f"Request thất bại sau {attempts} lần: {type(last).__name__}")
