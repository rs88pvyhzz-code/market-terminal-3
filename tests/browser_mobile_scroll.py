"""Actual touch scroll/navigation regression; WebKit optionally checks geometry.
Chromium uses calibrated native touch input. WebKit mobile automation does not
expose a swipe API, so its scroll/layout checks use explicit DOM scrolling.
"""
import json,os,re,sys
from pathlib import Path
from playwright.sync_api import sync_playwright
HTML=Path(sys.argv[1]).read_text();m=re.search(r'window.MT_DATA\s*=\s*',HTML);D=json.JSONDecoder().raw_decode(HTML[m.end():])[0]
engine=os.getenv('AUDIT_BROWSER_ENGINE','chromium')
TABS=['overview','fx','equities','companies','bonds','analytics','etfs','economics','watchlist','quality']
with sync_playwright() as p:
 options={'headless':True}
 if engine=='chromium':options.update(executable_path=os.getenv('CHROMIUM_EXECUTABLE','/usr/bin/chromium'),args=['--no-sandbox'])
 elif os.getenv('WEBKIT_AUDIT_EXECUTABLE'):options['executable_path']=os.environ['WEBKIT_AUDIT_EXECUTABLE']
 b=getattr(p,engine).launch(**options);page=b.new_page(viewport={'width':390,'height':844},is_mobile=True,has_touch=True,device_scale_factor=1)
 errors=[];page.on('pageerror',lambda e:errors.append(str(e)))
 page.route('https://scroll-audit.local/**',lambda r:r.fulfill(body=HTML,content_type='text/html') if r.request.resource_type=='document' else r.abort())
 page.goto('https://scroll-audit.local/',wait_until='domcontentloaded',timeout=120000)
 cdp=page.context.new_cdp_session(page) if engine=='chromium' else None
 def swipe(x,y,distance):
  if not cdp:page.evaluate('(dy)=>scrollBy({top:-dy,behavior:"instant"})',distance);return
  cdp.send('Input.dispatchTouchEvent',{'type':'touchStart','touchPoints':[{'x':x,'y':y,'id':0}]})
  for i in range(1,11):
   cdp.send('Input.dispatchTouchEvent',{'type':'touchMove','touchPoints':[{'x':x,'y':y+distance*i/10,'id':0}]});page.wait_for_timeout(20)
  page.wait_for_timeout(100) # end a controlled drag without an unrelated fling
  cdp.send('Input.dispatchTouchEvent',{'type':'touchEnd','touchPoints':[]});page.wait_for_timeout(250)
 def choose(tab):
  button=page.locator('#tab-'+tab)
  button.evaluate('(n)=>{const p=n.parentElement;p.scrollTo({left:n.offsetLeft-(p.clientWidth-n.clientWidth)/2,behavior:"instant"});}')
  button.tap() # a real tap cancels any prior scroll momentum, unlike dispatchEvent
 for width,height in [(390,844),(375,667),(667,375),(1024,768),(1440,900)]:
  page.set_viewport_size({'width':width,'height':height});page.wait_for_timeout(150)
  for tab in TABS:
   choose(tab);page.wait_for_timeout(150)
   assert page.evaluate('scrollY')<2,(engine,width,tab,'tab opened partway down')
   assert page.evaluate('document.documentElement.scrollWidth<=innerWidth+2'),(engine,width,tab,'horizontal overflow')
   # Do not count a non-scrollable short page as a failed gesture.
   capacity=page.evaluate('document.documentElement.scrollHeight-innerHeight')
   if capacity>100:
    y=height-40;distance=-min(220,height*.4)
    swipe(width*.5,y,distance);page.wait_for_timeout(150)
    moved=page.evaluate('scrollY');assert moved>20,(engine,width,tab,'swipe did not move page',page.evaluate('(p)=>{const n=document.elementFromPoint(...p);return [n?.tagName,n?.id,n?.getAttribute("class"),getComputedStyle(n).touchAction]}',[width*.5,y]))
    page.wait_for_timeout(200);assert page.evaluate('scrollY')>=moved-4,(engine,width,tab,'page snapped backwards')
  if width in [390,1024]:
   for tab in ['overview','companies','bonds','etfs','economics']:
    choose(tab);page.wait_for_timeout(80)
    page.screenshot(path=f'/tmp/compact-audit-{engine}-{width}-{tab}.png')
  print('PASS navigation and scroll',engine,width,flush=True)
 # Actual published financial histories must not produce a false zero coverage.
 choose('companies')
 for symbol in ['SHEL.L','MSFT','HSBA.L']:
  company=next((c for c in D.get('companies',[]) if c['symbol']==symbol),None)
  if not company:continue
  rows=(company.get('research') or {}).get('annual',company.get('annual',[]))
  expected=sum(all(isinstance(r.get(k),(int,float)) for k in ['revenue','netProfit','operatingCashFlow']) for r in rows)
  page.locator('#company-pick').select_option(symbol)
  if expected:assert f'{expected}/' in page.locator('#company-coverage-gaps').inner_text(),symbol
  for view in range(6):
   page.locator('#research-tab-'+str(view)).dispatch_event('click');page.wait_for_timeout(60)
   assert page.locator('#research-view-'+str(view)).is_visible(),(symbol,view)
   assert page.evaluate('document.documentElement.scrollWidth<=innerWidth+2'),(symbol,view,'research overflow')
 page.locator('#research-tab-0').dispatch_event('click')
 # Swiping across a chart must scroll; mouse hover and touch taps keep inspection.
 page.set_viewport_size({'width':390,'height':844});choose('fx')
 if page.locator('#main-chart svg rect').count():
  page.locator('#main-chart').scroll_into_view_if_needed();page.wait_for_timeout(400)
  rect=page.locator('#main-chart svg rect').last.bounding_box()
  if rect:
   x=rect['x']+rect['width']*.5
   low=max(rect['y'],page.locator('#commandbar').bounding_box()['height']+8);high=min(832,rect['y']+rect['height'])
   assert high>low,'chart plot is obscured by navigation'
   y=(low+high)/2
   if cdp:
    # A stationary tap shows the data; the following pan cancels inspection.
    page.touchscreen.tap(x,y);page.wait_for_timeout(60)
    assert page.locator('#main-chart .tip').is_visible(),'touch tap lost data inspection'
   # The plot can be the last item: test toward available page space.
   before=page.evaluate('scrollY');remaining=page.evaluate('document.documentElement.scrollHeight-innerHeight-scrollY')
   direction=-1 if remaining>100 else 1
   distance=direction*min(140,(y-110) if direction<0 else (834-y))
   assert abs(distance)>40,'no safe touch-drag space on the visible plot'
   swipe(x,y,distance);page.wait_for_timeout(150)
   assert abs(page.evaluate('scrollY')-before)>20,'chart trapped vertical scroll'
   if cdp:assert not page.locator('#main-chart .tip').is_visible(),'chart tooltip stayed active during pan'
 assert page.locator('#workspace-tabs [role=tab]').count()==10
 assert not errors,errors
 b.close()
print('PASS mobile audit',engine,'ACTUAL PUBLISHED DATA' if not D.get('demo') else 'SYNTHETIC fixtures',flush=True)
