"""Download Tiki products. Read product CSVs and resume from SQLite."""
import argparse
from discord_notify import Discord
import csv
from datetime import datetime
import json
import os
import random
import sqlite3
from contextlib import closing
import sys
import fcntl
import math
import shutil
import threading
import time
from email.utils import parsedate_to_datetime
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
from itertools import islice
from pathlib import Path
from curl_cffi import CurlOpt, requests as cffi_requests
from bs4 import BeautifulSoup


ROOT = Path(__file__).resolve().parents[1]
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
        impersonate="chrome",
        curl_options={CurlOpt.IPRESOLVE: 1},
    )
    session.headers.update({
        "Accept": "application/json, text/plain, */*",
        "Accept-Language": "vi-VN,vi;q=0.9,en-US;q=0.8,en;q=0.7",
        "Referer": "https://tiki.vn/",
        "Origin": "https://tiki.vn",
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
            if not isinstance(data, dict) or data.get("id") != product_id:
                raise ValueError("Unexpected response or product ID")
            product = {key: data[key] for key in ("id", "name", "url_key", "price")}
            product["description"] = clean_description(data["description"] or "")
            product["images"] = list(dict.fromkeys(
                img["base_url"] for img in (data.get("images") or [])
                if isinstance(img, dict) and img.get("base_url")
            ))
            payload = json.dumps(product, ensure_ascii=False)
            if live:
                live.finish(product_id, started, status)
            return product_id, payload, None
        except (ValueError, KeyError, TypeError, AttributeError) as exc:
            error = str(exc)
            log_error(error, status, resp_headers, raw)
            break

    return product_id, None, error


def read_ids(paths):
    for path in paths:
        with path.open(encoding="utf-8-sig", newline="") as file:
            reader = csv.DictReader(file)
            if "id" not in (reader.fieldnames or []):
                raise ValueError(f"{path} needs an id column")
            for row in reader:
                yield (int(row["id"]),)


def consume(db, workers, limiter, endpoints):
    ids = db.execute("SELECT id, position FROM work ORDER BY rowid")
    # A bounded queue feeds workers independently of the SQLite commit size.
    with ThreadPoolExecutor(workers, initializer=init_worker) as pool:
        pending = {}
        try:
            while True:
                if not limiter.stop.is_set():
                    for product_id, position in islice(ids, 2 * workers - len(pending)):
                        # Stable across restarts even as completed IDs leave the queue.
                        endpoint = endpoints[(position - 1) % len(endpoints)]
                        future = pool.submit(fetch, product_id, limiter, endpoint)
                        pending[future] = endpoint
                if not pending:
                    return
                done, _ = wait(pending, return_when=FIRST_COMPLETED)
                for future in done:
                    endpoint = pending.pop(future)
                    result = future.result()
                    if result is not None:
                        yield (*result, endpoint)
        finally:
            limiter.stop.set()


PART_SIZE = 1000


def publish(db, directory, part):
    # SQLite commits first. A crash before rename leaves a recoverable batch.
    path = directory / f"products-{part:04}.json"
    temporary = path.with_suffix(".json.tmp")
    first = (part - 1) * PART_SIZE
    rows = db.execute("""
        SELECT payload FROM result WHERE seq > ? AND seq <= ? ORDER BY seq
    """, (first, first + PART_SIZE))
    with temporary.open("w", encoding="utf-8") as file:
        file.write("[\n")
        file.write(",\n".join(payload for (payload,) in rows))
        file.write("\n]\n")
        file.flush()
        os.fsync(file.fileno())
    temporary.replace(path)
    print(f"Published {path}", flush=True)


def write_errors(db, directory):
    temporary = directory / "errors.csv.tmp"
    with temporary.open("w", newline="", encoding="utf-8") as file:
        writer = csv.writer(file)
        writer.writerow(["id", "error"])
        writer.writerows(db.execute("SELECT id,error FROM result WHERE error IS NOT NULL"))
    temporary.replace(directory / "errors.csv")


def collect(db, args, limiter, todo, endpoints, consumer):
    directory = args.output / "products"
    directory.mkdir(exist_ok=True)
    count = db.execute("SELECT coalesce(max(seq),0) FROM result").fetchone()[0]
    for part in range(1, count // PART_SIZE + 1):
        if not (directory / f"products-{part:04}.json").exists():
            publish(db, directory, part)

    completed = 0
    failed = 0
    live = getattr(limiter, "live", None)
    if live:
        live.update(0, todo, count, PART_SIZE)
    args.notice.send(f"Bắt đầu · {todo:,} ID cần xử lý · đã lưu {count:,} · {args.rate:g} req/s")
    def summary():
        return (f"Phiên này {completed:,}/{todo:,} ID · lỗi {failed:,} · "
                f"đã lưu tổng cộng {count:,} sản phẩm · {limiter.attempts:,} request")
    try:
        for product_id, payload, error, endpoint in consumer(db, args.workers, limiter, endpoints):
            seq = count + 1 if payload is not None else None
            db.execute("""
                INSERT INTO result(id,payload,error,seq,source) VALUES (?,?,?,?,?)
                ON CONFLICT(id) DO UPDATE SET payload=excluded.payload,
                    error=excluded.error,seq=excluded.seq,source=excluded.source
                WHERE result.seq IS NULL
            """, (product_id, payload, error, seq, endpoint))
            completed += 1
            failed += int(payload is None)
            if seq is not None:
                count = seq
            if live:
                live.update(completed, todo, count, PART_SIZE)
            full = seq is not None and seq % PART_SIZE == 0
            if full or completed % 100 == 0:
                db.commit()
                if full:
                    publish(db, directory, count // PART_SIZE)
                print(f"{completed}/{todo} processed, {count} products saved", flush=True)
                args.notice.progress(summary())
                if min(shutil.disk_usage(d).free for d in (args.output,args.storage)) < 256 * 1024**2:
                    limiter.pause("Low disk space")
    except KeyboardInterrupt:
        limiter.pause("Interrupted")
    finally:
        db.commit()
    write_errors(db, args.output)
    if len(endpoints) > 1:
        for url, total, valid in db.execute("""
            SELECT source, count(*), count(payload)
            FROM result JOIN input USING(id) GROUP BY source
        """):
            print(f"{url or 'Legacy'}: {valid}/{total} products in checkpoint")
    if limiter.reason:
        args.notice.send(f"Tạm dừng · {limiter.reason} · {summary()}")
        print(f"Paused: {limiter.reason}. Run again to resume.")
        return 2
    if count % PART_SIZE:
        publish(db, directory, count // PART_SIZE + 1)
    print(f"{count} products in {directory}, {limiter.attempts} requests")
    errors = int(db.execute("SELECT EXISTS(SELECT 1 FROM result WHERE error IS NOT NULL)").fetchone()[0])
    args.notice.send(("Hoàn tất, xem errors.csv · " if errors else "Hoàn tất · ") + summary())
    return errors


def main(endpoints=(API,), description=__doc__, consumer=consume, *,
         default_rate=1, partition=None, prepare=None):
    parser = argparse.ArgumentParser(description=description)
    parser.add_argument("--input", type=Path, nargs="+")
    parser.add_argument("--output", type=Path, default=None)
    parser.add_argument("--workers", type=int, default=3)
    parser.add_argument("--rate", type=float, default=default_rate, help="Request starts/s per endpoint (default: %(default)s)")
    parser.add_argument("--limit", type=int)
    args = parser.parse_args()
    if args.workers < 1 or (args.limit is not None and args.limit < 1):
        parser.error("workers and limit must be positive")
    if not math.isfinite(args.rate) or args.rate <= 0:
        parser.error("rate must be finite and positive")
    paths = args.input or sorted((ROOT / "datasources").glob("products-*.csv"))
    if not paths:
        paths = [ROOT / "datasources/products_id.csv"]
    default_output = Path("/mnt/tiki/Project_2/output")
    if args.output is None or args.output.resolve() == default_output:
        drive = Path("/mnt/tiki")
        if not drive.is_mount():
            parser.error(f"Output drive not mounted: {drive}")
        args.output = drive / "Project_2/output"
    storage = args.output
    if args.output.resolve() == default_output:
        storage = ROOT / "output" / "checkpoints"
        if not (storage / ".ready").exists():
            parser.error("Check output/checkpoints/.ready and restore checkpoints before continuing")
    if partition:
        previous = storage / "checkpoint.sqlite3"
        storage = storage / partition
        args.output = args.output / partition
        print(f"{partition}: {args.rate:g} req/s, output {args.output}", flush=True)
    args.output.mkdir(parents=True, exist_ok=True)
    limiter = RateLimiter(args.rate, args.output / "http-errors.jsonl")
    if partition and os.getenv("TIKI_MANAGED") == "1":
        from tiki_control import Guard
        limiter.jitter = (1, 1)
        limiter.guard = Guard(limiter, partition)
        if limiter.guard.paused():
            return 2
    # Split jobs share the parent lock and exclude the legacy combined writer.
    if partition:
        parent_lock = (args.output.parent / ".writer.lock").open("a")
        try:
            fcntl.flock(parent_lock, fcntl.LOCK_SH | fcntl.LOCK_NB)
        except BlockingIOError:
            parser.error("Stop the combined job before using split mode")
    # One writer per output directory, including concurrent restarts.
    lock = (args.output / ".writer.lock").open("a")
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        parser.error("Another job is using this output directory")
    if getattr(limiter, "guard", None):
        from tiki_live import Live
        limiter.live = Live(partition)
    storage.mkdir(parents=True, exist_ok=True)
    args.storage = storage
    checkpoint = storage / "checkpoint.sqlite3"
    if not checkpoint.exists() and (args.output / "checkpoint.sqlite3").exists():
        parser.error("Local checkpoint missing. Restore before continuing.")
    if not checkpoint.exists() and any(
        (args.output / "products").glob("products-*.json")
    ):
        parser.error("Existing product files without checkpoint. Choose another --output.")
    args.notice = Discord(partition or ("dual" if len(endpoints)>1 else "combined"))
    try:
        return run_job(checkpoint, args, paths, partition, prepare, previous if partition else None, limiter, endpoints, consumer)
    except Exception as exc:
        args.notice.send(f"Lỗi {type(exc).__name__} {getattr(exc, 'sqlite_errorname', '')}. Xem terminal.")
        raise
    finally:
        args.notice.close()


def run_job(checkpoint, args, paths, partition, prepare, previous, limiter, endpoints, consumer):
    with closing(sqlite3.connect(checkpoint, timeout=30, uri=True)) as db, db:
        if args.storage != args.output:
            db.execute("PRAGMA journal_mode=WAL").fetchone()
        db.execute("CREATE TABLE IF NOT EXISTS result(id INTEGER PRIMARY KEY, payload TEXT, error TEXT)")
        columns = {row[1] for row in db.execute("PRAGMA table_info(result)")}
        if "source" not in columns:
            db.execute("ALTER TABLE result ADD COLUMN source TEXT")
        if "seq" not in columns:
            db.execute("ALTER TABLE result ADD COLUMN seq INTEGER")
            db.execute("""
                WITH numbered AS MATERIALIZED (
                    SELECT id, row_number() OVER (ORDER BY id) AS n
                    FROM result WHERE payload IS NOT NULL
                )
                UPDATE result SET seq=numbered.n FROM numbered WHERE result.id=numbered.id
            """)
        db.execute("CREATE UNIQUE INDEX IF NOT EXISTS result_seq ON result(seq)")
        db.execute("CREATE TEMP TABLE input(position INTEGER PRIMARY KEY, id INTEGER UNIQUE)")
        db.executemany("INSERT OR IGNORE INTO input(id) VALUES (?)",
                       islice(read_ids(paths), args.limit))
        if partition:
            prepare(db, partition, previous)
        db.execute("""
            CREATE TEMP TABLE work AS
            SELECT id, position FROM input LEFT JOIN result USING(id)
            WHERE payload IS NULL AND coalesce(error,'') NOT IN
                ('HTTP 500','HTTP 404','curl: (22) The requested URL returned error: 404')
            ORDER BY position
        """)
        db.commit()
        total = db.execute("SELECT count(*) FROM input").fetchone()[0]
        todo = db.execute("SELECT count(*) FROM work").fetchone()[0]
        print(f"{len(paths)} CSV, {total} unique IDs, {todo} pending", flush=True)
        return collect(db, args, limiter, todo, endpoints, consumer)


if __name__ == "__main__":
    sys.exit(main())
