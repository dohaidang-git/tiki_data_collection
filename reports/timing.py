"""Merge overlapping systemd intervals and keep only fully observed runs."""
import subprocess, json, re
from pathlib import Path
from datetime import datetime
data = {}
for version in ('v1','v2'):
    lines = subprocess.check_output(['journalctl','--user','-o','short-iso','--no-pager','-u',f'tiki-extract@{version}.service'],text=True).splitlines()
    spans = []
    start = None
    missing = 0
    for line in lines:
        if 'systemd[' not in line:
            continue
        ts = int(datetime.fromisoformat(line.split()[0]).timestamp())
        if 'Started tiki-extract@' in line:
            missing += int(start is not None)
            start = ts
        elif start and ('Stopped tiki-extract@' in line or ': Consumed ' in line):
            spans.append([start, ts])
            start = None
    data[version] = spans
    print(version, len(spans),missing, start, spans[0],spans[-1])
Path(__file__).with_name('runs.json').write_text(json.dumps(data))
