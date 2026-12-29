"""Download Tiki products. Read product CSVs and resume from SQLite."""
import argparse
import fcntl
import math
import os
import sqlite3
import sys
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
from contextlib import closing
from itertools import islice
from pathlib import Path

from tiki_pipeline.adapters.outbound.discord_notify import Discord
from tiki_pipeline.adapters.outbound.checkpoint import SQLiteCheckpoint, initialize
from tiki_pipeline.adapters.outbound.files import FileExport, publish, read_ids, write_errors
from tiki_pipeline.adapters.outbound.tiki import (
    API, EndpointFailure, RateLimiter, clean_description, fetch, init_worker, worker,
)
from tiki_pipeline.application.collect import run
from tiki_pipeline.domain.policy import PART_SIZE

ROOT = Path(__file__).resolve().parents[2]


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


def collect(db, args, limiter, todo, endpoints, consumer):
    export = FileExport(db, args.output, args.storage)
    export.directory.mkdir(exist_ok=True)
    return run(
        lambda: consumer(db, args.workers, limiter, endpoints),
        SQLiteCheckpoint(db), export, args.notice, limiter, getattr(limiter, "live", None),
        todo=todo, rate=args.rate, show_sources=len(endpoints) > 1,
        directory=str(export.directory), emit=print,
    )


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
        from tiki_pipeline.adapters.inbound.tiki_control import Guard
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
        from tiki_pipeline.adapters.outbound.tiki_live import Live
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
        total, todo = initialize(
            db, args.storage != args.output, islice(read_ids(paths), args.limit),
            partition, prepare, previous,
        )
        print(f"{len(paths)} CSV, {total} unique IDs, {todo} pending", flush=True)
        return collect(db, args, limiter, todo, endpoints, consumer)


def cli():
    sys.exit(main())
