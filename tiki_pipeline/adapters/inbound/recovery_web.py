"""Operator commands for a bounded recovery sample. No background auto-start."""
from pathlib import Path
import json
import subprocess
import time
from tiki_pipeline.application.recovery import validate

ROOT=Path(__file__).resolve().parents[3]
BASE=ROOT/'output/recovery404'
job=None
kind=None


def read(name, default=None):
    try:
        return json.loads((BASE/name).read_text())
    except FileNotFoundError:
        return default


def busy():
    return job is not None and job.poll() is None


def status():
    return dict(busy=busy(),config=read('settings.json',dict(mode='threads',v1=2,v2=2,size=100)),
                state=read('state.json',{}),benchmark=read('benchmark.json'),
                node_benchmark=read('node-benchmark.json'),
                distributed=read('distributed.json',{}).get('summary'),
                pilot=read('pilot.json'),available=(BASE/'sample.json').exists(),
                failed=job is not None and job.poll() not in (None,0))


def command(body,state):
    global job,kind
    if type(body) is not dict:
        raise ValueError()
    action=body['action']
    if action=='stop':
        if busy():
            (BASE/'stop').touch()
        return
    if action not in ('save','benchmark','distributed','compare','pilot'):
        raise ValueError()
    if busy():
        raise BlockingIOError()
    cfg=validate(body['config'])
    if action=='pilot':
        if body.get('confirmed') is not True or not (state/'paused').exists():
            raise BlockingIOError()
        for api in ('v1','v2'):
            unit='tiki-extract@'+api+'.service'
            if subprocess.check_output(['systemctl','--user','show',unit,'-p','ActiveState','--value'],
                                       text=True,timeout=4).strip()!='inactive':
                raise BlockingIOError()
    if not (BASE/'sample.json').is_file():
        raise FileNotFoundError()
    tmp=BASE/'settings.tmp'
    tmp.write_text(json.dumps(cfg))
    tmp.replace(BASE/'settings.json')
    if action=='save':
        return
    (BASE/'stop').unlink(missing_ok=True)
    (BASE/'state.json').unlink(missing_ok=True)
    kind=action
    job=subprocess.Popen([ROOT/'.venv/bin/python','-B','-m','tiki_pipeline.bootstrap.recovery',
                          action,json.dumps(cfg)],cwd=ROOT,stdin=subprocess.DEVNULL)
