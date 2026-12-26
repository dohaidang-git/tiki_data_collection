"""Report service and dashboard state without changing it."""
import json
from pathlib import Path
import subprocess
from urllib.request import urlopen

root=Path(__file__).resolve().parents[1]
for unit in ('tiki-watch.timer','tiki-dashboard.service','tiki-extract@v1.service','tiki-extract@v2.service'):
    state=subprocess.check_output(['systemctl','--user','show',unit,'-p','ActiveState','--value'],text=True)
    print(unit,state.strip())
with urlopen('http://127.0.0.1:8765/api',timeout=15) as response:
    data=json.load(response)
print('IDs',data['total'],'paused',bool(data['paused']))
for j in data['jobs']:
    print(j['v'],j['state'],'saved',j['ok'],'errors',j['errors'])
    if not (root/'output/checkpoints'/j['v']/'checkpoint.sqlite3').is_file():
        raise SystemExit('Missing checkpoint')
if not Path('/mnt/tiki').is_mount() or data['missing']:
    raise SystemExit('Check output drive and logs')
if data['paused'] and any(j['active'] for j in data['jobs']):
    raise SystemExit('Check worker shutdown')
