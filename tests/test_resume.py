"""Exercise the real partitioning and resume queries on disposable database copies."""
import sys
from pathlib import Path
import tempfile
import shutil
import sqlite3
from unittest.mock import patch
from contextlib import closing
root=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root/'process'))
import extract_data_from_id as core
import extract_split

def run(snapshot):
    with tempfile.TemporaryDirectory() as temp:
        dest=Path(temp)
        shutil.copytree(snapshot/'checkpoints',dest/'checkpoints')
        ids=set()
        pending=set()
        for version in ('v1','v2'):
            with closing(sqlite3.connect(dest/'checkpoints'/version/'checkpoint.sqlite3')) as db:
                saved={r[0] for r in db.execute("""select id from result where payload is not null or error in
                    ('HTTP 404','HTTP 500','curl: (22) The requested URL returned error: 404')""")}
                assert not ids.intersection(saved)
                ids.update(saved)
        def inspect(db,args,limiter,todo,endpoints,consumer):
            work={r[0] for r in db.execute('select id from work')}
            assert len(work)==todo and not work.intersection(ids|pending)
            pending.update(work)
            return 0
        for v in ('v1','v2'):
            argv=['test','--output',str(dest/'checkpoints'),'--rate','1']
            with patch.object(sys,'argv',argv), patch.object(core,'Discord'), patch.object(core,'collect',side_effect=inspect) as check:
                assert extract_split.run_split(v,'resume check')==0
                check.assert_called_once()
        source={i for i, in core.read_ids(sorted((root/'datasources').glob('products-*.csv')))}
        assert ids|pending==source
        print('PASS resume coverage',len(source),'terminal',len(ids),'pending',len(pending))

if __name__=='__main__':
    run(Path(sys.argv[1]))
