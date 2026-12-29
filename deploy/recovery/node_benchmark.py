"""Standalone offline scheduling experiment. No endpoints, ID lists or API clients."""
import concurrent.futures as cf
import datetime
import json
import pathlib
import threading
import subprocess
import sys
import time
from collections import deque

ROOT = pathlib.Path(__file__).resolve().parents[2] if __name__ == '__main__' and '--trial' not in sys.argv else None
IMAGE = 'project2-recovery-worker:local'
PROFILES = (0, 150, 500)


def trial(sample, extra, workers):
    # Two synthetic lanes. Each lane can release at most one job per second.
    lanes = {v: deque() for v in ('v1', 'v2')}
    for index, (v, ms) in enumerate(sample):
        lanes[v].append((index, ms + extra))
    begin = time.monotonic()
    ready = {v: begin for v in lanes}
    completed = []
    starts = {v: [] for v in lanes}
    with cf.ThreadPoolExecutor(max_workers=workers) as pool:
        pending = {}
        while pending or any(lanes.values()):
            now = time.monotonic()
            available = [v for v in lanes if lanes[v]]
            if not available or len(pending) == workers:
                timeout = None
            else:
                lane = min(available, key=ready.get)
                timeout = max(ready[lane] - now, 0)
                if not timeout:
                    index, delay = lanes[lane].popleft()
                    # Start acknowledgement prevents queueing behind a busy worker.
                    ack = threading.Event()
                    def start_job(index, delay, ack, lane):
                        start = time.monotonic()
                        starts[lane].append(start)
                        ack.set()
                        time.sleep(delay / 1000)
                        return index, start, time.monotonic()
                    f = pool.submit(start_job, index, delay, ack, lane)
                    pending[f] = lane
                    if not ack.wait(5):
                        raise RuntimeError('No worker acknowledgement')
                    ready[lane] = starts[lane][-1] + 1
                    continue
            if not pending:
                time.sleep(timeout)
                continue
            for f in cf.wait(pending,timeout=timeout,return_when=cf.FIRST_COMPLETED).done:
                completed.append(f.result())
                del pending[f]
    elapsed = time.monotonic() - begin
    if sorted(r[0] for r in completed) != list(range(100)):
        raise ValueError('Incomplete sample')
    gaps = [b-a for seq in starts.values() for a,b in zip(seq,seq[1:])]
    if min(gaps) < 1:
        raise ValueError('Rate violation')
    latency = sorted((b-a)*1000 for _,a,b in completed)
    return dict(workers=workers,seconds=round(elapsed,3),speed=round(100/elapsed,4),
                p95=round(latency[94],1),min_gap=round(min(gaps),6),done=100)


def node(ms):
    sample = json.load(sys.stdin)
    if len(sample)!=100 or ms not in PROFILES or any(not 0<m<1000 for _,m in sample):
        raise ValueError('Expected the original 100 simulated delays')
    for w in (1,2,3):
        print(json.dumps(trial(sample,ms,w)),flush=True)


def profile(ms, sample):
    code = pathlib.Path(__file__).read_text()
    cmd = ['docker','run','--rm','-i','--network','none','--read-only','--cap-drop','ALL',
           '--security-opt','no-new-privileges:true','--memory','96m','--cpus','1',
           IMAGE,'python','-B','-c',code,'--trial',str(ms)]
    result = subprocess.run(cmd,input=json.dumps(sample),capture_output=True,text=True,timeout=410)
    if result.returncode:
        raise RuntimeError(result.stderr[:400])
    rows = [json.loads(line) for line in result.stdout.splitlines()]
    if [r['workers'] for r in rows] != [1,2,3]:
        raise ValueError('Missing trial')
    fastest = min(r['seconds'] for r in rows)
    choice = min(r['workers'] for r in rows if r['seconds']<=fastest*1.02)
    return dict(extra_ms=ms,rows=rows,choice=choice)


def main():
    work = ROOT/'output/recovery404'
    sample = [(r['api'],r['ms']) for r in json.loads((work/'sample.json').read_text())]
    with cf.ThreadPoolExecutor(max_workers=3) as pool:
        results = list(pool.map(lambda ms:profile(ms,sample),PROFILES))
    record = dict(at=datetime.datetime.now().astimezone().isoformat(timespec='seconds'),profiles=results)
    tmp = work/'node-benchmark.tmp'
    tmp.write_text(json.dumps(record,indent=2))
    tmp.replace(work/'node-benchmark.json')
    print(json.dumps(results))


if __name__ == '__main__':
    if '--trial' in sys.argv:
        node(int(sys.argv[-1]))
    else:
        main()
