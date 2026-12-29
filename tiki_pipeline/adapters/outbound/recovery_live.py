"""Explicit pilot only. Never write to the V1/V2 result tables."""
from pathlib import Path
import sqlite3
import time
from contextlib import closing
from tiki_pipeline.application.recovery import run
from .recovery_sample import V1,V2
from . import tiki
from .discord_notify import Discord

STATE = Path.home()/'.local/state/project2-tiki'
BASE = Path(__file__).resolve().parents[3]/'output/recovery404'


def request(task):
    if not hasattr(tiki.worker, 'client'):
        tiki.init_worker()
    if (BASE/'stop').exists() or not (STATE/'paused').exists():
        return dict(status=0, error='Stopped')
    endpoint = {'v1':V1,'v2':V2}[task['api']]
    try:
        _,payload,error = tiki.fetch(task['id'],tiki.RateLimiter(1),endpoint,single_attempt=True)
        return dict(status=200 if payload else 404 if error=='HTTP 404' else 0,
                    payload=payload,error=error)
    except tiki.EndpointFailure as exc:
        status=exc.status or 0
        # HTML challenges with HTTP 200 also require manual review.
        if status in (401,403,429,200):
            (BASE/'stop').touch()
        return dict(status=0 if status==200 else status,error=str(exc)[:160])


def pilot(base,cfg,tasks,save):
    if not (STATE/'paused').exists():
        raise RuntimeError('Pause primary collectors first')
    stop=base/'stop'
    with closing(sqlite3.connect(base/'pilot.sqlite3')) as db:
        db.execute('''CREATE TABLE IF NOT EXISTS result(
           id INTEGER PRIMARY KEY, api TEXT, status INTEGER, payload TEXT,
           error TEXT, latency REAL, stamp INTEGER)''')
        db.execute('''CREATE TABLE IF NOT EXISTS attempt(
           id INTEGER, api TEXT, status INTEGER, latency REAL, stamp INTEGER)''')
        done={i:s for i,s in db.execute('SELECT id,status FROM result')}
        todo=[t for t in tasks if t['id'] not in done]
        def progress(reason=None):
            values=[done.get(t['id']) for t in tasks]
            info=dict(action='pilot',mode=cfg['mode'],total=len(tasks),
                      done=sum(s is not None for s in values),saved=values.count(200),
                      missing=values.count(404),review=sum(s not in (None,200,404) for s in values),
                      reason=reason)
            save('pilot.json',info)
            save('state.json',info)
        reasons=[]
        def record(row):
            stamp=int(time.time())
            status=row['status']
            blocked=status in (401,403,429) or (status==0 and stop.exists())
            with db:
                db.execute('INSERT INTO attempt VALUES(?,?,?,?,?)',
                           (row['id'],row['api'],status,row['latency'],stamp))
                if not blocked:
                    db.execute('INSERT INTO result VALUES(?,?,?,?,?,?,?)',
                               (row['id'],row['api'],status,row.get('payload'),
                                row.get('error'),row['latency'],stamp))
                    done[row['id']]=status
            if blocked:
                stop.touch()
                if status == 403 and "HTTP 403" not in reasons:
                    notice = Discord("Recovery 404")
                    try:
                        notice.send(f"HTTP 403 · {row['api']} · ID {row['id']} · Đã dừng mẫu")
                    finally:
                        notice.close()
                if status:
                    reasons.insert(0,f"HTTP {status}")
                else:
                    reasons.append("Stopped")
            progress(reasons[0] if reasons else None)
        progress()
        if todo:
            # Keep the fixed rate across two consecutive starts, too.
            time.sleep(1)
            run(todo,cfg,request,record,lambda: stop.exists() or not (STATE/'paused').exists())
