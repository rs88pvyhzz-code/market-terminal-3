"""Regression for phone ETF readability, honest refresh alerts and selective research.
Serves unchanged full/split real or synthetic snapshots over HTTP.
"""
import functools,http.server,json,os,re,sys,threading,time
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from deferred_site import publish,extract
from playwright.sync_api import sync_playwright
source=Path(sys.argv[1]);site=source.with_suffix('.site');publish(source,site)
data=extract(source.read_text())[0]
boot=json.JSONDecoder().raw_decode((site/'index.html').read_text().split('window.MT_DATA = ',1)[1])[0];manifest=boot['_deferred']
class Handler(http.server.SimpleHTTPRequestHandler):
 def log_message(self,*args):pass
server=http.server.ThreadingHTTPServer(('127.0.0.1',0),functools.partial(Handler,directory=str(site)))
threading.Thread(target=server.serve_forever,daemon=True).start();url=f'http://127.0.0.1:{server.server_port}/'
with sync_playwright() as p:
 engine=os.getenv('AUDIT_BROWSER_ENGINE','chromium');options={'headless':True}
 if engine=='chromium':options.update(executable_path=os.getenv('CHROMIUM_EXECUTABLE','/usr/bin/chromium'),args=['--no-sandbox'])
 elif os.getenv('WEBKIT_AUDIT_EXECUTABLE'):options['executable_path']=os.environ['WEBKIT_AUDIT_EXECUTABLE']
 browser=getattr(p,engine).launch(**options)
 errors=[];version={'generatedAt':data['generatedAt'],'generation':manifest['generation']};now=int(time.time())
 def prepare(page):
  page.clock.set_fixed_time(now);page.on('pageerror',lambda e:errors.append(str(e)))
  page.route('**/version.json*',lambda r:r.fulfill(json=version))
  # Stored optional archives use exactly the same published input observations.
  def archive(route):
   from urllib.parse import unquote,urlparse
   symbol=unquote(Path(urlparse(route.request.url).path).stem)
   points=[[r['date'],r['close']] for r in data.get('company_history',[]) if r['symbol']==symbol]
   if len(points)>1:route.fulfill(json={'symbol':symbol,'points':points})
   else:route.fulfill(status=404,body='Archive not present in this snapshot')
  page.route('**/stock_history/**',archive)
 page=browser.new_page(viewport={'width':390,'height':844},has_touch=True,is_mobile=True);prepare(page)
 page.goto(url,wait_until='domcontentloaded',timeout=120000);page.wait_for_timeout(600)
 assert page.evaluate('MT_DEFERRED.status().requests')==0
 assert page.locator('#update-banner').count()==0,'Same snapshot announced as newer'
 def tab(key):
  page.locator('#tab-'+key).dispatch_event('click')
  page.wait_for_function('(k)=>document.querySelector("#tab-"+k).getAttribute("aria-selected")==="true"',arg=key,timeout=120000)
  page.wait_for_timeout(250)
 tab('companies');initial=page.evaluate('MT_DEFERRED.status()')
 assert len(initial['companySymbols'])<=4 and len(initial['historySymbols'])<=10,initial
 print('PASS selected research files',json.dumps(initial),flush=True)
 tab('watchlist');before=page.evaluate('MT_DEFERRED.status()')
 choice=next((w['symbol'] for w in data.get('personalWatchlist',[]) if w['symbol'] in manifest['companies'] and w['symbol'] not in before['companySymbols']),None)
 if choice:
  page.locator('#watchlist-rows tr').filter(has_text=choice).first.click()
  page.wait_for_function('(s)=>MT_DEFERRED.status().companySymbols.includes(s) && document.querySelector("#watchlist-selected-name").textContent.includes(s)',arg=choice,timeout=120000)
  assert page.evaluate('MT_DEFERRED.status().requests')<=before['requests']+1
 # Financial/model outputs must match the exact complete snapshot, even though
 # most other companies are still deferred. Includes a profile outside the core.
 reference=browser.new_page(viewport={'width':390,'height':844},has_touch=True,is_mobile=True);prepare(reference)
 reference.goto(url+'terminal-full.html',wait_until='domcontentloaded',timeout=120000)
 reference.locator('#tab-companies').dispatch_event('click');tab('companies')
 symbols=[s for s in ['SHEL.L','MSFT','HSBA.L'] if any(c['symbol']==s for c in data['companies'])]
 extra=next((c['symbol'] for c in data.get('companyProfiles',[]) if c.get('annual') and not any(x['symbol']==c['symbol'] for x in data['companies'])),None)
 if extra:symbols.append(extra)
 for symbol in symbols:
  print("Checking company",symbol,flush=True)
  for target in [page,reference]:
   target.locator('#company-pick').select_option(symbol)
   target.wait_for_function('(s)=>document.querySelector("#company-symbol").textContent===s',arg=symbol,timeout=120000)
   target.wait_for_timeout(400)
  if any(c['symbol']==symbol for c in data['companies']):
   assert page.evaluate('(s)=>MT_DATA.companies.find(c=>c.symbol===s)',symbol)==next(c for c in data['companies'] if c['symbol']==symbol)
  for view in [0,1,2,3,4,5]:
   print("Checking view",symbol,view,flush=True)
   for target in [page,reference]:target.locator('#research-tab-'+str(view)).dispatch_event('click')
   page.wait_for_timeout(200)
   for selector in {0:['#company-risk-kpis'],1:['#research-statements'],2:['#research-valuation'],3:['#peer-table']}.get(view,[]):
    def text(target):
     # Include hidden supporting evidence; normalize equivalent display units.
     value=target.evaluate("(s)=>{const root=document.querySelector(s),nodes=[...root.querySelectorAll('table,.metric-value,.kpi-value')];return window.MT_FRESH.ukSweepText((nodes.length?nodes.map(e=>e.textContent).join(' '):root.textContent)+' '+[...root.querySelectorAll('input,select')].map(e=>e.id+':'+e.value).join(' '))}",selector)
     value=re.sub(r'(\d{4})-(\d{2})-(\d{2})',lambda m:f'{m[3]}/{m[2]}/{m[1][2:]}',value)
     return ''.join(value.replace('$','USD').replace('£','GBP').replace('€','EUR').replace('−','-').split())
    actual,expected=text(page),text(reference)
    if actual!=expected:
     a,b=actual,expected;index=next((i for i,(x,y) in enumerate(zip(a,b)) if x!=y),min(len(a),len(b)))
     raise AssertionError((symbol,view,selector,index,a[max(0,index-8):index+22],b[max(0,index-8):index+22]))
 print('PASS complete financial/model parity',symbols,flush=True)
 # Benchmark analytics must see newly restored full series, not the 400-day boot.
 tab('analytics');reference.locator('#tab-analytics').dispatch_event('click')
 for years in ['1Y','3Y','5Y']:
  for basis in ['local','gbp']:
   for target in [page,reference]:
    target.locator('#mt-risk-period').select_option(years);target.locator('#mt-risk-currency').select_option(basis)
   actual=page.locator('#mt-risk-rows').text_content();expected=reference.locator('#mt-risk-rows').text_content()
   assert actual==expected,(years,basis,actual,expected)
 reference.close()
 # Slow company A must not replace a subsequent choice B; failures keep B's model.
 tab('companies');loaded=page.evaluate('MT_DEFERRED.status().companySymbols')
 candidates=[c['symbol'] for c in data.get('companyProfiles',[]) if c['symbol'] not in loaded]
 if len(candidates)>=2 and symbols:
  a,c=candidates[:2];desc=manifest['companies'][a];held=[]
  page.route('**/'+desc['url'],lambda route:held.append(route))
  page.locator('#company-pick').select_option(a)
  deadline=time.monotonic()+15
  while not held and time.monotonic()<deadline:page.wait_for_timeout(50)
  assert held,'Expected the selected-company request'
  b=symbols[0];page.locator('#company-pick').select_option(b)
  page.wait_for_function('(s)=>document.querySelector("#company-symbol").textContent===s',arg=b)
  held[0].fulfill(path=str(site/desc['url']),content_type='application/json')
  page.wait_for_function('(s)=>MT_DEFERRED.status().companySymbols.includes(s)',arg=a)
  assert page.locator('#company-symbol').inner_text()==b
  page.unroute('**/'+desc['url'])
  failed=manifest['companies'][c]['url'];page.route('**/'+failed,lambda r:r.fulfill(status=503,body='Unavailable'))
  page.locator('#company-pick').select_option(c)
  page.wait_for_function('document.querySelector("#mt-data-loading").textContent.includes("HTTP 503")')
  assert page.locator('#company-symbol').inner_text()==b
  page.unroute('**/'+failed);page.locator('#mt-data-loading button').click()
  page.wait_for_function('(s)=>document.querySelector("#company-symbol").textContent===s',arg=c,timeout=120000)
 print('PASS selected-company race/failure/retry',flush=True)
 tab('etfs')
 for width in [320,375,390,414,768,1024,1440]:
  page.set_viewport_size({'width':width,'height':844});page.wait_for_timeout(500)
  assert page.evaluate('document.documentElement.scrollWidth<=innerWidth+2'),width
  table=page.locator('#etf-tracker-panel .etf-table')
  page.wait_for_function("(()=>{const t=document.querySelector('#etf-tracker-panel .etf-table'),count=[...t.tHead.rows[0].cells].filter(c=>getComputedStyle(c).display!=='none').length;return [...t.querySelectorAll('.etf-geo-group th')].every(c=>c.colSpan===count)})()")
  assert table.evaluate('t=>t.parentElement.scrollWidth<=t.parentElement.clientWidth+1'),width
  result=table.evaluate('''t=>{const head=[...t.tHead.rows[0].cells].filter(c=>getComputedStyle(c).display!=='none');
   const row=[...t.tBodies[0].rows].find(r=>r.dataset.etfSymbol&&r.getClientRects().length);
   const cells=[...row.cells].filter(c=>getComputedStyle(c).display!=='none');
   return {columns:head.length,spans:[...t.querySelectorAll('.etf-geo-group th')].every(c=>c.colSpan===head.length),
    aligned:head.every((h,i)=>Math.abs(h.getBoundingClientRect().x-cells[i].getBoundingClientRect().x)<1.5),
    numbers:cells.slice(1).map(c=>({text:c.textContent.trim(),wrap:getComputedStyle(c).whiteSpace,fits:c.scrollWidth<=c.clientWidth+1}))};}''')
  assert result['spans'] and result['aligned'],(width,result)
  assert all(n['wrap']=='nowrap' and n['fits'] for n in result['numbers']),(width,result)
  if width<=414:
   assert table.evaluate('''t=>{const c=[...t.tBodies[0].querySelector('tr[data-etf-symbol]').cells].find(c=>getComputedStyle(c).display!=='none'&&c.cellIndex===5);if(!c)return true;const old=c.textContent;c.textContent='-12.34%';const fits=c.scrollWidth<=c.clientWidth+1;c.textContent=old;return fits;}'''),width
  if width in [390,1024]:
   table.scroll_into_view_if_needed();page.screenshot(path=f'/tmp/compact-three-fixes-{width}.png')
 print('PASS numeric readability and header alignment, 320–1440px',flush=True)
 # Real updates remain visible in page flow, clear of the main controls.
 version['generation']='0'*64 if manifest['generation']!='0'*64 else '1'*64
 page.clock.set_fixed_time(now+61);page.evaluate('document.dispatchEvent(new Event("visibilitychange"))')
 page.locator('#update-banner').wait_for(state='visible',timeout=15000)
 page.evaluate('scrollTo({top:0,behavior:"instant"})');page.wait_for_timeout(100)
 assert page.locator('#update-banner').evaluate('(e)=>getComputedStyle(e).position')=='static'
 assert page.evaluate('document.querySelector("#update-banner").getBoundingClientRect().bottom<=document.querySelector("#commandbar").getBoundingClientRect().top+1')
 version['generation']=manifest['generation'];page.clock.set_fixed_time(now+122);page.evaluate('document.dispatchEvent(new Event("visibilitychange"))')
 page.locator('#update-banner').wait_for(state='detached',timeout=15000)
 assert not errors,errors
 print('PASS honest same/new snapshot alerts and unobstructed controls',flush=True)
 browser.close()
server.shutdown()
print('PASS three fixes',engine,'SYNTHETIC' if data.get('demo') else 'ACTUAL published data',flush=True)
