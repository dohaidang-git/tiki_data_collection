"""Bounded scheduling. Only the coordinator writes results."""
from concurrent.futures import ThreadPoolExecutor, ProcessPoolExecutor, FIRST_COMPLETED, wait
from collections import deque
from contextlib import ExitStack
import multiprocessing as mp
import threading
import time

MODES = ('sequential', 'threads', 'processes')
APIS = ('v1','v2')
_local = threading.local()


def validate(cfg):
    if not isinstance(cfg,dict) or set(cfg) != {'mode','v1','v2','size'}:
        raise ValueError('Invalid configuration')
    if cfg['mode'] not in MODES or any(type(cfg[k]) is not int or not 1 <= cfg[k] <= cap
                                       for k,cap in [('v1',4),('v2',4),('size',100)]):
        raise ValueError('Invalid settings')
    return cfg


def _init(gate, halt, request):
    _local.gate, _local.halt, _local.request = gate, halt, request


def _execute(task):
    gate, halt = _local.gate, _local.halt
    with gate.get_lock():
        if halt.is_set() or halt.wait(max(0, gate.value-time.monotonic())):
            return None
        start = time.monotonic()
        gate.value = start + 1.0
    result = _local.request(task)
    if result['status'] in (401,403,429):
        halt.set()
    return dict(id=task['id'], api=task['api'], start=start,
                latency=(time.monotonic()-start)*1000, **result)


def run(tasks, cfg, request, record, cancelled):
    validate(cfg)
    if len(tasks)>cfg['size'] or len({t['id'] for t in tasks})!=len(tasks):
        raise ValueError('Invalid batch')
    ctx = mp.get_context('spawn')
    halt = ctx.Event()
    queues = {v:deque() for v in APIS}
    for task in tasks:
        queues[task['api']].append(task)
    gates = {v:ctx.Value('d',0.0) for v in APIS}
    mode = cfg['mode']
    if mode == 'sequential':
        # Alternate APIs to give a single worker the same two rate budgets.
        while any(queues.values()):
            for v in APIS:
                if cancelled() or halt.is_set():
                    return
                if queues[v]:
                    _init(gates[v],halt,request)
                    record(_execute(queues[v].popleft()))
        return
    with ExitStack() as stack:
        pools = {}
        for v in APIS:
            args = dict(max_workers=cfg[v],initializer=_init,initargs=(gates[v],halt,request))
            pool = (ProcessPoolExecutor(mp_context=ctx,**args) if mode=='processes'
                    else ThreadPoolExecutor(**args))
            pools[v] = stack.enter_context(pool)
        pending = {}
        try:
            while pending or any(queues.values()):
                if cancelled():
                    halt.set()
                for v in APIS:
                    while queues[v] and list(pending.values()).count(v)<cfg[v] and not halt.is_set():
                        pending[pools[v].submit(_execute,queues[v].popleft())] = v
                if not pending:
                    break
                for future in wait(pending,timeout=.15,return_when=FIRST_COMPLETED).done:
                    pending.pop(future)
                    result = future.result()
                    if result is not None:
                        record(result)
        finally:
            halt.set()
