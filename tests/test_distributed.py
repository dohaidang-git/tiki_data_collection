"""Offline checks. Docker and the original 600K data are not required."""
from pathlib import Path
import sys
from unittest.mock import patch
import tempfile
import json
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from tiki_pipeline.adapters.outbound.distributed import summarize
from tiki_pipeline.adapters.inbound import recovery_web as web

tasks=[dict(id=i,api='v1' if i%2 else 'v2') for i in range(6)]
nodes=['a','b','c']
rows=[dict(t,start=i//2,node=nodes[i%3],latency=50) for i,t in enumerate(tasks)]
stats=dict(seconds=2.05,cpu=.02,rss=42)
assert summarize(tasks,rows,nodes,stats,3)['nodes']==dict.fromkeys(nodes,2)
for bad in [rows[:-1],rows[:-1]+rows[:1],rows[:-1]+[dict(rows[-1],start=1.99)],
            rows[:-1]+[dict(rows[-1],node='other')],rows[:-1]+[dict(rows[-1],api='v2')]]:
    try:
        summarize(tasks,bad,nodes,stats,3)
    except RuntimeError:
        continue
    raise AssertionError('Expected validation failure')
with tempfile.TemporaryDirectory() as tmp,patch.object(web,'BASE',Path(tmp)),patch.object(web,'job',None):
    (Path(tmp)/'sample.json').write_text('[]')
    cfg=dict(mode='threads',size=100,v1=2,v2=2)
    with patch.object(web.subprocess,'Popen') as child:
        for action in ('compare','distributed'):
            child.return_value.poll.return_value=0
            web.command(dict(action=action,config=cfg),Path(tmp))
            assert child.call_args.args[0][-2]==action
        try:
            web.command(dict(action='distributed',config=dict(cfg,size=101)),Path(tmp))
        except ValueError:
            pass
        assert child.call_count==2
print('PASS coverage, rate, identity, size, command dispatch')
