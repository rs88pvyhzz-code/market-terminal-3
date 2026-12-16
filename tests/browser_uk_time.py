"""Every time on every tab is shown in UK time (GMT in winter, BST in summer); the word UTC does not appear.

Run with a synthetic demo built through build_site.py. The test only edits the disposable browser copy:
it rewrites the demo's timestamps to a summer date (and fakes the clock) to prove the +1 hour shift.
"""
import os
import re
import sys
from pathlib import Path
from playwright.sync_api import sync_playwright

SOURCE = Path(sys.argv[1]).read_text()
TABS = ['OVERVIEW', 'MY WATCHLIST', 'MARKETS', 'ANALYTICS', 'EQUITIES', 'COMPANY RESEARCH', 'ETF TRACKERS',
        'BONDS & RATES', 'ECONOMICS', 'DATA QUALITY']
SCAN = """() => {const out=[],t1132=[],t1232=[];const w=document.createTreeWalker(document.body,NodeFilter.SHOW_TEXT);let n;
  while(n=w.nextNode()){const t=n.nodeValue.trim();if(!t||/SCRIPT|STYLE/.test(n.parentElement?.tagName||''))continue;
    if(/\\bUTC\\b/.test(t))out.push(t.slice(0,120));if(/\\b11:32\\b/.test(t))t1132.push(t.slice(0,80));if(/\\b12:32\\b/.test(t))t1232.push(t.slice(0,80));}
  return {out,t1132,t1232,stamp:document.getElementById('stamp')?.textContent||'',note:document.getElementById('rd-utc-note')?.textContent||''}}"""


def run(playwright, summer):
    html = SOURCE
    if summer:
        # An explicit disposable probe works with both demo and dated production
        # snapshots; do not rely on one old demo quote still being present.
        html = html.replace('</body>', '<span id="summer-origin-fixture">2026-07-01 11:32 UTC</span></body>')
        html = re.sub(r'"generatedAt": ?"[^"]*"', '"generatedAt":"2026-07-01 11:40 UTC"', html)
    executable = os.environ.get('CHROMIUM_EXECUTABLE')
    browser = playwright.chromium.launch(**({'executable_path': executable} if executable else {}),
                                         headless=True, args=['--no-sandbox'])
    page = browser.new_page(viewport={'width': 1300, 'height': 1600})
    errors = []
    page.on('pageerror', lambda e: errors.append(str(e)))
    # Auxiliary JSON must not receive another copy of the full HTML snapshot.
    page.route('http://localhost:8765/**', lambda route: route.fulfill(body=html, content_type='text/html') if route.request.resource_type=='document' else route.abort())
    if summer:
        page.clock.install(time='2026-07-01T12:00:00Z')
    page.goto('http://localhost:8765/', wait_until='domcontentloaded', timeout=120000)
    (page.clock.run_for if summer else page.wait_for_timeout)(4000)
    leftovers, results = {}, []
    for tab in TABS:
        page.evaluate("nm => {const b=[...document.querySelectorAll('button')].find(x=>x.textContent.trim().toUpperCase()===nm);if(b)b.click()}", tab)
        (page.clock.run_for if summer else page.wait_for_timeout)(1200)
        r = page.evaluate(SCAN)
        results.append(r)
        if r['out']:
            leftovers[tab] = sorted(set(r['out']))[:4]
    browser.close()
    return leftovers, results, errors


with sync_playwright() as playwright:
    for summer in (False, True):
        label = 'summer' if summer else 'winter'
        leftovers, results, errors = run(playwright, summer)
        assert not errors, f'{label}: page errors {errors[:2]}'
        assert not leftovers, f'{label}: UTC still shown: {leftovers}'
        last = results[-1]
        zone = 'BST' if summer else 'GMT'
        assert zone in last['stamp'], f"{label}: header stamp should name {zone}: {last['stamp']!r}"
        assert 'UK time' in last['note'] or last['note'] == '', f"{label}: pulse note: {last['note']!r}"
        if summer:
            assert not any(r['t1132'] for r in results), f"summer: a UTC-origin 11:32 is still shown: {results[0]['t1132']}"
            assert any(r['t1232'] for r in results), 'summer: expected the converted 12:32 to appear'
        print(f'{label}: no UTC on {len(TABS)} tabs; stamp {last["stamp"]!r}')
print('UK time test passed')
