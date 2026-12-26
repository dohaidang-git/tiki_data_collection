import os
from playwright.sync_api import sync_playwright
with sync_playwright() as p:
    b=p.chromium.launch()
    page=b.new_page(viewport={"width":1366,"height":960})
    errors=[]
    page.on("pageerror",lambda err:errors.append(str(err)))
    page.on("console",lambda m:errors.append(m.text) if m.type=="error" else None)
    page.goto("http://127.0.0.1:"+os.environ.get("TIKI_DASHBOARD_PORT","8765"))
    page.wait_for_selector('#dashboard',timeout=8000)
    for v in ("v1","v2"):
        assert page.locator('#log-'+v+' .entry').count()>0
        assert 'tiki-extract@'+('v2' if v=='v1' else 'v1') not in page.locator('#log-'+v).inner_text()
    for v in ('v1','v2'):
        page.wait_for_selector('#list-'+v+' tbody tr')
    for v in ('v1','v2'):
        panel=page.locator('#storage-'+v)
        panel.locator('.track').wait_for()
        print(panel.inner_text())
        assert 'products-' in panel.inner_text() and 'file đã ghi' in panel.inner_text()
    page.screenshot(path='/tmp/tiki-wide.png' ,full_page=True)
    page.select_option('#show-v1','ok')
    page.select_option('#show-v2','err')
    with page.expect_response('**/live',timeout=4000) as response:
        pass
    assert response.value.ok
    assert not page.locator('#list-v1 .liveerr,#list-v2 .liveok').count()
    print([(v,page.locator('#live-'+v).inner_text()) for v in ('v1','v2')])
    for width in (1366,768,390,320):
        page.set_viewport_size({'width':width,'height':850})
        assert page.evaluate('document.documentElement.scrollWidth<=innerWidth')
        if width==390: page.screenshot(path='/tmp/tiki-phone.png')
    page.select_option('#scope-v1','session')
    page.select_option('#scope-v2','warning')
    assert not page.locator('#log-v2 .entry:not(.retry):not(.error)').count()
    page.select_option('#filter','v2')
    assert set(page.locator('#logs td:nth-child(2)').all_text_contents())=={'V2'}
    with page.expect_response('**/api') as r:
        page.click('#refresh')
    assert r.value.ok
    page.select_option('#interval','10')
    with page.expect_response('**/api',timeout=14000) as r:
        pass
    assert r.value.ok
    assert page.input_value('#scope-v1')=='session' and page.input_value('#scope-v2')=='warning'
    print(page.locator('#stamp').inner_text(),errors)
    assert not errors
    b.close()
