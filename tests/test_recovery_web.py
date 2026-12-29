"""Local-only browser check. Never start a real pilot."""
import sys
from pathlib import Path
import threading
from unittest.mock import patch
import tempfile
import json
import time
from playwright.sync_api import sync_playwright
root=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root))
from tiki_pipeline.adapters.inbound import dashboard as web, recovery_web as api

with tempfile.TemporaryDirectory() as tmp,patch.object(api,'BASE',Path(tmp)),patch.object(api,'job',None):
    (Path(tmp)/'sample.json').write_text('[]')
    http=web.ThreadingHTTPServer(('127.0.0.1',0),web.Handler)
    host='127.0.0.1:'+str(http.server_port)
    web.HOSTS={host}
    url='http://'+host
    threading.Thread(target=http.serve_forever,daemon=True).start()
    with sync_playwright() as pw:
        b=pw.chromium.launch()
        p=b.new_page()
        p.set_default_timeout(4500)
        errors=[]
        p.on('pageerror',lambda e:errors.append(str(e)))
        p.goto(url+'/recovery')
        p.wait_for_function('document.querySelector("#v1").value==="2"')
        for width in (375,768,1440):
            p.set_viewport_size(dict(width=width,height=860))
            assert p.evaluate('document.documentElement.scrollWidth<=innerWidth')
        p.select_option('#mode','processes')
        p.fill('#size','99')
        p.click('button[type=submit]')
        p.wait_for_selector('#feedback:text("Đã lưu")')
        assert api.status()['config']['size']==99
        assert p.request.post(url+'/recovery-action').status==403
        headers={'Origin':url,'X-Tiki-Token':web.TOKEN}
        for action,sz,code in [('pilot',100,409),('benchmark',101,400)]:
            body=dict(action=action,config=dict(mode='threads',size=sz,v1=2,v2=2))
            assert p.request.post(url+'/recovery-action',headers=headers,data=body).status==code
        assert not errors
        b.close()
    http.shutdown()
print('PASS web settings, CSRF, confirmation, responsive layouts, 100 cap')
