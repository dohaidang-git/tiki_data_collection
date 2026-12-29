"""Compose lifecycle and verified 3-worker Redis replay. No production endpoints."""
from collections import Counter
from datetime import datetime
from pathlib import Path
import json
import math
import secrets
import subprocess
import threading
import time
import queue

ROOT=Path(__file__).resolve().parents[3]


def summarize(tasks,rows,nodes,stats,startup):
    expected={t['id']:t['api'] for t in tasks}
    if len(rows)!=len(tasks) or expected!={r['id']:r['api'] for r in rows}:
        raise RuntimeError('Missing, duplicate or misrouted result')
    counts=Counter(r['node'] for r in rows)
    if len(set(nodes))!=3 or counts.keys()-set(nodes):
        raise RuntimeError('Worker identity mismatch')
    gaps=[]
    for api in ('v1','v2'):
        stamps=sorted(r['start'] for r in rows if r['api']==api)
        gaps.extend(b-a for a,b in zip(stamps,stamps[1:]))
    if gaps and min(gaps)<1:
        raise RuntimeError('Rate violation')
    elapsed=stats['seconds']
    return dict(mode='distributed',seconds=round(elapsed,3),speed=round(len(rows)/elapsed,3),
                p95=round(sorted(r['latency'] for r in rows)[math.ceil(.95*len(rows))-1],1),
                done=len(rows),gap=round(min(gaps),5) if gaps else None,
                cpu=round(stats['cpu'],3),rss=round(stats['rss'],1),
                startup=round(startup,3),nodes={n:counts[n] for n in nodes},
                at=datetime.now().isoformat(timespec='seconds'))


def stream(pipe,events):
    for line in pipe:
        events.put(line)
    events.put(None)


def replay_cluster(tasks,save,stop):
    if not 1<=len(tasks)<=100:
        raise ValueError('Pilot limit')
    cmd=['docker','compose','-f',str(ROOT/'deploy/recovery/compose.yaml'),
         '-p','project2-404-'+secrets.token_hex(5)]
    rows=[]
    nodes=[]
    started=time.monotonic()
    def progress():
        counts=Counter(r['node'] for r in rows)
        save('state.json',dict(action='benchmark',mode='distributed',done=len(rows),
                               total=len(tasks),nodes={n:counts[n] for n in nodes}))
    progress()
    proc=None
    try:
        subprocess.run(cmd+['up','-d','--no-build','--wait','--wait-timeout','30'],
                       check=True,timeout=50)
        if stop.exists():
            return
        proc=subprocess.Popen(cmd+['exec','-T','--index','1','worker','python','-u',
                                   'lab.py','bridge'],text=True,stdin=subprocess.PIPE,
                              stdout=subprocess.PIPE)
        events=queue.Queue()
        threading.Thread(target=stream,args=(proc.stdout,events),daemon=True).start()
        json.dump(tasks,proc.stdin)
        proc.stdin.close()
        while not stop.exists():
            if time.monotonic()-started>len(tasks)*2+90:
                raise TimeoutError('Replay timed out')
            try:
                line=events.get(timeout=.25)
            except queue.Empty:
                continue
            if line is None:
                raise RuntimeError('Redis bridge stopped before completion')
            event=json.loads(line)
            if event['event']=='ready':
                nodes=event['nodes']
                startup=time.monotonic()-started
                progress()
            elif event['event']=='row':
                rows.append(event)
                progress()
            elif event['event']=='finished':
                if proc.wait(timeout=10):
                    raise RuntimeError('Redis bridge failed')
                summary=summarize(tasks,rows,nodes,event,startup)
                save('distributed.json',dict(results=rows,summary=summary))
                return summary
    finally:
        if proc and proc.poll() is None:
            proc.terminate()
            proc.wait(timeout=5)
        subprocess.run(cmd+['down','--timeout','2'],timeout=30,check=True)
