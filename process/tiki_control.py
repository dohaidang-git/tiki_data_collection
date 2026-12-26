"""User service control for Project_2. State survives timer ticks and reboot."""
import os
from pathlib import Path
import signal
import subprocess
import sys
import threading
from datetime import datetime
import discord_notify
import tiki_settings

STATE = Path.home() / ".local/state/project2-tiki"
DRIVE = Path("/mnt/tiki")
VERSIONS = ("v1", "v2")
UNITS = [f"tiki-extract@{v}.service" for v in VERSIONS]


def ctl(*args):
    subprocess.run(["systemctl", "--user", *args], check=True)


class Guard:
    def __init__(self, limiter, version):
        self.limiter = limiter
        self.version = version
        signal.signal(signal.SIGINT, lambda *_: limiter.pause("systemd stop"))
        threading.Thread(target=self.watch, daemon=True).start()

    def paused(self):
        if (STATE / "paused").exists():
            self.limiter.pause("Tạm dừng chung · xem ~/.local/state/project2-tiki/paused")
        return self.limiter.stop.is_set()

    def watch(self):
        while not self.limiter.stop.wait(0.2):
            if self.paused():
                break

    def block(self, product_id):
        self.limiter.pause("HTTP 403")
        message = (f"HTTP 403 · {self.version} · ID {product_id} · "
                   f"{datetime.now().astimezone().isoformat(timespec='seconds')}")
        print(message, flush=True)
        try:
            with (STATE / "paused").open("x") as f:
                f.write(message)
        except FileExistsError:
            return
        except OSError:
            ctl("--no-block", "stop", "tiki-watch.timer", *UNITS)
            raise
        ctl("--no-block", "start", "tiki-watch.service")


def tick():
    pause = STATE / "paused"
    if pause.exists():
        reason = pause.read_text()
        if reason.startswith("HTTP 403") and not (STATE / "sent").exists():
            url = discord_notify.SECRET.read_text().strip()
            if not discord_notify.valid(url):
                raise RuntimeError("Invalid Discord configuration")
            try:
                discord_notify.post(url, f"**Project_2** · {reason}. Đã yêu cầu dừng V1 và V2. "
                                    "Kiểm tra quyền truy cập. Chỉ chạy tiếp bằng lệnh resume.")
            except Exception as exc:
                raise RuntimeError(f"Discord failed: {type(exc).__name__}") from None
            (STATE / "sent").touch()
        return
    if not DRIVE.is_mount():
        print("Waiting for output drive")
        return
    for version, unit in zip(VERSIONS, UNITS):
        if not (STATE / (version + ".done")).exists():
            ctl("--no-block", "start", unit)


def run(version):
    if (STATE / "paused").exists() or (STATE / (version + ".done")).exists():
        return 0
    os.environ["TIKI_MANAGED"] = "1"
    # Import under its normal name so both split workers share this module.
    import extract_split
    config = tiki_settings.load(STATE)[version]
    sys.argv = tiki_settings.flags(version, config)
    tiki_settings.write(STATE, version+".active.json",
                        dict(pid=os.getpid(), config=config, invocation=os.getenv("INVOCATION_ID")))
    status = extract_split.run_split(version, "Managed Tiki extractor")
    if status in (0, 1):
        tiki_settings.write(STATE, version+".done", config["limit"])
        return 0
    if status == 2 and not (STATE / "paused").exists():
        # Preserve a deliberate pause (low space or exhausted retries).
        try:
            with (STATE / "paused").open("x") as f:
                f.write(f"{version} paused; check journal")
        except FileExistsError:
            pass
    return status


def main(action):
    STATE.mkdir(mode=0o700, parents=True, exist_ok=True)
    if action in VERSIONS:
        return run(action)
    if action == "tick":
        tick()
    elif action == "pause":
        (STATE / "paused").touch()
        ctl("stop", *UNITS)
    elif action == "resume":
        if (STATE / "paused").exists():
            ctl("stop", *UNITS)
            ctl("stop", "tiki-watch.service")
            (STATE / "sent").unlink(missing_ok=True)
            # Only explicit resume may reopen a completed, limited run.
            settings = tiki_settings.load(STATE)
            for v in VERSIONS:
                done = STATE / (v + ".done")
                if done.exists():
                    prior = done.read_text().strip()
                    limit = settings[v]["limit"]
                    if prior.isdecimal() and (limit is None or limit > int(prior)):
                        done.unlink()
            (STATE / "paused").unlink()
        ctl("start", "tiki-watch.timer", "tiki-watch.service")
    else:
        raise SystemExit("Use pause or resume")


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
