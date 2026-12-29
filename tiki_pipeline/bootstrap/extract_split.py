"""Independent V1/V2 processes with disjoint input and separate checkpoints."""
from collections import deque
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
import time
import random
from tiki_pipeline.adapters.outbound.checkpoint import prepare_partition
from tiki_pipeline.domain.policy import retry_delay
from tiki_pipeline.bootstrap.extract_data_from_id import EndpointFailure, fetch, init_worker, main
from tiki_pipeline.bootstrap.extract_dual_api import ENDPOINTS, COOLDOWN, RETRIES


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
                        delay = retry_delay(attempt + 1, error.status, error.retry_after)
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
