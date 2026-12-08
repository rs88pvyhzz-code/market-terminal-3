"""Source review on supplied real data, with explicit synthetic fixture mode."""
import json,os,re,sys
from pathlib import Path
from playwright.sync_api import sync_playwright
s=Path(sys.argv[1]).read_text();m=re.search(r'window.MT_DATA\s*=\s*',s);d=json.JSONDecoder().raw_decode(s[m.end():])[0]
# Demo data deliberately contain no issuer downloads. Its guard is unit-tested.
actual=next((f for f in d['etfTracker']['funds'] if f['symbol']=='XMJP.L'),None)
s=s.replace('function sourceReviewOverlaps(', 'window.__sourceReview={technical:(...a)=>watchTechnical(...a),records:watchlistRecords};\nfunction sourceReviewOverlaps(')
with sync_playwright() as p:
 browser=p.chromium.launch(executable_path=os.environ.get('CHROMIUM_EXECUTABLE'),args=['--no-sandbox'])
 for width,height in [(1440,900),(1024,768),(390,844)]:
  page=browser.new_page(viewport={'width':width,'height':height});errors=[];page.on('pageerror',lambda e:errors.append(str(e)))
  page.route('http://localhost:8765/**',lambda r:r.fulfill(body=s,content_type='text/html'))
  page.goto('http://localhost:8765/',wait_until='domcontentloaded',timeout=120000)
  page.locator('#tab-etfs').dispatch_event('click');page.locator('#etf-search').fill('XMJP')
  target=page.locator('#etf-rows [data-etf-symbol="XMJP.L"]');assert target.count()==1;target.click()
  assert 'MSCI Japan' in page.locator('#etf-selected').inner_text()
  assert 'Nikkei 225' in page.locator('#etf-reference-identity').inner_text()
  assert page.locator('#etf-issuer-snapshot .etf-current-card').count()==0
  assert page.locator('#layout-etf-alternatives').count()==0
  if actual.get('officialNav'):
   assert page.locator('#etf-official-nav').count()==1
   assert page.locator('#etf-official-nav').is_visible()
   assert 'USD' in page.locator('#etf-official-nav').inner_text()
   assert actual['officialNav']['asOf'] in page.locator('#etf-official-nav').inner_text()
   if actual.get('sourceReconciliation'):
    assert 'requires review' in page.locator('#etf-selected-coverage').inner_text()
    event=actual['sourceReconciliation'][0]
    assert f"{event['priceChangePct']:.2f}%" in page.locator('#etf-official-nav').inner_text()
    assert f"{event['navChangePct']:.2f}%" in page.locator('#etf-official-nav').inner_text()
    checks=page.evaluate("""()=>{const w=__sourceReview.records.find(w=>w.symbol==='XMJP.L');return ['1Y','3Y','5Y'].map(p=>({period:p,...__sourceReview.technical(w,p)}));}""")
    for r in checks:
     overlaps=any(r['from'] and r['to'] and r['from']<=e['to'] and r['to']>=e['from'] for e in actual['sourceReconciliation'])
     if overlaps:
      assert r.get('sourceReview') and all(r[k] is None for k in ['volatility','beta','corr','drawdown','periodMove']),r
     else:assert not r.get('sourceReview'),r
  assert page.evaluate('document.documentElement.scrollWidth<=innerWidth+2'),width
  page.screenshot(path=f'/tmp/compact-source-review-{"actual" if actual.get("officialNav") else "demo"}-etf-{width}.png',full_page=True)
  # Main navigation remains unchanged; source badges persist on every view.
  assert page.locator('#workspace-tabs [role=tab]').count()==10
  assert page.locator('#freshness-strip').count()==1
  assert not errors,errors
  page.close()
 browser.close()
print('PASS source review:', 'ACTUAL dated issuer NAV and published prices' if actual.get('officialNav') else 'SYNTHETIC layout only; no live NAV claim', 'desktop/iPad/mobile')
