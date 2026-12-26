import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "process"))
import tempfile,time,json
from types import SimpleNamespace
from unittest.mock import Mock
import tiki_live as live
import extract_data_from_id as c
with tempfile.TemporaryDirectory() as tmp:
    live.RUNTIME=Path(tmp)
    def reply(*args,**kwargs):
        assert json.loads(l.live.path.read_text())['pending'][0]['id']==3
        return SimpleNamespace(status_code=status,content=body,headers={})
    c.worker.client=Mock()
    c.worker.client.get.side_effect=reply
    for status,body in [(200,b'{"id":3,"name":"a","url_key":"a","price":1,"description":"","images":null}'),(404,b''),(200,b'<html>'),(200,b'{}'),(429,b'')]:
        l=c.RateLimiter(1)
        l.live=live.Live('v1')
        try:c.fetch(3,l,single_attempt=True,retry_offset=2)
        except c.EndpointFailure:pass
        d=json.loads(l.live.path.read_text())
        row=d['finished'][0]
        assert not d['pending'] and row['attempt']==2 and row['status']==status
        assert bool(row['error'])== (b'price' not in body)
    for i in range(110):
        l.live.start(i,0)
        l.live.finish(i,time.monotonic(),200)
    assert len(l.live.finished)==100
    print('PASS')
