"""No connections or calls to the production data service."""
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from unittest.mock import patch
from types import SimpleNamespace
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from deploy.recovery import node_benchmark as experiment
from tiki_pipeline.adapters.inbound import recovery_web as web


def check():
    # A 1.5% delta favors the smaller pool. A 25% delta does not.
    fake = [dict(workers=w,seconds=s) for w,s in enumerate([125,101.5,100],1)]
    result = SimpleNamespace(returncode=0,stdout='\n'.join(map(json.dumps,fake)))
    with patch.object(experiment.subprocess,'run',return_value=result) as process:
        summary=experiment.profile(150,[('v1',10)]*100)
        args=process.call_args.args[0]
        assert args[args.index('--network')+1]=='none'
        assert '--read-only' in args
        assert summary['choice']==2
    with TemporaryDirectory() as tmp,patch.object(web,'BASE',Path(tmp)):
        assert web.status()['node_benchmark'] is None
        snapshot=dict(at='2026-12-29T19:00:00+07:00',profiles=[summary])
        (Path(tmp)/'node-benchmark.json').write_text(json.dumps(snapshot))
        assert web.status()['node_benchmark']==snapshot
    print('PASS isolated network, worker choice, separate result storage')


if __name__=='__main__':
    check()
