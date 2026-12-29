"""Generate the web snapshot and the self-contained offline dashboard."""
import json
from pathlib import Path

p = Path(__file__).resolve().parent
values = [json.dumps(json.loads((p / name).read_text())).replace('<', r'\u003c')
          for name in ('metrics.json', 'runs.json', 'recovery.json')]
snapshot = f'const data={values[0]}, runs={values[1]}, recovery={values[2]};\n'
(p / 'snapshot.js').write_text(snapshot)
page = (p / 'template.html').read_text()
page = page.replace('<link rel="stylesheet" href="/report.css">',
                    '<style>' + (p / 'report.css').read_text() + '</style>')
for filename in ('snapshot.js', 'report.js'):
    page = page.replace(f'<script src="/{filename}"></script>',
                        '<script>' + (p / filename).read_text() + '</script>')
(p / 'index.html').write_text(page)
