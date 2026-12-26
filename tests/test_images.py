import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "process"))
from types import SimpleNamespace
from unittest.mock import Mock
import json
import extract_data_from_id as core

core.worker.client = Mock()
for images, expected in [(None, []), ([], []), ('missing', []),
                         ([None,{},'x',{'base_url':''},{'base_url':'A'},{'base_url':'A'},{'base_url':'B'}],['A','B'])]:
    data = dict(id=1,name='foo',price=10,url_key='foo',description='<b>OK</b>')
    if images != 'missing':
        data['images']=images
    core.worker.client.get.return_value=SimpleNamespace(status_code=200,headers={},content=json.dumps(data).encode())
    i,payload,err=core.fetch(1,core.RateLimiter(1))
    assert not err and json.loads(payload)['images']==expected
print('PASS 4 image cases')
