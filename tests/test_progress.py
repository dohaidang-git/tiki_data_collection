import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "process"))
import tempfile,json,sqlite3
from types import SimpleNamespace
from unittest.mock import Mock
import extract_data_from_id as c
import tiki_live as live

with tempfile.TemporaryDirectory() as temp:
    live.RUNTIME=Path(temp)
    args=SimpleNamespace(output=Path(temp),storage=Path(temp),workers=3,notice=Mock(),rate=1)
    db=sqlite3.connect(':memory:')
    db.execute('create table result(id integer primary key,payload text,error text,seq integer,source text)')
    db.executemany("insert into result values(?, '{}',null,?,'v1')",[(i,i) for i in range(1,999)])
    lim=c.RateLimiter(1)
    lim.live=live.Live('v1')
    def check(done,n):
        assert json.loads(lim.live.path.read_text())['progress']==dict(completed=done,todo=4,products=n,size=1000)
    def consume(*_):
        check(0,998)
        yield 999,'{}',None,'v1'
        check(1,999)
        yield 1000,None,'HTTP 404','v1'
        check(2,999)
        yield 1001,'{}',None,'v1'
        check(3,1000)
        assert len(json.load(open(Path(temp)/'products/products-0001.json')))==1000
        yield 1002,'{}',None,'v1'
    assert c.collect(db,args,lim,4,['v1'],consume)==1
    check(4,1001)
    assert len(json.load(open(Path(temp)/'products/products-0002.json')))==1
    print('PASS')
