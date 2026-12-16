"""Serve the actual split delivery (not a route returning HTML for every asset).
Usage: python tests/deferred_delivery_browser.py /path/to/full/terminal.html
"""
import difflib,functools,http.server,json,os,sys,threading,time
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from deferred_site import publish,extract
from playwright.sync_api import sync_playwright
audit_time=int(time.time()*1000)
def briefing_text(page):
 # Wait for scheduled layout/source-date painting, keeping every displayed fact
 # in the comparison. Fast CI can observe aria-selected before the next frame.
 deadline=time.monotonic()+15;previous=None;stable_since=time.monotonic()
 while time.monotonic()<deadline:
  current=page.locator('#view-overview').inner_text()
  if current!=previous:previous=current;stable_since=time.monotonic()
  elif time.monotonic()-stable_since>=.4:return current
  page.wait_for_timeout(50)
 raise AssertionError('Overview did not settle for comparison')

source=Path(sys.argv[1]);site=source.with_suffix('.site');report=publish(source,site);data=extract(source.read_text())[0]
# Validate every production asset against its original source group, including
# missing values, source dates, provenance, price bases and financial inputs.
boot=json.JSONDecoder().raw_decode((site/'index.html').read_text().split('window.MT_DATA = ',1)[1])[0];manifest=boot['_deferred']
for symbol,desc in manifest['companies'].items():
 record=json.loads((site/desc['url']).read_text())
 assert record['company']==next((c for c in data['companies'] if c['symbol']==symbol),None)
 assert record['profile']==next((c for c in data.get('companyProfiles',[]) if c['symbol']==symbol),None)
 assert record['history']==[r for r in data.get('company_history',[]) if r['symbol']==symbol]
for symbol,desc in manifest['history'].items():assert json.loads((site/desc['url']).read_text())['rows']==[r for r in data['history'] if r['symbol']==symbol]
assert json.loads((site/manifest['etfHistory']['url']).read_text())['rows']==data['etfTracker']['history']
class Handler(http.server.SimpleHTTPRequestHandler):
 def log_message(self,*args):pass
server=http.server.ThreadingHTTPServer(('127.0.0.1',0),functools.partial(Handler,directory=str(site)));threading.Thread(target=server.serve_forever,daemon=True).start();url=f'http://127.0.0.1:{server.server_port}/'
with sync_playwright() as p:
 engine=os.getenv('AUDIT_BROWSER_ENGINE','chromium');options={'headless':True}
 if engine=='chromium':options.update(executable_path=os.getenv('CHROMIUM_EXECUTABLE','/usr/bin/chromium'),args=['--no-sandbox'])
 elif os.getenv('WEBKIT_AUDIT_EXECUTABLE'):options['executable_path']=os.environ['WEBKIT_AUDIT_EXECUTABLE']
 browser=getattr(p,engine).launch(**options)
 sizes=[(390,844),(1024,768),(1440,900)]
 if os.getenv('DELIVERY_WIDTHS'):sizes=[s for s in sizes if str(s[0]) in os.environ['DELIVERY_WIDTHS'].split(',')]
 assert sizes,'No supported browser width selected'
 for width,height in sizes:
  page=browser.new_page(viewport={'width':width,'height':height},has_touch=width<1100,is_mobile=width<1100)
  # Fix wall-clock labels only; browser timers/animation frames still run.
  page.clock.set_fixed_time(audit_time)
  errors=[];page.on('pageerror',lambda e:errors.append(str(e)))
  # Existing external history/version refresh isn't part of immutable delivery.
  page.route('**/stock_history/**',lambda r:r.abort());page.route('**/version.json*',lambda r:r.fulfill(json={'generatedAt':data['generatedAt']}))
  page.goto(url,wait_until='domcontentloaded',timeout=120000)
  page.wait_for_function('window.MT_DEFERRED && document.querySelector("#tab-overview").getAttribute("aria-selected")==="true"',timeout=120000)
  assert not errors,errors
  assert page.evaluate('typeof window.MT_DEFERRED')!='undefined',page.evaluate('({title:document.title,data:typeof window.MT_DATA,manifest:!!window.MT_DATA?._deferred,body:document.body.innerText.slice(0,250),scripts:document.scripts.length})')
  assert page.evaluate('MT_DEFERRED.status().requests')==0,'Hidden panels fetched deferred data at startup'
  assert page.locator('#view-overview').is_visible()
  assert page.evaluate('document.documentElement.scrollWidth<=innerWidth+2')
  initial_overview=briefing_text(page)
  # First research use restores only the selected company, peers and required
  # FX/benchmark series; diagnostics below must still restore the full snapshot.
  page.evaluate("location.hash='peer-panel'")
  page.wait_for_function('document.querySelector("#tab-companies").getAttribute("aria-selected")==="true"',timeout=120000)
  scope=page.evaluate('MT_DEFERRED.status()')
  assert len(scope['companySymbols'])<=4,scope
  if len(manifest['companies'])>10:assert len(scope['companySymbols'])<len(manifest['companies'])
  assert len(scope['historySymbols'])<=10,scope
  page.locator('#tab-overview').dispatch_event('click')
  # A later navigation must win while downloads are pending.
  page.locator('#tab-fx').dispatch_event('click');page.locator('#tab-overview').dispatch_event('click')
  page.evaluate("MT_DEFERRED.ensure('fx')")
  assert page.locator('#view-overview').is_visible(),'Late download reopened an old destination'
  # The complete historical series must be restored, not a shorter surrogate.
  assert page.evaluate('(symbols)=>MT_DATA.history.filter(r=>symbols.includes(r.symbol)).length',list(manifest['history']))==len(data['history'])
  # A section hash must still reveal and scroll its destination after async load.
  page.evaluate("location.hash='peer-panel'")
  page.wait_for_function('document.querySelector("#tab-companies").getAttribute("aria-selected")==="true" && !document.querySelector("#research-view-3").hidden',timeout=120000)
  page.wait_for_function('(()=>{const r=document.querySelector("#peer-panel").getBoundingClientRect();return r.height>0 && r.top<innerHeight-30 && r.bottom>0})()',timeout=30000)
  for tab in ['fx','companies','etfs','analytics','equities','bonds','economics','watchlist','quality','overview']:
   page.locator('#tab-'+tab).dispatch_event('click');page.wait_for_function('(tab)=>document.querySelector("#tab-"+tab).getAttribute("aria-selected")==="true"',arg=tab,timeout=120000)
   page.wait_for_timeout(200)
   assert page.locator('#view-'+tab).is_visible(),tab
   assert page.evaluate('document.documentElement.scrollWidth<=innerWidth+2'),(width,tab,'overflow')
  for symbol in ['SHEL.L','MSFT','HSBA.L']:
   original=next((c for c in data['companies'] if c['symbol']==symbol),None)
   if not original:continue
   assert page.evaluate('(s)=>MT_DATA.companies.find(c=>c.symbol===s)',symbol)==original,symbol
  assert page.evaluate('MT_DATA.company_history.length')==len(data.get('company_history',[]))
  assert page.evaluate('MT_DATA.etfTracker.history.length')==len(data['etfTracker']['history'])
  # Exact same briefing remains available after the detailed data is restored.
  final_overview=briefing_text(page)
  assert final_overview==initial_overview,'\n'.join(difflib.unified_diff(initial_overview.splitlines(),final_overview.splitlines(),fromfile='initial',tofile='restored'))
  if width==1440:
   reference=browser.new_page(viewport={'width':width,'height':height})
   reference.clock.set_fixed_time(audit_time)
   reference.route('**/stock_history/**',lambda r:r.abort())
   reference.route('**/version.json*',lambda r:r.fulfill(json={'generatedAt':data['generatedAt']}))
   reference.goto(url+'terminal-full.html',wait_until='domcontentloaded',timeout=120000)
   reference.wait_for_function('document.querySelector("#view-overview") && !document.querySelector("#view-overview").hidden',timeout=120000)
   reference_overview=briefing_text(reference)
   assert reference_overview==initial_overview,'\n'.join(difflib.unified_diff(initial_overview.splitlines(),reference_overview.splitlines(),fromfile='bootstrap',tofile='complete snapshot'))
   reference.close()
  # Repeated visits reuse data; no second full download or duplicate rows.
  requests=page.evaluate('MT_DEFERRED.status().requests');page.evaluate("MT_DEFERRED.ensure('quality')");assert page.evaluate('MT_DEFERRED.status().requests')==requests
  page.locator('#tab-companies').dispatch_event('click')
  for symbol in ['SHEL.L','MSFT','HSBA.L']:
   if not any(c['symbol']==symbol for c in data['companies']):continue
   page.locator('#company-pick').select_option(symbol)
   for view in range(6):
    page.locator('#research-tab-'+str(view)).dispatch_event('click')
    assert page.locator('#research-view-'+str(view)).is_visible(),(symbol,view)
   page.locator('#research-tab-0').dispatch_event('click')
  assert page.locator('#workspace-tabs [role=tab]').count()==10
  assert not errors,errors
  print('PASS split delivery',engine,width,'ACTUAL PRODUCTION' if not data.get('demo') else 'SYNTHETIC',flush=True);page.close()
 # Network failure stays visible/retryable; checksums are enforced.
 page=browser.new_page();page.route('**/data/*.json',lambda r:r.fulfill(status=503,body='Temporarily unavailable'))
 page.goto(url,wait_until='domcontentloaded',timeout=120000);page.locator('#tab-fx').dispatch_event('click')
 page.wait_for_function('document.querySelector("#mt-data-loading").textContent.includes("HTTP 503")',timeout=30000)
 assert page.locator('#view-overview').is_visible();assert page.locator('#mt-data-loading button').inner_text()=='Retry'
 page.unroute('**/data/*.json')
 sizes={desc['url'].split('/')[-1]:desc['bytes'] for desc in manifest['history'].values()}
 page.route('**/data/*.json',lambda r:r.fulfill(status=200,body=' '*sizes[r.request.url.split('/')[-1]],content_type='application/json'))
 page.locator('#mt-data-loading button').click()
 page.wait_for_function('document.querySelector("#mt-data-loading").textContent.includes("Snapshot checksum mismatch")',timeout=30000)
 assert page.locator('#view-overview').is_visible()
 page.unroute('**/data/*.json');page.locator('#mt-data-loading button').click();page.wait_for_function('document.querySelector("#tab-fx").getAttribute("aria-selected")==="true"',timeout=120000)
 assert page.locator('#mt-data-loading').is_hidden();browser.close()
server.shutdown()
print('PASS integrity failure/retry; exact original data; delivery bytes:',json.dumps(report),flush=True)
