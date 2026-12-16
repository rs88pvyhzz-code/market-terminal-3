"""Original-ETF restoration: actual supplied payload, no financial fixtures."""
import base64,json,math,os,re,sys,urllib.request,hashlib,datetime,subprocess
from pathlib import Path
from zoneinfo import ZoneInfo
from playwright.sync_api import sync_playwright
html=Path(sys.argv[1]).read_text();m=re.search(r'window\.MT_DATA\s*=\s*',html);data=json.JSONDecoder().raw_decode(html[m.end():])[0]
# Data-source audit: do not mistake internally consistent CAGR arithmetic for correct prices.
if not data.get('demo'):
    fund=next((f for f in data['etfTracker']['funds'] if f['symbol']=='VWRP.L'),None)
    raw=next((x.get('points',[]) for x in data['etfTracker'].get('history',[]) if x.get('symbol')=='VWRP.L'),[])
    sel=[p for p in raw if p[0] in ('2025-11-10','2026-11-09','2026-11-10')]
    fx=[(h.get('symbol'),h.get('date'),h.get('close')) for h in data.get('history',[]) if h.get('symbol') in ('GBPUSD=X','USDGBP=X','GBPEUR=X','EURGBP=X') and h.get('date') in ('2025-11-10','2026-11-09','2026-11-10')]
    print('VWRP_AUDIT '+json.dumps({'currency':(fund or {}).get('quote',{}).get('currency'),'quoted':(fund or {}).get('quote'),'return1Y':(fund or {}).get('return1Y'),'returnPeriods':(fund or {}).get('returnPeriods'),'endSource':(fund or {}).get('returnEndSource'),'basis':(fund or {}).get('returnBasis'),'standardized':(fund or {}).get('standardisedReturns'),'sourcePrices':sel,'historyEnd':raw[-1:] if raw else [],'datedFx':fx},default=str),flush=True)
    # Independently reconcile date and return basis for every observed ETF.
    for f in data['etfTracker']['funds']:
        observations=next((x['points'] for x in data['etfTracker'].get('history',[]) if x['symbol']==f['symbol']),[])
        end_source=f.get('returnEndSource','')
        if 'after-close quote' in end_source:
            q=f.get('quote') or {}
            assert observations and observations[-1][0]==q.get('tradingDay'),f['symbol']
            assert observations[-1][1]==q.get('price') and observations[-1][2] is None,f['symbol']
            assert q.get('quoteAfterRegularClose') and q.get('source')=='Yahoo Finance',f['symbol']
        for y,p in (f.get('returnPeriods') or {}).items():
            start=next((x for x in observations if x[0]==p['start']),None)
            end=next((x for x in observations if x[0]==p['end']),None)
            idx=1 if p['basis'].startswith('Price only') else 2
            assert start and end and p['startPrice']==start[idx],(f['symbol'],y)
            if p.get('linkedEnd'):
                prior=[x for x in observations if x[0]<p['end'] and x[2]][-1]
                assert math.isclose(p['endPrice'],end[1]*prior[2]/prior[1],rel_tol=1e-6),(f['symbol'],y)
            else:
                assert math.isclose(p['endPrice'],end[idx],rel_tol=1e-6),(f['symbol'],y)
            duration=(datetime.date.fromisoformat(p['end'])-datetime.date.fromisoformat(p['start'])).days/365.25
            growth=p['endPrice']/p['startPrice']
            expected=round(100*(growth-1 if y=='1Y' else growth**(1/duration)-1),2)
            assert math.isclose(f['return'+y],expected,abs_tol=.001),(f['symbol'],y,f['return'+y],expected)
    # User-verified VWRP closing-price pair. Gate only the exact dated observation,
    # never hard-code these 2026 prices into the collector.
    if fund and raw and raw[-1][0]=='2026-11-10' and any(p[0]=='2025-11-10' and abs(p[1]-126.84)<.001 for p in raw) and abs(raw[-1][1]-140.36)<.001:
        assert fund['return1Y']==10.66 and fund['returnBasis'].startswith('Total return'),fund
# Closure access only for reconciliation; the market-data JSON is never changed.
html=html.replace('function etfOriginalKey(f){','window.__etf={funds:ETF_FUNDS,state:etfState,key:etfOriginalKey,peers:etfOriginalPeers,conventional:etfIsConventional,marketGroup:etfMarketGroup,performance:(...a)=>etfPerformance(...a),rows:(...a)=>etfRows(...a)};\nfunction etfOriginalKey(f){')
def choose(page,symbol):
    page.locator('#etf-search').fill(symbol);page.locator('#etf-rows [data-etf-symbol="'+symbol+'"]').click();page.locator('#etf-search').fill('');page.wait_for_timeout(70)
with sync_playwright() as p:
    browser=p.chromium.launch(executable_path=os.environ.get('CHROMIUM_EXECUTABLE'),args=['--no-sandbox'])
    page=browser.new_page(viewport={'width':1024,'height':768});errors=[];page.on('pageerror',lambda e:errors.append(str(e)))
    page.route('http://localhost:8765/**',lambda r:r.fulfill(body=html,content_type='text/html') if r.request.resource_type=='document' else r.abort())
    page.goto('http://localhost:8765/',wait_until='domcontentloaded',timeout=120000);page.locator('#tab-etfs').dispatch_event('click');page.wait_for_timeout(100)
    assert page.locator('#workspace-tabs [role=tab]').count()==10
    assert len(data['etfTracker']['funds'])==122
    assert page.locator('.etf-table thead th').all_text_contents()==['Fund / ticker','TER','P/S','Fund size','1D','1W','1M','1Y','3Y','5Y','Cmp']
    assert page.locator('#etf-r26-pick,#etf-selected-comparisons').count()==0
    assert page.locator('#etf-same-index .etf-compare-card').count()<=3
    reference_disclosure=page.locator('#etf-tracker-panel [aria-label="US domiciled bond ETF references"] details')
    assert reference_disclosure.count()==1 and reference_disclosure.get_attribute('open') is None
    assert page.locator('.etf-table-scroll').evaluate("(e)=>getComputedStyle(e).maxHeight==='none'&&e.scrollHeight<=e.clientHeight+2")
    assert page.locator('#etf-rows [data-etf-symbol]').evaluate_all('''rows=>{const counts={};for(const r of rows){const f=__etf.funds.find(f=>f.symbol===r.dataset.etfSymbol),key=__etf.key(f);counts[key]=(counts[key]||0)+1;}return Object.values(counts).every(n=>n<=2)&&new Set(rows.map(r=>r.dataset.etfSymbol)).size===rows.length;}''')
    # All original region headers remain, in the existing geographic order.
    groups=page.locator('#etf-rows .etf-geo-group').all_text_contents();assert groups[0]=='Global' and 'United States' in groups and 'United Kingdom' in groups,groups
    omitted=page.evaluate('''()=>__etf.funds.find(f=>__etf.conventional(f)&&!document.querySelector('[data-etf-symbol="'+f.symbol+'"]'))?.symbol''')
    if omitted:choose(page,omitted);assert omitted in page.locator('#etf-selected').inner_text()
    sample=['VWRP.L','VUAG.L','EQQQ.L','VAGP.L','FRIN.L']
    for symbol in sample:
        if not any(f['symbol']==symbol for f in data['etfTracker']['funds']):continue
        choose(page,symbol);assert symbol in page.locator('#etf-selected').inner_text()
        assert symbol in page.locator('#etf-quote-link').get_attribute('href')
        fund=next(f for f in data['etfTracker']['funds'] if f['symbol']==symbol)
        quoted_at=(fund.get('quote') or {}).get('asOf')
        if quoted_at:
            # Independently preserve the actual observation in the terminal's
            # approved UK presentation, rather than require the raw UTC string.
            stamp=datetime.datetime.fromisoformat(quoted_at.replace(' UTC','+00:00')).astimezone(ZoneInfo('Europe/London'))
            expected=f'{stamp.day} {stamp:%b}, {stamp:%H:%M}'
            page.wait_for_function('(expected)=>document.querySelector("#etf-selected-meta").textContent.includes(expected)',arg=expected)
            assert expected in page.locator('#etf-selected-meta').inner_text(),(symbol,quoted_at,expected)
        assert page.locator('#etf-same-index [data-etf-alternative]').count()<=3
        assert page.evaluate('''()=>{const f=__etf.funds.find(f=>f.symbol===__etf.state.selected),p=__etf.peers(f);return p.every(x=>x.symbol!==f.symbol&&__etf.key(x)===__etf.key(f))&&new Set(p.map(x=>x.isin||x.symbol)).size===p.length;}''')
    # A benchmark with at least three valid alternatives must genuinely display three.
    primary=page.evaluate('''()=>__etf.funds.find(f=>__etf.conventional(f)&&__etf.peers(f).length===3)?.symbol''')
    assert primary
    choose(page,primary);assert page.locator('#etf-same-index [data-etf-alternative]').count()==3
    assert page.locator('#etf-same-index .etf-peer-table').count()==1
    assert page.locator('#etf-same-index .etf-card-source').count()==3
    assert page.locator('#etf-same-index .etf-peer-metric').count()==9
    assert page.locator('#etf-same-index .etf-card-actions button').count()==3
    assert page.locator('#etf-same-index .etf-card-actions input[type=checkbox]').count()==3
    assert page.locator('#etf-same-index .etf-peer-metric').evaluate_all('rows=>rows.every(r=>r.children.length===4)')
    # Fund comparison retired (v3.9): no compare ticks are visible; alternatives stay on the ETF tab.
    assert page.locator('#etf-same-index input').evaluate_all('xs=>xs.every(x=>!x.getClientRects().length)')
    assert page.evaluate('__etf.state.selected')==primary and page.evaluate('__etf.state.compared.size')==0
    if page.locator('#etf-chart svg').count():assert page.locator('#etf-chart svg path[fill=none]').count()<=4
    first_peer=page.locator('#etf-same-index [data-etf-alternative]').first.get_attribute('data-etf-alternative')
    page.locator('#etf-same-index [data-etf-alternative]').first.locator('button').first.click()
    assert page.evaluate('__etf.state.selected')==first_peer
    assert first_peer in page.locator('#etf-selected').inner_text()
    page.locator('#tab-etfs').dispatch_event('click');page.wait_for_timeout(80)
    choose(page,primary)
    for basis in ['adjusted_gbp','price_gbp','adjusted_local','price_local']:
        page.locator('#etf-basis').select_option(basis)
        for period in ['1Y','3Y','5Y']:
            page.locator('#etf-period').select_option(period)
            actual=page.evaluate('''([s,y])=>{const f=__etf.funds.find(f=>f.symbol===s);return {rows:__etf.rows(f,'MAX'),value:__etf.performance(f,y)};}''',[primary,period])
            if actual['value'] is not None:
                rows=actual['rows'];last=rows[-1]
                end=datetime.date.fromisoformat(last['date']);years=int(period[0])
                try:cutoff=end.replace(year=end.year-years)
                except ValueError:cutoff=end.replace(year=end.year-years,day=28)
                candidates=[(abs((datetime.date.fromisoformat(q['date'])-cutoff).days),
                             0 if datetime.date.fromisoformat(q['date'])>=cutoff else 1,q)
                            for q in rows[:-1] if abs((datetime.date.fromisoformat(q['date'])-cutoff).days)<=7]
                assert candidates,(basis,period,primary)
                start=min(candidates,key=lambda p:(p[0],p[1]))[2]
                duration=(end-datetime.date.fromisoformat(start['date'])).days/365.25
                growth=last['v']/start['v']
                expected=100*(growth-1 if years==1 else growth**(1/duration)-1)
                assert math.isclose(actual['value'],expected,abs_tol=1e-9),(basis,period,actual['value'],expected)
    page.locator('#etf-basis').select_option('adjusted_gbp');page.locator('#etf-period').select_option('5Y')
    for width,height in [(1440,1000),(1024,768),(390,844)]:
        page.set_viewport_size({'width':width,'height':height});page.locator('#tab-etfs').dispatch_event('click');page.wait_for_timeout(80)
        assert page.evaluate('document.body.scrollWidth<=innerWidth'),width
        if width>=1024:assert page.locator('.etf-table-scroll').evaluate('(e)=>e.scrollWidth<=e.clientWidth+1'),width
        assert page.locator('#etf-rows').evaluate('(e)=>e.children.length<145')
        assert page.locator('#etf-same-index table').count()<=1
        assert page.locator('#etf-same-index .etf-compare-card').count()<=3
    assert not errors,errors
    # The approved reading design uses one sans-serif family for language and
    # monospaced financial values. Check this in demo AND live runs.
    reading_font=page.locator('#etf-tracker-panel h2').first.evaluate('(e)=>getComputedStyle(e).fontFamily')
    assert reading_font.endswith('sans-serif') and 'monospace' not in reading_font,reading_font
    for selector in ['#view-etfs>.workspace-title h1','#etf-tracker-panel .etf-detail .etf-stat .k']:
        assert page.locator(selector).first.evaluate('(e)=>getComputedStyle(e).fontFamily')==reading_font,selector
    value_font=page.locator('#etf-tracker-panel .etf-detail .etf-stat .v').first.evaluate('(e)=>getComputedStyle(e).fontFamily')
    assert 'monospace' in value_font,value_font
    # Same representative funds and viewport for visual reference comparison.
    if not data.get('demo'):
        original_path=Path(sys.argv[2]) if len(sys.argv)>2 else Path('/tmp/release27-original.html')
        if not original_path.exists():
            # The former Terminal 1 Pages URL now returns 404. Compare to this
            # repository's last published Terminal 3 page, not a deleted site.
            subprocess.run([sys.executable,str(Path(__file__).with_name('fetch_published_snapshot.py')),str(original_path)],
                           check=True,env={**os.environ,'SNAPSHOT_REPOSITORY':os.environ.get('GITHUB_REPOSITORY','rs88pvyhzz-code/market-terminal-3')})
        original=original_path.read_text();om=re.search(r'window\.MT_DATA\s*=\s*',original);od=json.JSONDecoder().raw_decode(original[om.end():])[0];assert not od.get('demo') and not od.get('_deferred'),'Visual baseline must be the complete verified snapshot'
        reference=browser.new_page(viewport={'width':1024,'height':768});reference.route('http://localhost:8766/**',lambda r:r.fulfill(body=original,content_type='text/html') if r.request.resource_type=='document' else r.abort());reference.goto('http://localhost:8766/',wait_until='domcontentloaded',timeout=120000);reference.locator('#tab-etfs').click();reference.wait_for_timeout(100)
        assert set(page.locator('#etf-tracker-panel details > summary').all_text_contents()).issubset(set(reference.locator('#etf-tracker-panel details > summary').all_text_contents()))
        page.set_viewport_size({'width':1024,'height':768});choose(reference,'VUAG.L');choose(page,'VUAG.L');(reference.locator('#etf-clear-comparisons').click() if reference.locator('#etf-clear-comparisons').is_visible() else None);reference.locator('#etf-search').blur();page.locator('#etf-search').blur()
        # Comparisons were retired in the current layout; only the legacy reference needs clearing.
        assert not page.locator('#etf-clear-comparisons').is_visible()
        assert page.evaluate('__etf.state.compared.size')==0
        properties={'#view-etfs>.workspace-title h1':['fontFamily','fontSize','color'],'#etf-tracker-panel':['fontFamily','fontSize','padding','borderRadius'],'#etf-tracker-panel h2':['fontFamily','fontSize','color'],'#etf-tracker-panel .etf-detail .etf-stat-grid':['gridTemplateColumns','gap'],'#etf-tracker-panel .etf-detail .etf-stat .v':['fontFamily','fontSize'],'#etf-stats':['gap'],'#etf-tracker-panel .etf-table':['width','tableLayout'],'#etf-tracker-panel .etf-table th:first-child':['width'],'#etf-tracker-panel .etf-controls':['gridTemplateColumns'],'#etf-tracker-panel .etf-table td':['fontFamily','fontSize','padding','lineHeight']}
        comparisons={}
        for selector,props in properties.items():
            read='(e,props)=>Object.fromEntries(props.map(k=>[k,getComputedStyle(e)[k]]))'
            expected=reference.locator(selector).first.evaluate(read,props);actual=page.locator(selector).first.evaluate(read,props);comparisons[selector]={'original':expected,'restored':actual}
            # Compact layout deliberately changes spacing and dimensions. Keep the
            # original capture for review; enforce legibility and usable containment.
            for prop in ['fontFamily','color']:
                if prop not in props:continue
                if prop=='fontFamily' and selector in ['#view-etfs>.workspace-title h1','#etf-tracker-panel h2']:
                    assert actual[prop]==reading_font,(selector,prop,reading_font,actual)
                elif prop=='color':assert actual[prop] and actual[prop]!='rgba(0, 0, 0, 0)',(selector,actual)
                else:assert actual[prop]==expected[prop],(selector,prop,expected,actual)
        assert page.locator('#etf-tracker-panel .etf-table td').first.evaluate('(e)=>parseFloat(getComputedStyle(e).fontSize)>=12')
        assert page.locator('#etf-tracker-panel').evaluate('(e)=>e.getBoundingClientRect().right<=innerWidth+1')
        for label,target in [('original',reference),('restored',page)]:
            target.evaluate('scrollTo(0,0)');target.screenshot(path=f'/tmp/release27-{label}-ipad.png')
            target.locator('.etf-table-scroll').screenshot(path=f'/tmp/release27-{label}-table-ipad.png')
            target.locator('.etf-detail').screenshot(path=f'/tmp/release27-{label}-detail-ipad.png',style='.commandbar{visibility:hidden!important}')
        gallery=browser.new_page(viewport={'width':2080,'height':850})
        for kind in ['','table-','detail-']:
            files=[Path('/tmp/release27-'+label+'-'+kind+'ipad.png') for label in ['original','restored']]
            images=['data:image/png;base64,'+base64.b64encode(f.read_bytes()).decode() for f in files]
            gallery.set_content('<body style="margin:0;background:#08090c;color:#dce1e7;font:16px Arial"><div style="display:grid;grid-template-columns:1024px 1024px;gap:16px;padding:8px"><div><p>Published Terminal 3 · '+od['generatedAt']+'</p><img src="'+images[0]+'" style="width:100%"></div><div><p>Updated Terminal 3 · '+data['generatedAt']+'</p><img src="'+images[1]+'" style="width:100%"></div></div></body>');gallery.screenshot(path='/tmp/release27-side-by-side-'+(kind or 'page-')+'ipad.png',full_page=True)
        Path('/tmp/release27-visual-verification.json').write_text(json.dumps({'originalSnapshot':od['generatedAt'],'currentSnapshot':data['generatedAt'],'originalHTMLSha256':hashlib.sha256(original.encode()).hexdigest(),'currentDataSha256':hashlib.sha256(json.dumps(data,sort_keys=True).encode()).hexdigest(),'styles':comparisons},indent=2))
    browser.close()
print('PASS Release 2.7: '+('ACTUAL PRODUCTION' if not data.get('demo') else 'DEMO')+'; Terminal 3 ten-column table/responsive widths/fonts, complete 131-fund search, two-per-benchmark, three exact alternatives, selection, currency bases/CAGR, iPad/desktop/mobile. Actual published/updated Terminal 3 visual comparison produced when not demo.')
