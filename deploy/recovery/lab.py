"""Isolated latency replay. Workers have no network route outside Compose."""
import json
import os
import socket
import sys
import time
from pathlib import Path
from collections import deque
import redis

db = redis.Redis(host='broker', decode_responses=True, socket_timeout=4)
NODE = socket.gethostname()


def usage():
    return [time.process_time(), int(Path('/proc/self/statm').read_text().split()[1])
            * os.sysconf('SC_PAGE_SIZE')]


def worker():
    while True:
        db.hset('ready', NODE, json.dumps(usage()))
        msg = db.blpop('work',timeout=1)
        if not msg:
            continue
        task = json.loads(msg[1])
        api = task['api']
        start = time.monotonic()
        db.rpush('events',json.dumps(dict(event='start',api=api,start=start)))
        time.sleep(task['ms']/1000)
        db.rpush('events',json.dumps(dict(event='row',api=api,id=task['id'],node=NODE,
                                         status=404,start=start,latency=(time.monotonic()-start)*1000,
                                         usage=usage())))


def broker_stats():
    cpu = db.info('cpu')
    return [cpu['used_cpu_sys']+cpu['used_cpu_user'], db.info('memory')['used_memory_rss']]


def bridge():
    tasks=json.load(sys.stdin)
    if not 1<=len(tasks)<=100 or len({r['id'] for r in tasks})!=len(tasks):
        raise ValueError('Expected a unique 1–100 ID sample')
    queues={'v1':deque(),'v2':deque()}
    for task in tasks:
        if not 0<=task['ms']<=30000:
            raise ValueError('Invalid replay latency')
        queues[task['api']].append(task)
    deadline=time.monotonic()+12
    while db.hlen('ready')!=3:
        if time.monotonic()>deadline:
            raise TimeoutError('Three workers required')
        time.sleep(.1)
    initial = {k:json.loads(v) for k,v in db.hgetall('ready').items()}
    initial.update(broker=broker_stats(),bridge=usage())
    last=initial.copy()
    peak=0
    left=len(tasks)
    ready={v:0 for v in queues}
    started=time.monotonic()
    print(json.dumps(dict(event='ready',nodes=sorted(db.hkeys('ready')))),flush=True)
    while left:
        now=time.monotonic()
        if now-started>max(20,len(tasks)*2+10):
            raise TimeoutError('Incomplete replay')
        for api,queue in queues.items():
            if queue and now>=ready[api]:
                # No further release on this lane until a worker confirms actual start.
                ready[api]=float('inf')
                db.rpush('work',json.dumps(queue.popleft()))
        delay=min([.5]+[max(.001,ready[k]-now) for k,q in queues.items() if q])
        # BLPOP timeouts are coarse. Poll close to the next permitted start.
        if delay<.15:
            message=db.lpop('events')
            if not message:
                time.sleep(min(.01,delay))
                continue
        else:
            event=db.blpop('events',timeout=delay-.12)
            if not event:
                continue
            message=event[1]
        row=json.loads(message)
        if row['event']=='start':
            ready[row['api']]=row['start']+1.0
        else:
            left-=1
            last[row['node']]=row.pop('usage')
            last.update(broker=broker_stats(),bridge=usage())
            peak=max(peak,sum(r[1] for r in last.values()))
            print(json.dumps(row),flush=True)
    print(json.dumps(dict(event='finished',seconds=time.monotonic()-started,
                          cpu=sum(last[k][0]-v[0] for k,v in initial.items()),
                          rss=peak/2**20)),flush=True)


if __name__=='__main__':
    if sys.argv[1:]==['bridge']:
        bridge()
    else:
        worker()
