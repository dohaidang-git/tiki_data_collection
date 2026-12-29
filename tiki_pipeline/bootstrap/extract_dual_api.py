"""Run two independent Tiki endpoints with a shared checkpoint."""
import sqlite3
import sys
import time
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
from dataclasses import dataclass

from tiki_pipeline.bootstrap.extract_data_from_id import API, EndpointFailure, fetch, init_worker, main

from tiki_pipeline.domain.policy import RETRIES, COOLDOWN, retry_delay

ENDPOINTS = (API, "https://tiki.vn/api/v2/products/")


@dataclass
class Source:
    url: str
    ids: sqlite3.Cursor
    current: int | None = None
    failures: int = 0
    ready: float = 0
    finished: bool = False


def consume_dual(db, workers, limiter, endpoints):
    """Keep one request in flight per source so cooldown applies before the next ID."""
    sources = []
    for index, url in enumerate(endpoints):
        rows = db.execute(
            "SELECT id FROM work WHERE (position - 1) % ? = ? ORDER BY rowid",
            (len(endpoints), index),
        )
        sources.append(Source(url, iter(rows)))

    pending = {}
    exhausted = []
    with ThreadPoolExecutor(workers, initializer=init_worker) as pool:
        try:
            while not limiter.stop.is_set():
                for source in sources:
                    if source.finished or source in pending.values():
                        continue
                    if source.current is None:
                        row = next(source.ids, None)
                        if row is None:
                            source.finished = True
                            continue
                        source.current = row[0]
                    if source.ready <= time.monotonic():
                        future = pool.submit(fetch, source.current, limiter, source.url, single_attempt=True,
                                           retry_offset=source.failures)
                        pending[future] = source

                deadlines = [s.ready for s in sources if not s.finished and s not in pending.values()]
                if not pending and not deadlines:
                    break
                timeout = max(0, min(deadlines) - time.monotonic()) if deadlines else None
                if not pending:
                    limiter.stop.wait(timeout)
                    continue
                done, _ = wait(pending, timeout=timeout, return_when=FIRST_COMPLETED)
                for future in done:
                    source = pending.pop(future)
                    try:
                        result = future.result()
                    except EndpointFailure as error:
                        source.failures += 1
                        if source.failures <= RETRIES:
                            delay = retry_delay(source.failures, error.status, error.retry_after)
                            source.ready = time.monotonic() + delay
                            print(f"{source.url} {error}. Retry {source.failures}/{RETRIES} "
                                  f"in {delay:.0f}s for ID {source.current}", flush=True)
                            continue
                        if error.status == 500:
                            print(f"Skipping ID {source.current} after {RETRIES} retries: {error}", flush=True)
                            yield source.current, None, str(error), source.url
                            source.current = None
                            source.failures = 0
                            continue
                        source.finished = True
                        exhausted.append(source.url)
                        print(f"Disabled {source.url} after {RETRIES} retries", flush=True)
                        yield source.current, None, str(error), source.url
                        continue
                    if result is not None:
                        if source.failures:
                            print(f"Recovered {source.url}", flush=True)
                        source.failures = 0
                        source.current = None
                        yield (*result, source.url)
            if exhausted and not limiter.reason:
                limiter.pause("Retries exhausted for " + ", ".join(exhausted))
        finally:
            limiter.stop.set()
            for source in sources:
                source.ids.close()


def cli():
    sys.exit(main(endpoints=ENDPOINTS, description=__doc__, consumer=consume_dual))
