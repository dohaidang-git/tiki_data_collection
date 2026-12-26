"""Create a new local SQLite snapshot, including committed WAL pages."""
import argparse
import shutil
import sqlite3
from contextlib import closing
from pathlib import Path
from datetime import datetime

ROOT = Path(__file__).resolve().parents[1]
BASE = Path.home()/".local/share/project2-backups"


def backup(root, dest):
    dest.mkdir(mode=0o700, parents=True, exist_ok=False)
    src = root/"output/checkpoints"
    for name in (".", "v1", "v2"):
        db = src/name/"checkpoint.sqlite3"
        if not db.is_file() and name == ".":
            continue
        target = dest/"checkpoints"/name/db.name
        target.parent.mkdir(parents=True, exist_ok=True)
        with closing(sqlite3.connect(db.as_uri()+"?mode=ro",uri=True)) as original, closing(sqlite3.connect(target)) as copy:
            original.backup(copy, pages=1024)
            if copy.execute("pragma quick_check").fetchall() != [("ok",)]:
                raise RuntimeError(target)
            print(target, copy.execute("select count(*) from result").fetchone()[0], flush=True)
    if (src/"handoff.json").exists():
        shutil.copy2(src/"handoff.json",dest/"checkpoints/handoff.json")
    shutil.copy2(src/".ready",dest/"checkpoints/.ready")
    shutil.copytree(Path.home()/".local/state/project2-tiki",dest/"state")
    for u in (Path.home()/".config/systemd/user").glob("tiki-*"):
        if u.is_file():
            shutil.copy2(u,dest/u.name)
    (dest/"COMPLETE").touch()


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--root",type=Path,default=ROOT)
    parser.add_argument("--dest",type=Path,default=BASE/datetime.now().strftime("%Y%m%d-%H%M%S"))
    args=parser.parse_args()
    backup(args.root.resolve(),args.dest.resolve())
