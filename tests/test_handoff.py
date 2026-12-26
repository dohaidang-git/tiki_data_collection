"""Exercise handoff with old results, new results, resume and limits."""
import json
from pathlib import Path
import sqlite3
import sys
import tempfile
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"process"))
from extract_split import prepare_partition


with tempfile.TemporaryDirectory() as tmp:
    base=Path(tmp)
    (base/'handoff.json').write_text(json.dumps([4,8]))
    dbs={}
    for v in ('v1','v2'):
        (base/v).mkdir()
        db=dbs[v]=sqlite3.connect(base/v/'checkpoint.sqlite3',uri=True)
        db.execute("CREATE TABLE result(id INTEGER PRIMARY KEY,payload TEXT,error TEXT)")
    def add(v,i):
        with dbs[v] as db:
            db.execute("INSERT INTO result VALUES(?, '{}', NULL)",(i,))
    def work(v,n=10):
        db=dbs[v]
        db.execute("DROP TABLE IF EXISTS temp.input")
        db.execute("DROP TABLE IF EXISTS temp.handoff")
        db.execute("CREATE TEMP TABLE input(position INTEGER PRIMARY KEY,id INTEGER UNIQUE)")
        db.executemany("INSERT INTO input VALUES (?,?)",((i,i) for i in range(1,n+1)))
        prepare_partition(db,v,base/'checkpoint.sqlite3')
        return {x[0] for x in db.execute("SELECT id FROM input EXCEPT SELECT id FROM result")}
    for i in [1,3,5,7,9]:
        add('v1',i)
    add('v2',2)
    assert work('v1')=={4,8} and work('v2')=={6,10}
    assert work('v1',6)=={4} and work('v2',6)=={6}
    add('v1',4)
    add('v2',6)
    assert work('v2')=={10} and work('v1')=={8}
    print('PASS stable handoff and resume')
