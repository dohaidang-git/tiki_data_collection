import json
import time
import threading
import random
from datetime import datetime
from email.utils import parsedate_to_datetime
from bs4 import BeautifulSoup
from curl_cffi import CurlOpt, requests as cffi_requests

from ...domain.policy import normalize

API = "https://api.tiki.vn/product-detail/api/v1/products/"


def clean_description(html):
    soup = BeautifulSoup(html, "html.parser")
    for tag in soup(["script", "style"]):
        tag.decompose()
    for tag in soup.find_all(["p", "div", "li", "br", "h1", "h2", "h3"]):
        tag.insert_after("\n")
    lines = (" ".join(line.split()) for line in soup.get_text().splitlines())
    return "\n".join(line for line in lines if line)


class RateLimiter:
    """Independent endpoint schedules with jitter and a shared stop signal."""

    def __init__(self, rate, error_log=None, jitter=(0.7, 1.5)):
        self.error_log = error_log
        self.rate = rate
        self.jitter = jitter
        self.log_lock = threading.Lock()
        self.interval = 1 / rate
        self.lock = threading.Lock()
        self.next_start = {}
        self.stop = threading.Event()
        self.reason = None
        self.attempts = 0

    def acquire(self, endpoint=API):
        while not self.stop.is_set():
            with self.lock:
                if self.stop.is_set():
                    return False
                if getattr(self, "guard", None) and self.guard.paused():
                    return False
                now = time.monotonic()
                delay = self.next_start.get(endpoint, 0) - now
                if delay <= 0:
                    step = self.interval * random.uniform(*self.jitter)
                    self.next_start[endpoint] = now + step
                    self.attempts += 1
                    return True
            # Waiting for one endpoint must leave the other free to start.
            self.stop.wait(delay)
        return False

    def pause(self, reason):
        self.reason = reason
        self.stop.set()


# Each thread reuses its own curl_cffi Session across tasks.
worker = threading.local()


def init_worker():
    session = cffi_requests.Session(
        curl_options={CurlOpt.IPRESOLVE: 1},
    )
    session.headers.update({
        "Accept": "*/*",
    })
    worker.client = session


class EndpointFailure(Exception):
    def __init__(self, reason, headers=None, status=None):
        self.status = status
        super().__init__(reason)
        self.retry_after = 0
        if headers:
            value = headers.get("retry-after", "").strip()
            if value.isdecimal():
                self.retry_after = int(value)
            elif value:
                try:
                    self.retry_after = parsedate_to_datetime(value).timestamp() - time.time()
                except (TypeError, ValueError, OverflowError):
                    pass


def fetch(product_id, limiter, endpoint=API, *, single_attempt=False, retry_offset=0):
    client = worker.client
    url = endpoint + str(product_id)
    error = "Unknown error"

    for attempt in range(4):
        if attempt and limiter.stop.wait(2 ** (attempt - 1)):
            return None
        if not limiter.acquire(endpoint):
            return None
        live = getattr(limiter, "live", None)
        if live:
            live.start(product_id, retry_offset + attempt)
        started = time.monotonic()

        def log_error(reason, status=None, resp_headers=None, raw=b""):
            if live:
                live.finish(product_id, started, status, reason)
            if limiter.error_log is None:
                return
            resp_headers = resp_headers or {}
            record = {
                "timestamp": datetime.now().astimezone().isoformat(),
                "product_id": product_id,
                "api_version": "v1" if endpoint == API else "v2",
                "url": url,
                "http_status": status,
                "error": reason,
                "request_rate": limiter.rate,
                "response_time_ms": round((time.monotonic() - started) * 1000, 2),
                "content_type": resp_headers.get("content-type"),
                "retry_after": resp_headers.get("retry-after"),
                "request_id": resp_headers.get("x-request-id"),
                "retry_attempt": retry_offset + attempt,
                "response_bytes": len(raw),
                "truncated": len(raw) > 65536,
                "response_body": raw[:65536].decode("utf-8", errors="replace"),
            }
            with limiter.log_lock, limiter.error_log.open("a", encoding="utf-8") as file:
                file.write(json.dumps(record, ensure_ascii=False) + "\n")

        try:
            resp = client.get(url, timeout=(10, 30))
        except cffi_requests.RequestsError as exc:
            error = str(exc)
            log_error(error)
            if single_attempt:
                raise EndpointFailure(error) from exc
            if getattr(exc, "code", None) in (6, 60, 77):
                limiter.pause(error)
                break
            continue

        status = resp.status_code
        if status == 403 and getattr(limiter, "guard", None):
            limiter.guard.block(product_id)
        raw = resp.content
        resp_headers = resp.headers
        error = f"HTTP {status}"

        if status != 200:
            log_error(error, status, resp_headers, raw)
        if single_attempt and (status in (401, 403, 408, 429) or status >= 500):
            raise EndpointFailure(error, resp_headers, status)
        if status in (401, 403, 429):
            limiter.pause(error)
            break
        if status in (408, 500, 502, 503, 504):
            continue
        if status != 200:
            break

        if raw.lstrip().startswith(b"<"):
            error = "Security check or unexpected HTML"
            log_error(error, status, resp_headers, raw)
            if single_attempt:
                raise EndpointFailure(error, resp_headers, status)
            limiter.pause(error)
            break

        try:
            data = json.loads(raw)
            product = normalize(data, product_id, clean_description)
            payload = json.dumps(product, ensure_ascii=False)
            if live:
                live.finish(product_id, started, status)
            return product_id, payload, None
        except (ValueError, KeyError, TypeError, AttributeError) as exc:
            error = str(exc)
            log_error(error, status, resp_headers, raw)
            break

    return product_id, None, error
