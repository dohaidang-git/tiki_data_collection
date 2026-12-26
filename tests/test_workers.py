"""Run both managed workers to completion and repeat with HTTP and Discord mocked."""
import sys, tempfile, json
from pathlib import Path
from unittest.mock import patch
from types import SimpleNamespace
root=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root/'process'))
import extract_data_from_id as core
import extract_split as split
import tiki_control as ctl
import tiki_live
def init():
    def get(url, **kwargs):
        i=int(url.split('/')[-1])
        return SimpleNamespace(status_code=200,headers={},content=json.dumps(dict(id=i,name='test',price=1,url_key='test',description='',images=None)).encode())
    core.worker.client=SimpleNamespace(get=get)
with tempfile.TemporaryDirectory() as temp:
    base=Path(temp)
    source=base/'sample.csv'
    source.write_text('id\n1\n2\n3\n4\n')
    with patch.object(ctl,'STATE',base),patch.object(tiki_live,'RUNTIME',base/'runtime'),patch.object(core,'Discord'),patch.object(split,'init_worker',init),patch.object(ctl,'ctl') as control:
        for v,expected in [('v1',{1,3}),('v2',{2,4})]:
            for run in range(2):
                argv=['test','--input',str(source),'--output',str(base/'out'),'--rate','1']
                with patch.object(sys,'argv',argv),patch.dict('os.environ',{'TIKI_MANAGED':'1'}):
                    assert split.run_split(v,'smoke')==0
                progress=json.loads((base/'runtime'/(v+'.json')).read_text())['progress']
                assert progress['todo']==progress['completed']==(2 if run==0 else 0)
                assert {x['id'] for x in json.loads((base/'out'/v/'products/products-0001.json').read_text())}==expected
        control.assert_not_called()
print('PASS split workers and resume')
