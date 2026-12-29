from pathlib import Path
import sys
import tempfile
import json
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from tiki_pipeline.application.recovery import run,validate,MODES
from tiki_pipeline.adapters.outbound import recovery_live as live
from tiki_pipeline.adapters.inbound import recovery_web as web


def response(task):
    return dict(status=404)


def forbidden(task):
    return dict(status=403)


def check():
    cfg=dict(mode='threads',size=4,v1=2,v2=2)
    tasks=[dict(id=i,api='v1' if i%2 else 'v2') for i in range(4)]
    for change in [dict(size=0),dict(size=101),dict(v1=True),dict(v2=5),dict(rate=2),dict(mode='bad')]:
        try:
            validate(dict(cfg,**change))
        except ValueError:
            continue
        raise AssertionError(change)
    for mode in MODES:
        rows=[]
        run(tasks,dict(cfg,mode=mode),response,rows.append,lambda:False)
        assert sorted(r['id'] for r in rows)==list(range(4))
        for api in ('v1','v2'):
            starts=sorted(r['start'] for r in rows if r['api']==api)
            assert starts[1]-starts[0]>=1
        rows=[]
        run(tasks,dict(cfg,mode=mode),forbidden,rows.append,lambda:False)
        assert 1<=len(rows)<=2
    with tempfile.TemporaryDirectory() as tmp:
        base=Path(tmp)
        cfg.update(mode='sequential')
        (base/'paused').touch()
        reports={}
        with patch.object(live,'STATE',base),patch.object(live,'request',side_effect=forbidden),patch.object(live,'Discord') as alert:
            live.pilot(base,cfg,tasks,reports.__setitem__)
            alert.return_value.send.assert_called_once()
            assert (base/'stop').exists() and reports['pilot.json']['done']==0
        (base/'stop').unlink()
        with patch.object(live,'STATE',base),patch.object(live,'request',side_effect=response) as mock:
            for _ in range(2):
                live.pilot(base,cfg,tasks,reports.__setitem__)
            assert mock.call_count==4 and reports['pilot.json']['missing']==4
        with patch.object(web,'BASE',base),patch.object(web.subprocess,'Popen') as popen:
            try:
                web.command(dict(action='pilot',config=cfg),base)
            except BlockingIOError:
                pass
            popen.assert_not_called()
    print('PASS 3 modes, rate, stop, 403 alert, resume and settings bounds')

if __name__=='__main__':
    check()
