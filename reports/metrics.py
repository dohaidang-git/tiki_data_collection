"""Read only. Use live SQLite (including WAL) and compare each exported record."""
from pathlib import Path
from datetime import datetime, timezone, timedelta
from collections import Counter
import csv, json, os, sqlite3, subprocess, re

here = Path(__file__).resolve().parent
root = Path(os.getenv('PROJECT_ROOT', here.parent))
dbs = root/'output/checkpoints'
out = Path(os.getenv('EXPORT_ROOT', '/mnt/tiki/Project_2/output'))
tz = timezone(timedelta(hours=7))
source = set()
rows = 0
for f in sorted((root/'datasources').glob('products-*.csv')):
    with f.open(encoding='utf-8-sig') as stream:
        for r in csv.DictReader(stream):
            rows += 1
            source.add(int(r['id']))
seen = set()
stats = {}
for v in ('v1','v2'):
    db = sqlite3.connect((dbs/v/'checkpoint.sqlite3').as_uri()+'?mode=ro', uri=True)
    db.execute('pragma query_only=on')
    counts, quality, events, days = Counter(), Counter(), Counter(), Counter()
    ok = set()
    for i, error, valid in db.execute('select id,error,payload is not null from result'):
        if i in seen or i not in source:
            raise ValueError('Overlapping or unknown ID')
        seen.add(i)
        counts['saved' if valid else error] += 1
        if valid:
            ok.add(i)
    products = iter(db.execute('select id,payload from result where seq is not null order by seq'))
    files = sorted((out/v/'products').glob('products-*.json'))
    stamps = []
    size = 0
    for path in files:
        data = json.loads(path.read_bytes())
        size += path.stat().st_size
        stamps.append([int(path.stat().st_mtime),len(data)])
        for item in data:
            i, raw = next(products)
            if item != json.loads(raw) or item['id'] != i:
                raise ValueError(f'Export mismatch in {path}')
            ok.remove(i)
            for key in ('id','name','price','url_key','description','images'):
                quality[key] += int(bool(item.get(key)) if key!='price' else (item.get(key) or 0)>0)
    if ok or next(products,None):
        raise ValueError('Missing export')
    log = out/v/'http-errors.jsonl'
    recovered = set()
    valid_ids = {i for i, in db.execute('select id from result where payload is not null')}
    with log.open() as stream:
        for line in stream:
            e = json.loads(line)
            events[str(e.get('http_status') or 'network')] += 1
            days[e['timestamp'][:10]] += 1
            if e['product_id'] in valid_ids:
                recovered.add(e['product_id'])
    db.close()
    points = []
    journal = subprocess.check_output(['journalctl','--user','-u',f'tiki-extract@{v}.service','--no-pager','-o','short-iso'],text=True)
    for line in journal.splitlines():
        m = re.search(r'(\d+)/(\d+) processed, (\d+) products saved',line)
        if m or ' unique IDs, ' in line or ' products in /' in line:
            t = int(datetime.fromisoformat(line.split()[0]).timestamp())
            if ' unique IDs, ' in line:
                start = t
                todo = int(line.split(' unique IDs, ')[1].split()[0])
                points = [[0,0]]
            elif m and points:
                points.append([t-start,int(m[1])])
            elif points and ' requests' in line:
                points.append([t-start,todo])
    if not points or points[-1][1]!=todo:
        raise ValueError('Incomplete final session journal')
    stats[v] = dict(counts=counts,quality=quality,events=events,days=days,stamps=stamps,size=size,
                    log=log.stat().st_size,recovered=len(recovered),points=points,start=start,
                    checkpoint=sum(f.stat().st_size for f in (dbs/v).glob('checkpoint.sqlite3*')))
    print(v,counts,quality,events,len(recovered),start,points[-1],len(points),size,flush=True)
if source!=seen:
    raise ValueError('Incomplete input coverage')
stats.update(rows=rows,unique=len(source),handoff=len(json.loads((dbs/'handoff.json').read_text())))
(here/'metrics.json').write_text(json.dumps(stats,separators=(',',':')))
