"""Independent V1/V2 processes with disjoint input and separate checkpoints."""
from collections import deque
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
import time
import random
import json
from extract_data_from_id import EndpointFailure, fetch, init_worker, main
from extract_dual_api import ENDPOINTS, COOLDOWN, RETRIES


def prepare_partition(db, version, previous):
    # Keep ownership fixed across restarts, regardless of how fast each job runs.
    plan = previous.parent / "handoff.json"
    db.execute("CREATE TEMP TABLE handoff(id INTEGER PRIMARY KEY)")
    if plan.exists():
        assigned = json.loads(plan.read_text())
        if not isinstance(assigned, list) or any(type(i) is not int for i in assigned):
            raise ValueError("Invalid V2 to V1 handoff")
        db.executemany("INSERT INTO handoff VALUES (?)", ((i,) for i in assigned))
    db.execute("""
        DELETE FROM input
        WHERE (position % 2 = 1 OR id IN (SELECT id FROM handoff)) != ?
    """, (version == "v1",))
    # Exclude historical results from the peer as well as our own checkpoint.
    peer = previous.parent / ("v2" if version == "v1" else "v1") / "checkpoint.sqlite3"
    if peer.is_file():
        db.commit()
        db.execute("ATTACH DATABASE ? AS peer", (peer.resolve().as_uri() + "?mode=ro",))
        try:
            db.execute("""
                DELETE FROM input
                WHERE id IN (
                    SELECT id FROM peer.result
                    WHERE payload IS NOT NULL OR error IN
                        ('HTTP 500','HTTP 404','curl: (22) The requested URL returned error: 404')
                )
            """)
            db.commit()
        finally:
            db.execute("DETACH DATABASE peer")
    if not previous.is_file() or db.execute("SELECT 1 FROM result LIMIT 1").fetchone():
        return
    db.commit()
    db.execute("ATTACH DATABASE ? AS old", (previous.resolve().as_uri() + "?mode=ro",))
    try:
        columns = {row[1] for row in db.execute("PRAGMA old.table_info(result)")}
        source = "r.source" if "source" in columns else "NULL"
        # Preserve the original source. Renumber successes densely inside this partition.
        db.execute(f"""
            INSERT INTO result(id, payload, error, source, seq)
            SELECT r.id, r.payload, r.error, {source},
                   CASE WHEN r.payload IS NOT NULL THEN
                       row_number() OVER (PARTITION BY r.payload IS NULL ORDER BY i.position)
                   END
            FROM old.result r JOIN input i ON r.id = i.id
            WHERE r.payload IS NOT NULL OR r.error IN
                ('HTTP 500','HTTP 404','curl: (22) The requested URL returned error: 404')
        """)
        db.commit()
    finally:
        db.execute("DETACH DATABASE old")


def consume_partition(db, workers, limiter, endpoints):
    endpoint, = endpoints
    ids = db.execute("SELECT id FROM work ORDER BY rowid")
    pending = {}
    retries = deque()
    ready = 0
    finished = False
    with ThreadPoolExecutor(workers, initializer=init_worker) as pool:
        try:
            while pending or not limiter.stop.is_set():
                # Schedule only when a slot opens. Waiting requests must not
                # continue to fire after a different worker reports an outage.
                timeout = None
                probing = any(attempt for _, attempt in pending.values())
                can_retry = retries and not pending
                can_start = not finished and not retries and not probing and len(pending) < workers
                if not limiter.stop.is_set() and (can_retry or can_start):
                    timeout = max(0, ready - time.monotonic())
                    if timeout == 0:
                        if can_retry:
                            product_id, attempt = retries.popleft()
                        else:
                            row = next(ids, None)
                            if row is None:
                                finished = True
                                continue
                            product_id, attempt = row[0], 0
                        task = pool.submit(fetch, product_id, limiter, endpoint, single_attempt=True,
                                           retry_offset=attempt)
                        pending[task] = (product_id, attempt)
                        ready = time.monotonic() + limiter.interval * random.uniform(0.7, 1.5)
                        continue
                if not pending:
                    if timeout is None:
                        break
                    limiter.stop.wait(timeout)
                    continue
                done, _ = wait(pending, timeout=timeout, return_when=FIRST_COMPLETED)
                for task in done:
                    product_id, attempt = pending.pop(task)
                    try:
                        result = task.result()
                    except EndpointFailure as error:
                        if attempt >= RETRIES:
                            if error.status == 500:
                                print(f"Skipping ID {product_id} after {attempt} retries: {error}", flush=True)
                            else:
                                limiter.pause(f"{endpoint} exhausted retries: {error}")
                            yield product_id, None, str(error), endpoint
                            continue
                        # Nếu là lỗi mạng/timeout (status is None) chỉ nghỉ ngắn 5-15s thay vì 150s
                        if error.status is None:
                            delay = 5 * (attempt + 1)
                        else:
                            delay = max(COOLDOWN, error.retry_after)
                        ready = max(ready, time.monotonic() + delay)
                        retries.appendleft((product_id, attempt + 1))
                        print(f"{endpoint} {error}, retry {attempt+1}/{RETRIES} in {delay:.0f}s", flush=True)
                        continue
                    if result is not None:
                        yield (*result, endpoint)
        finally:
            limiter.stop.set()
            ids.close()


def run_split(version, description):
    endpoint, rate = {"v1": (ENDPOINTS[0], 1), "v2": (ENDPOINTS[1], 5)}[version]
    return main(endpoints=(endpoint,), description=description, consumer=consume_partition,
                default_rate=rate, partition=version, prepare=prepare_partition)
