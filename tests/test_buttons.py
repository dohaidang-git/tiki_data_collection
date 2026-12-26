import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "dashboard"))
import threading
from tempfile import TemporaryDirectory
from unittest.mock import patch
from playwright.sync_api import sync_playwright
import server as s

def fake_control(action):
    flag = s.STATE / 'paused'
    if action == 'pause':
        flag.touch()
    else:
        flag.unlink()

def fake_job(v):
    active = s.revision() == 'running'
    return dict(v=v,active=active,state='Đang chạy' if active else 'Tạm dừng',
                ok=4,final=1,errors=1,types=[['HTTP 404',1]],pid='123',message='')

with TemporaryDirectory() as tmp, patch.object(s,'STATE',Path(tmp)), \
     patch.object(s,'control',side_effect=fake_control) as ctrl, \
     patch.object(s,'job',side_effect=fake_job), patch.object(s,'recent',return_value=[]), \
     patch.object(s,'command',return_value='active'):
    s.TOTAL=20
    http=s.ThreadingHTTPServer(('127.0.0.1',0),s.Handler)
    host='127.0.0.1:'+str(http.server_port)
    s.HOSTS={host}
    url='http://'+host
    threading.Thread(target=http.serve_forever,daemon=True).start()
    with sync_playwright() as pw:
        browser=pw.chromium.launch()
        page=browser.new_page(viewport={'width':375,'height':840})
        page.set_default_timeout(4000)
        page.goto(url)
        page.wait_for_selector('#pause:enabled')
        assert page.is_disabled('#resume')
        page.click('#configure')
        page.fill('#v1rate','0.5')
        page.fill('#v2workers','4')
        page.fill('#v2limit','3000')
        page.screenshot(path='/tmp/flags-mobile.png')
        page.click('#save')
        page.wait_for_selector('#config',state='hidden')
        page.reload()
        page.set_viewport_size({'width':1050,'height':800})
        page.click('#configure')
        assert page.input_value('#v1rate')=='0.5'
        assert page.input_value('#v2workers')=='4'
        assert page.input_value('#v2limit')=='3000'
        page.screenshot(path='/tmp/flags-wide.png')
        page.click('#defaults')
        assert page.input_value('#v2limit')==''
        page.click('#cancel')
        old=s.settings.load(s.STATE)
        headers={'Origin':url,'X-Tiki-Token':s.TOKEN}
        for value in [0,-1,True,1.1,'bad']:
            invalid=s.settings.defaults()
            invalid['v2']['workers']=value
            assert page.request.post(url+'/settings',headers=headers,data={'previous':old,'settings':invalid}).status==400
        assert page.request.post(url+'/settings',headers=headers,data={'previous':{},'settings':old}).status==409
        assert s.settings.load(s.STATE)==old and not ctrl.called
        assert page.request.post(url+'/pause').status==403
        page.click('#pause')
        page.wait_for_selector('#resume:enabled')
        assert page.is_disabled('#pause')
        page.screenshot(path='/tmp/tiki-buttons.png')
        (s.STATE/'paused').write_text('HTTP 403 V2')
        page.click('#resume')
        page.wait_for_selector('#banner:text("HTTP 403")')
        assert ctrl.call_count==1
        page.click('#resume')
        page.wait_for_selector('#pause:enabled')
        assert [c.args for c in ctrl.call_args_list]==[('pause',),('resume',)]
        browser.close()
    http.shutdown()
print('PASS')
