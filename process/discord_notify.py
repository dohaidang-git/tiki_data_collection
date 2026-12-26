"""Discord notifications for Tiki. Secrets stay outside the repository."""
import os
import json
import time
import re
import urllib.request
from pathlib import Path
from threading import Thread
from queue import Queue, Full

SECRET = Path.home()/".config"/"project_2_tiki"/"webhook"

def valid(url):
    return bool(re.fullmatch(r'https://(?:canary\.|ptb\.)?discord(?:app)?\.com/api/(?:v\d+/)?webhooks/\d+/[\w.-]+', url))

def post(url, message):
    data = json.dumps({"content": message[:1900], "allowed_mentions":{"parse":[]}}).encode()
    request = urllib.request.Request(url, data, {"Content-Type":"application/json","User-Agent":"TikiPipeline/1.0"})
    with urllib.request.urlopen(request, timeout=5) as response:
        if not 200 <= response.status < 300:
            raise ValueError("Discord response")

class Discord:
    def __init__(self, label):
        self.label = label
        self.queue = Queue(8)
        self.thread = None
        self.last = time.monotonic()
        try:
            self.url = os.getenv("DISCORD_WEBHOOK_URL") or (SECRET.read_text().strip() if SECRET.exists() else "")
            if valid(self.url):
                self.thread = Thread(target=self.worker, daemon=True)
                self.thread.start()
            elif self.url:
                print("Webhook Discord không hợp lệ.")
        except Exception:
            self.thread = None
            print("Không thể bật Discord.")

    def worker(self):
        while True:
            msg = self.queue.get()
            if msg is None:
                return
            try:
                post(self.url, msg)
            except Exception as e:
                print("Discord gửi thất bại", type(e).__name__, getattr(e,"code",""), flush=True)

    def send(self, msg):
        if self.thread:
            try:
                self.queue.put_nowait(f"**Tiki · {self.label}** | {msg}")
            except Full:
                print("Discord bận, bỏ qua thông báo.")

    def progress(self, msg):
        if time.monotonic()-self.last >= 900:
            self.last = time.monotonic()
            self.send(msg)

    def close(self):
        if self.thread:
            try:
                self.queue.put_nowait(None)
            except Full:
                return
            self.thread.join(6)

if __name__ == "__main__":
    from getpass import getpass
    url = getpass("Discord webhook URL (nhập ẩn): ").strip()
    if not valid(url):
        raise SystemExit("URL không hợp lệ.")
    try:
        post(url, "Tiki · Kiểm tra kết nối Discord thành công.")
    except Exception as e:
        raise SystemExit(f"Không gửi được tin thử ({type(e).__name__}).") from None
    SECRET.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    with os.fdopen(os.open(SECRET,os.O_WRONLY|os.O_CREAT|os.O_TRUNC|os.O_NOFOLLOW,0o600),"w") as f:
        os.fchmod(f.fileno(),0o600)
        f.write(url)
    print("Đã lưu webhook.")
