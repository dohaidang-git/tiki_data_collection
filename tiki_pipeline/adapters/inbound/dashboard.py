"""Local, operator Project_2 telemetry."""
import sys
import os
import secrets
from tiki_pipeline.adapters.inbound import recovery_web
from functools import lru_cache
import threading
import csv
import json
import re
import sqlite3
import subprocess
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
from tiki_pipeline.adapters.outbound import tiki_settings as settings
from tiki_pipeline.adapters.outbound.tiki_live import RUNTIME

STATE = Path.home() / ".local/state/project2-tiki"
OUTPUT = Path("/mnt/tiki/Project_2/output")
PORT = int(os.environ.get("TIKI_DASHBOARD_PORT", "8765"))
CACHE = {}
TOKEN = secrets.token_urlsafe(32)
CONTROL = threading.Lock()
READ = threading.Lock()
HOSTS = {f"127.0.0.1:{PORT}", f"localhost:{PORT}"}


def revision():
    try:
        return str((STATE / "paused").stat().st_mtime_ns)
    except FileNotFoundError:
        return "running"


def control(action):
    subprocess.run([ROOT / ".venv/bin/python", "-B", ROOT / "process/tiki_control.py", action],
                   cwd=ROOT, check=True, timeout=150)

TERMINAL = {"HTTP 404", "HTTP 500", "curl: (22) The requested URL returned error: 404"}


def command(*args):
    return subprocess.check_output(args, text=True, timeout=4).strip()


def stats(v):
    path = ROOT / "output/checkpoints" / v / "checkpoint.sqlite3"
    stat = path.stat()
    key = (stat.st_dev, stat.st_ino)
    if v not in CACHE or CACHE[v][0] != key:
        db = sqlite3.connect(path.as_uri() + "?mode=ro", uri=True, timeout=2, check_same_thread=False)
        CACHE[v] = (key, db, None, None)
    _, db, old, result = CACHE[v]
    version = db.execute("pragma data_version").fetchone()[0]
    if old != version:
        counts = dict(db.execute("select error,count(*) from result group by error"))
        ok = counts.pop(None, 0)
        final = sum(n for k,n in counts.items() if k in TERMINAL)
        result = dict(ok=ok, final=final, errors=sum(counts.values()),
                      types=sorted(counts.items(), key=lambda x:-x[1]))
        CACHE[v] = (key, db, version, result)
    return result


def recent(v):
    with (OUTPUT / v / "http-errors.jsonl").open("rb") as f:
        end = f.seek(0, 2)
        f.seek(max(0, end - 524288))
        rows = []
        for line in reversed(f.readlines()):
            try:
                x = json.loads(line)
                rows.append([x["timestamp"], v, str(x["product_id"]), x.get("http_status"),
                             str(x["error"])[:180], x.get("retry_attempt", 0)])
            except (ValueError, KeyError, TypeError):
                continue
            if len(rows) == 30:
                break
        return rows


@lru_cache(maxsize=8)
def published_files(directory, modified_ns, device):
    files = sorted(directory.glob("products-[0-9][0-9][0-9][0-9].json"))
    if not files:
        return dict(files=0, last=None, items=0)
    last = files[-1]
    with last.open() as stream:
        items = len(json.load(stream))
    return dict(files=len(files), last=last.name, items=items,
                time=datetime.fromtimestamp(last.stat().st_mtime).strftime("%d/%m %H:%M:%S"))


def file_status(version):
    directory = OUTPUT / version / "products"
    try:
        stat = directory.stat()
        return published_files(directory, stat.st_mtime_ns, stat.st_dev)
    except (OSError, ValueError, TypeError):
        return None


def live_rows(version):
    try:
        rows = json.loads((RUNTIME / (version + ".json")).read_text())
        if not Path(f"/proc/{rows['pid']}").exists():
            rows["pending"] = []
            rows["stopped"] = True
        return rows
    except (OSError, ValueError, KeyError):
        return None


def journal(unit, invocation):
    raw = command("journalctl", "--user", "-u", unit, "-n", "100", "-o", "json",
                  "--output-fields=MESSAGE,_SYSTEMD_INVOCATION_ID", "--no-pager")
    events, history = [], []
    for line in raw.splitlines():
        if not line.startswith("{"):
            continue
        item = json.loads(line)
        text = item.get("MESSAGE")
        if not isinstance(text, str) or not text.strip():
            continue
        current = bool(invocation and item.get("_SYSTEMD_INVOCATION_ID") == invocation)
        if current:
            events.append(item)
        stamp = datetime.fromtimestamp(int(item["__REALTIME_TIMESTAMP"]) / 1e6)
        if re.search(r"webhook|authorization:|bearer |token=|password=",text,re.I):
            text = "[Đã ẩn nội dung nhạy cảm]"
        history.append([stamp.strftime("%d/%m %H:%M:%S"), text[:700], current])
    return events, history[::-1]


def job(v):
    unit = f"tiki-extract@{v}.service"
    info = dict(line.split("=",1) for line in command("systemctl","--user","show",unit,
        "-p","ActiveState,MainPID,InvocationID,ActiveEnterTimestamp").splitlines())
    active = info["ActiveState"] == "active"
    state = "Đang chạy" if active else ("Lỗi dịch vụ" if info["ActiveState"]=="failed" else "Đã dừng")
    if (STATE / (v+".done")).exists():
        state = "Hoàn tất"
    elif (STATE / "paused").exists():
        state = "Đang dừng" if active else "Tạm dừng"
    try:
        events, history = journal(unit, info.get("InvocationID") if active else None)
    except (OSError, ValueError, subprocess.SubprocessError):
        events, history = [], None
    samples = []
    last = ""
    rate = speed = None
    for item in events:
        text = item.get("MESSAGE", "")
        stamp = int(item["__REALTIME_TIMESTAMP"]) / 1e6
        if text.startswith(v+": ") and "req/s" in text:
            rate = text.split()[1]
        if re.search(r"retry \d+/|processed,|pending$", text):
            last, updated = text, stamp
        match = re.match(r"(\d+)/\d+ processed", text)
        if match:
            samples.append((stamp, int(match[1])))
    if len(samples) >= 2:
        elapsed = samples[-1][0] - samples[-2][0]
        if elapsed > 0:
            speed = round((samples[-1][1]-samples[-2][1])/elapsed, 2)
    delay = re.search(r"retry \d+/\d+ in (\d+)s", last)
    if delay and state == "Đang chạy":
        if datetime.now().timestamp() < updated + int(delay[1]):
            state = "Chờ thử lại"
        else:
            last = "Đã hết thời gian chờ, chưa có báo cáo mới"
    running = None
    if active:
        try:
            saved = json.loads((STATE / (v+".active.json")).read_text())
            if str(saved["pid"]) == info["MainPID"] and saved["invocation"] == info.get("InvocationID"):
                running = saved["config"]
        except FileNotFoundError:
            # Processes started by the pre-settings controller used fixed flags.
            running = settings.defaults()[v]
        if running:
            rate = running["rate"]
    return dict(v=v, history=history, running=running, active=active, state=state, pid=info["MainPID"], rate=rate,
                message=last, speed=speed, **stats(v))


def snapshot():
    rev = revision()
    pause = STATE / "paused"
    data = dict(total=TOTAL, jobs=[job("v1"),job("v2")], rows=[], missing=[],
                paused=(pause.read_text() or "Theo yêu cầu người dùng") if pause.exists() else "",
                timer=command("systemctl","--user","show","tiki-watch.timer","-p","ActiveState","--value"))
    for v in ("v1","v2"):
        try:
            data["rows"].extend(recent(v))
        except OSError:
            data["missing"].append(v)
    data["rows"].sort(reverse=True)
    data["time"] = datetime.now().isoformat(timespec="seconds")
    data.update(settings=settings.load(STATE), token=TOKEN, revision=rev, busy=CONTROL.locked())
    return data


class Handler(BaseHTTPRequestHandler):
    def do_POST(self):
        host = self.headers.get("Host")
        if (host not in HOSTS or self.headers.get("Origin") != "http://" + host
                or self.headers.get("X-Tiki-Token") != TOKEN):
            return self.send_error(403)
        if self.path not in ("/pause", "/resume", "/settings", "/recovery-action"):
            return self.send_error(404)
        if not CONTROL.acquire(blocking=False):
            return self.send_error(409)
        try:
            if self.path == "/recovery-action":
                try:
                    size = int(self.headers.get("Content-Length","0"))
                    if not 0 < size <= 1024 or self.headers.get_content_type() != "application/json":
                        return self.send_error(400)
                    self.connection.settimeout(4)
                    recovery_web.command(json.loads(self.rfile.read(size)), STATE)
                except (ValueError, KeyError, TypeError, RecursionError):
                    return self.send_error(400)
                except BlockingIOError:
                    return self.send_error(409)
                self.send_response(204)
                self.end_headers()
                return
            if self.path == "/resume" and recovery_web.busy() and recovery_web.kind == "pilot":
                return self.send_error(409)
            current = revision()
            if self.path == "/settings":
                try:
                    size = int(self.headers.get("Content-Length","0"))
                    if not 0 < size <= 2048 or self.headers.get_content_type() != "application/json":
                        return self.send_error(400)
                    self.connection.settimeout(4)
                    body = json.loads(self.rfile.read(size))
                    new = settings.validate(body["settings"])
                    if body["previous"] != settings.load(STATE):
                        return self.send_error(409)
                    settings.write(STATE, "settings.json", new)
                except (TypeError, ValueError, KeyError, RecursionError):
                    return self.send_error(400)
                self.send_response(204)
                self.end_headers()
                return
            if (self.headers.get("X-Tiki-State") != current
                    or (self.path == "/pause") != (current == "running")):
                return self.send_error(409)
            control(self.path[1:])
        except (OSError, subprocess.SubprocessError):
            return self.send_error(503)
        finally:
            CONTROL.release()
        self.send_response(204)
        self.end_headers()

    def do_GET(self):
        if self.headers.get("Host") not in HOSTS:
            return self.send_error(403)
        if self.path == "/":
            body, mime = (ROOT / "dashboard" / "index.html").read_bytes(), "text/html"
        elif self.path == "/recovery":
            body, mime = (ROOT/"dashboard/recovery.html").read_bytes(), "text/html"
        elif self.path == "/recovery-status":
            body = json.dumps(dict(recovery_web.status(),token=TOKEN)).encode()
            mime = "application/json"
        elif self.path in ("/static/css/style.css", "/static/js/dashboard.js",
                           "/static/css/recovery.css", "/static/js/recovery.js"):
            body = (ROOT / "dashboard" / self.path[1:]).read_bytes()
            mime = "text/css" if self.path.endswith(".css") else "text/javascript"
        elif self.path in ("/report", "/report.css", "/report.js", "/snapshot.js", "/report.pdf"):
            name, mime = {
                "/report": ("template.html", "text/html"),
                "/report.css": ("report.css", "text/css"),
                "/report.js": ("report.js", "text/javascript"),
                "/snapshot.js": ("snapshot.js", "text/javascript"),
                "/report.pdf": ("report.pdf", "application/pdf"),
            }[self.path]
            try:
                body = (ROOT / "reports" / name).read_bytes()
            except FileNotFoundError:
                return self.send_error(404)
        elif self.path == "/live":
            body = json.dumps({v: live_rows(v) for v in ("v1","v2")} |
                              {"files": {v: file_status(v) for v in ("v1","v2")}}).encode()
            mime = "application/json"
        elif self.path == "/api":
            try:
                with READ:
                    body, mime = json.dumps(snapshot()).encode(), "application/json"
            except (OSError, sqlite3.Error, subprocess.SubprocessError) as exc:
                print(type(exc).__name__, flush=True)
                return self.send_error(503)
        else:
            return self.send_error(404)
        self.send_response(200)
        self.send_header("Content-Type",mime+"; charset=utf-8")
        self.send_header("Cache-Control","no-store")
        self.send_header("Content-Security-Policy","default-src 'self'; img-src data:; script-src 'self'; style-src 'self' 'unsafe-inline'; frame-ancestors 'none'")
        self.send_header("Content-Length",str(len(body)))
        self.end_headers()
        self.wfile.write(body)


def serve():
    global TOTAL
    ids = set()
    for path in sorted((ROOT / "datasources").glob("products-*.csv")):
        with path.open() as f:
            ids.update(int(r["id"]) for r in csv.DictReader(f))
    TOTAL = len(ids)
    del ids
    if not TOTAL:
        raise RuntimeError("No input IDs")
    ThreadingHTTPServer(("127.0.0.1", PORT), Handler).serve_forever()
