"""Bounded per-worker telemetry, separate from the durable checkpoints."""
from collections import deque
import json
import os
from pathlib import Path
import re
import threading
import time

RUNTIME = Path(os.environ.get("XDG_RUNTIME_DIR") or f"/run/user/{os.getuid()}") / "project2-tiki"


class Live:
    def __init__(self, version):
        self.path = RUNTIME / (version + ".json")
        self.lock = threading.Lock()
        self.pending = {}
        self.finished = deque(maxlen=100)
        self.progress = None
        self.warned = False
        self.publish()

    def publish(self):
        try:
            self.path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
            tmp = self.path.with_suffix(".tmp")
            tmp.write_text(json.dumps(dict(pid=os.getpid(), pending=list(self.pending.values()),
                                           finished=list(self.finished), progress=self.progress), ensure_ascii=False))
            tmp.replace(self.path)
        except OSError as exc:
            if not self.warned:
                print("Live log unavailable:", type(exc).__name__, flush=True)
                self.warned = True

    def start(self, product_id, attempt):
        with self.lock:
            self.pending[product_id] = dict(id=product_id, attempt=attempt, ts=time.time())
            self.publish()

    def finish(self, product_id, started, status, error=None):
        with self.lock:
            row = self.pending.pop(product_id, None)
            if row is None:
                return
            if error:
                error = re.sub(r"https?://\S+", "", str(error))[:240].strip()
            row.update(ts=time.time(), ms=round((time.monotonic()-started)*1000),
                       status=status, error=error)
            self.finished.appendleft(row)
            self.publish()

    def update(self, completed, todo, products, part_size):
        with self.lock:
            self.progress = dict(completed=completed, todo=todo, products=products, size=part_size)
            self.publish()
