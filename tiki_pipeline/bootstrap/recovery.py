"""Separate, single-writer pilot workspace. Never changes the main checkpoint."""
from pathlib import Path
import fcntl
import json
import math
import os
import resource
import sys
import time
import sqlite3
from tiki_pipeline.application.recovery import MODES, run, validate

ROOT = Path(__file__).resolve().parents[2]
BASE = ROOT/'output/recovery404'
STOP = BASE/'stop'


def replay(task):
    time.sleep(task['ms']/1000)
    return dict(status=404)


def cpu():
    return sum(r.ru_utime+r.ru_stime for r in
               (resource.getrusage(resource.RUSAGE_SELF),resource.getrusage(resource.RUSAGE_CHILDREN)))


def rss():
    # Sum process RSS, including the coordinator. Shared pages may be counted twice.
    stat = Path('/proc/self/task')/str(os.getpid())/'children'
    total = 0
    for pid in ['self',*stat.read_text().split()]:
        try:
            total += int(Path('/proc',pid,'statm').read_text().split()[1])
        except (OSError,IndexError):
            pass
    return round(total*os.sysconf('SC_PAGE_SIZE')/2**20,1)


def save(name, obj):
    tmp = BASE/(name+'.tmp')
    tmp.write_text(json.dumps(obj))
    tmp.replace(BASE/name)


def sample(cfg):
    tasks = json.loads((BASE/'sample.json').read_text())
    if len(tasks)!=100 or len({t['id'] for t in tasks})!=100:
        raise ValueError('Invalid frozen sample')
    return tasks[:cfg['size']]


def bench(cfg, tasks):
    results=[]
    for mode in MODES:
        rows=[]
        peak=rss()
        def record(row):
            nonlocal peak
            peak=max(peak,rss())
            rows.append(row)
            save('state.json',dict(action='benchmark',mode=mode,done=len(rows),total=len(tasks),
                                   results=results))
        start_cpu=cpu()
        start=time.monotonic()
        run(tasks,dict(cfg,mode=mode),replay,record,STOP.exists)
        elapsed=time.monotonic()-start
        used=cpu()-start_cpu
        if STOP.exists():
            return
        if {r['id'] for r in rows}!={t['id'] for t in tasks} or len(rows)!=len(tasks):
            raise RuntimeError('Batch coverage')
        gaps=[]
        for v in ('v1','v2'):
            stamps=sorted(r['start'] for r in rows if r['api']==v)
            gaps.extend(b-a for a,b in zip(stamps,stamps[1:]))
        if gaps and min(gaps)<1:
            raise RuntimeError('Rate violation')
        results.append(dict(mode=mode,seconds=round(elapsed,3),speed=round(len(rows)/elapsed,3),
                            p95=round(sorted(r['latency'] for r in rows)[math.ceil(.95*len(rows))-1],1),
                            cpu=round(used,3),rss=peak,done=len(rows),
                            gap=round(min(gaps),5) if gaps else None))
        save(mode+'.json',rows)
        print(results[-1],flush=True)
    save('benchmark.json',dict(config=cfg,results=results,at=time.strftime('%Y-%m-%d %H:%M:%S')))


def main():
    action=sys.argv[1]
    cfg=validate(json.loads(sys.argv[2]))
    with (BASE/'run.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        try:
            tasks=sample(cfg)
            if action in ('benchmark','compare'):
                bench(cfg,tasks)
            if action in ('distributed','compare') and not STOP.exists():
                from tiki_pipeline.adapters.outbound.distributed import replay_cluster
                result=replay_cluster(tasks,save,STOP)
                if result:
                    print(result,flush=True)
            elif action=='pilot':
                from tiki_pipeline.adapters.outbound.recovery_live import pilot
                pilot(BASE,cfg,tasks,save)
            elif action not in ('benchmark','compare','distributed'):
                raise ValueError(action)
            save('state.json',dict(action='stopped' if STOP.exists() else 'finished'))
        except Exception as exc:
            save('state.json',dict(action='error',error=type(exc).__name__))
            raise

if __name__=='__main__':
    main()
