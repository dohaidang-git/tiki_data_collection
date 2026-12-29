from playwright.sync_api import sync_playwright
from pathlib import Path
p=Path(__file__).resolve().parent
with sync_playwright() as pw:
 b=pw.chromium.launch()
 a=b.new_page()
 a.on('pageerror',lambda e:print('ERROR',e))
 a.goto((p/'index.html').as_uri())
 for w in (390,768,1440,1920):
  a.set_viewport_size(dict(width=w,height=960))
  for lang in range(2):
   a.locator('nav button').first.click()
   for m,v in [('1','v1'),('2','v2'),('0','all')]:
    a.locator('#mode').select_option(m)
    a.locator('#scope').select_option(v)
    assert a.evaluate('document.documentElement.scrollWidth<=innerWidth'),w
    a.locator('#chart').hover()
    assert a.locator('#tip').is_visible()
 print(a.locator('.kpis').nth(1).inner_text())
 a.mouse.move(1,1)
 a.set_viewport_size(dict(width=1200,height=900))
 a.wait_for_timeout(200)
 a.pdf(path=str(p/'report.pdf'),print_background=True,prefer_css_page_size=True)
 b.close()
