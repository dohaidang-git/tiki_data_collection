"""Read-only stratified sample, frozen for comparisons across executors."""
from pathlib import Path
import json
import random
import sqlite3
from contextlib import closing

V1 = 'https://api.tiki.vn/product-detail/api/v1/products/'
V2 = 'https://tiki.vn/api/v2/products/'


def prepare(root, logs, target):
    groups = {V2: [], V1: [], None: []}
    seen = set()
    for version in ('v1','v2'):
        path = root / 'output/checkpoints' / version / 'checkpoint.sqlite3'
        with closing(sqlite3.connect(path.as_uri()+'?mode=ro', uri=True)) as db:
            for i, src, error, valid in db.execute('SELECT id,source,error,payload IS NOT NULL FROM result'):
                if i in seen:
                    raise ValueError('Duplicate ID across partitions')
                seen.add(i)
                if not valid and error == 'HTTP 404':
                    groups[src].append(i)
    latency = {}
    for v in ('v1','v2'):
        times = []
        with (logs/v/'http-errors.jsonl').open() as f:
            for line in f:
                e = json.loads(line)
                if e.get('http_status') == 404 and e.get('response_time_ms',0)>0:
                    times.append(e['response_time_ms'])
        latency[v] = sorted(times)
    rng = random.Random(404)
    sample = []
    for src, count in [(V2,54),(V1,44),(None,2)]:
        dest = 'v1' if src==V2 else 'v2'
        for i in rng.sample(sorted(groups[src]),count):
            sample.append(dict(id=i, source=src, api=dest))
    rng.shuffle(sample)
    for v in latency:
        tasks = [t for t in sample if t['api']==v]
        times = latency[v]
        delays = [times[int((j+.5)*len(times)/len(tasks))] for j in range(len(tasks))]
        rng.shuffle(delays)
        print(v,len(times),len(tasks),min(delays),max(delays),sum(delays)/len(tasks))
        for t, delay in zip(tasks,delays):
            t['ms'] = delay
    with target.open('x') as f:
        json.dump(sample,f)

if __name__ == '__main__':
    import sys
    prepare(*(Path(arg).resolve() for arg in sys.argv[1:]))
