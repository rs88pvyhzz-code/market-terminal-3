"""Read-only browser regressions on the supplied demo or actual production payload."""
import json,os,re,sys
from pathlib import Path
from playwright.sync_api import sync_playwright
html=Path(sys.argv[1]).read_text();m=re.search(r'window\.MT_DATA\s*=\s*',html);data=json.JSONDecoder().raw_decode(html[m.end():])[0]
if data.get('demo'):
    # Labelled UI-only failure fixture; never written to a source cache or live data.
    data['warnings'].append('BLS calendar: synthetic unavailable-source UI fixture')
    _,end=json.JSONDecoder().raw_decode(html[m.end():])
    html=html[:m.end()]+json.dumps(data)+html[m.end()+end:]
html=html.replace('function giltYieldReviewReason(b){','window.__review={print:(e)=>r24LatestPrint(e),reason:(b)=>giltYieldReviewReason(b),eligible:(b)=>giltAutoEligible(b),mismatch:(b)=>giltAccrualMismatch(b)};\nfunction giltYieldReviewReason(b){')
with sync_playwright() as p:
    browser=p.chromium.launch(executable_path=os.environ.get('CHROMIUM_EXECUTABLE'),args=['--no-sandbox'])
    page=browser.new_page(viewport={'width':1024,'height':768});errors=[];page.on('pageerror',lambda e:errors.append(str(e)))
    page.route('http://localhost:8765/**',lambda r:r.fulfill(body=html,content_type='text/html'))
    page.goto('http://localhost:8765/',wait_until='domcontentloaded',timeout=120000)
    assert page.evaluate('__review.print({title:"GDP monthly estimate, UK",region:"UK"})') is None
    assert page.locator('#r24-developments .r24-content').inner_text().strip(), 'Briefing must show evidence or an honest coverage notice'
    assert page.locator('#r24-developments').get_by_text(re.compile('Promise Keepers',re.I)).count()==0
    assert page.locator('#freshness-strip').get_by_text(re.compile('US curve')).count()==1
    page.locator('#tab-economics').click();page.get_by_role('button',name='All verified releases').click()
    if any('monthly' in x.get('title','').lower() and 'gdp' in x.get('title','').lower() for x in data.get('calendar',[])):
        row=page.locator('#calendar-items tbody tr').filter(has_text=re.compile('GDP monthly',re.I)).first
        assert 'Unavailable' in row.inner_text() and 'Q2' not in row.inner_text()
    if any(str(w).startswith('BLS calendar:') for w in data.get('warnings',[])):
        assert page.locator('#calendar-items .calendar-coverage').is_visible()
    if not data.get('demo'):
        sources={x.get('source') for x in data.get('calendar',[]) if x.get('region')=='US'}
        assert sources&{'Federal Reserve official meeting calendar','BEA official release calendar'},sources
    page.locator('#tab-bonds').click()
    for isin in ['GB00BVP99566','GB00BWGDRG14']:
        bond=next((b for b in data.get('gilts',[]) if b['isin']==isin),None)
        if bond:
            assert page.evaluate('__review.reason',bond)
            assert not page.evaluate('__review.eligible',bond)
    for bond in data.get('gilts',[]):
        if page.evaluate('__review.mismatch',bond):assert not page.evaluate('__review.eligible',bond)
    page.locator('#tab-etfs').click()
    if not data.get('demo'):
        # Whichever catalogue fund currently has no provider quote (none is hard-coded: they come and go).
        missing=next((f['symbol'] for f in data['etfTracker']['funds'] if not (f.get('quote') or {}).get('price')),None)
        if missing:
            row=page.locator('#etf-rows [data-etf-symbol="'+missing+'"]')
            # Missing-provider funds remain searchable, but do not fill the principal shortlist.
            page.locator('#etf-search').fill(missing);assert row.count()==1
            row.click();assert page.locator('#etf-selected-coverage').is_visible()
            assert page.locator('#etf-selected-coverage').inner_text().strip()
            page.locator('#etf-search').fill('')
    for width,height in [(1440,1000),(1024,768),(390,844)]:
        page.set_viewport_size({'width':width,'height':height})
        for key in ['overview','economics','etfs','bonds','quality','companies','watchlist','analytics','equities','fx']:
            page.locator('#tab-'+key).click();page.wait_for_timeout(40)
            assert page.evaluate('document.body.scrollWidth<=innerWidth+1'),(width,key)
        if not data.get('demo') and width==1024:
            for key in ['overview','economics','bonds','etfs']:
                page.locator('#tab-'+key).click();page.screenshot(path=f'/tmp/compact-reliability-{key}-ipad.png')
    assert not errors,errors
    browser.close()
print('PASS review reliability: '+('SYNTHETIC' if data.get('demo') else 'ACTUAL COLLECTED')+'; relevance, official calendar coverage, exact series matching, separate curve dates, gilt restrictions, ETF missing data and ten tabs at desktop/iPad/mobile widths')
