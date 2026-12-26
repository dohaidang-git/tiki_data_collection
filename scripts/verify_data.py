"""Read-only audit while paused. Compare every exported object and optionally a backup."""
import argparse
import csv
import hashlib
import json
import sqlite3
from pathlib import Path
from contextlib import closing

ROOT = Path(__file__).resolve().parents[1]
OUT = Path('/mnt/tiki/Project_2/output')


def check(test, message):
    if not test:
        raise RuntimeError(message)


def connect(file):
    return sqlite3.connect(file.resolve().as_uri()+'?mode=ro',uri=True)


def digest(db):
    h=hashlib.sha256()
    for row in db.execute("select id,payload,error,seq,source from result order by id"):
        h.update(repr(row).encode())
    return h.hexdigest()


def verify(root, backup):
    inputs=set()
    for f in sorted((root/'datasources').glob('products-*.csv')):
        with f.open() as stream:
            inputs.update(int(x['id']) for x in csv.DictReader(stream))
    seen=set()
    print('input',len(inputs),flush=True)
    for v in ('v1','v2'):
        rel=Path(v)/'checkpoint.sqlite3'
        with closing(connect(root/'output/checkpoints'/rel)) as db:
            db.execute("BEGIN")
            check(db.execute('pragma quick_check').fetchall()==[('ok',)],v+' quick_check')
            ids={x[0] for x in db.execute('select id from result')}
            check(ids<=inputs and not ids&seen,v+' duplicate or unknown ID')
            seen.update(ids)
            checksum=digest(db)
            if backup:
                with closing(connect(backup/'checkpoints'/rel)) as snap:
                    check(checksum==digest(snap),v+' backup differs')
            errors=dict(db.execute('select id,error from result where error is not null'))
            with (OUT/v/'errors.csv').open() as stream:
                check(errors=={int(x['id']):x['error'] for x in csv.DictReader(stream)},v+' error mismatch')
            rows=db.execute('select seq,id,payload from result where payload is not null order by seq')
            files=sorted((OUT/v/'products').glob('products-*.json'))
            n=0
            for i,path in enumerate(files,1):
                check(path.name==f'products-{i:04}.json',path)
                with path.open() as stream:
                    batch=json.load(stream)
                check(0<len(batch)<=1000 and (i==len(files) or len(batch)==1000),path)
                for product in batch:
                    n+=1
                    seq,pid,payload=next(rows)
                    check(seq==n and pid==product['id'] and json.loads(payload)==product,path)
            tail=0
            for seq,pid,payload in rows:
                tail+=1
                check(seq==n+tail and pid==json.loads(payload)['id'],pid)
            check(tail<1000 and n+tail+len(errors)==len(ids),v+' missing batch')
            print(v,'files',len(files),'exported',n,'pending export',tail,'errors',len(errors),'sha256',checksum,flush=True)
    print('unrecorded',len(inputs-seen))


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--root',type=Path,default=ROOT)
    parser.add_argument('--backup',type=Path)
    args=parser.parse_args()
    verify(args.root,args.backup)
