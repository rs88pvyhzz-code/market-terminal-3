"""Issuer NAV evidence, kept separate from exchange prices and return calculations."""
import datetime as dt
import json
import math
import pathlib

# Exact share-class mapping; other funds need independently verified issuer URLs.
PRODUCTS = {'XMJP.L': ('LU0274209740', 'msci-japan-ucits-etf-1c')}
BASE = 'https://etf.deutsche-am.com/api/pdp/en-gb/etf/'


def parse_nav(settings, chart, isin):
    if settings.get('identifier') != isin:
        raise ValueError('Issuer share-class identity mismatch')
    configs = chart.get('seriesConfiguration', [])
    if not configs or configs[0].get('chartType') != 'Nav' or configs[0].get('identifier') != 'NAV (USD)':
        raise ValueError('Unknown NAV series/currency; no currency assumption made')
    asof = dt.datetime.strptime(chart['asOfDate'], '%d/%m/%Y').date().isoformat()
    points = []
    for timestamp, series in chart.get('values', []):
        value = series[0][0]
        if value is None:
            continue
        if not isinstance(value, (float, int)) or not math.isfinite(value) or value <= 0:
            raise ValueError('Invalid NAV observation')
        day = dt.datetime.fromtimestamp(timestamp / 1000, dt.timezone.utc).date().isoformat()
        if day > asof or (points and day <= points[-1][0]):
            raise ValueError('Unordered/future NAV observation')
        points.append([day, value])
    if len(points) < 2 or points[-1][0] != asof:
        raise ValueError('Incomplete dated NAV series')
    return {'isin': isin, 'currency': 'USD', 'asOf': asof, 'points': points,
            'benchmark': next((c.get('identifier') for c in configs if c.get('chartType') == 'Index'), None),
            'basis': 'Official fund NAV in USD; not London market price or GBP return'}


def collect(core, opts, symbols):
    results, warnings = {}, []
    root = pathlib.Path(core.ROOT) / '.terminal_sources'
    root.mkdir(exist_ok=True)
    for symbol in sorted(set(symbols) & PRODUCTS.keys()):
        isin, slug = PRODUCTS[symbol]
        prefix = BASE + isin + '-' + slug + '/'
        path = root / ('issuer-nav-' + isin + '.json')
        try:
            settings, c1, m1 = core.get_bytes(prefix+'pdpSettings', 'issuer_nav_identity_'+isin, opts.offline, opts.cache_hours)
            raw, c2, m2 = core.get_bytes(prefix+'performancechart', 'issuer_nav_chart_'+isin, opts.offline, opts.cache_hours)
            record = parse_nav(json.loads(settings), json.loads(raw), isin)
            # Raw cache recovery must not acquire a new retrieval date.
            files = [pathlib.Path(core.CACHE)/(key+isin+'.bin') for key in ('issuer_nav_identity_', 'issuer_nav_chart_')]
            retrieved = min(p.stat().st_mtime for p in files)
            record.update(source='DWS / Xtrackers', sourceUrl='https://etf.dws.com/en-gb/'+isin+'-'+slug+'/',
                          retrievedAt=dt.datetime.fromtimestamp(retrieved, dt.timezone.utc).isoformat(timespec='seconds'),
                          cached=bool(c1 or c2), recovered='stale' in m1+m2 or bool(opts.offline), requestStatus=m1+'; '+m2)
            if record['recovered']:
                warnings.append(symbol+': recovered official NAV as of '+record['asOf']+'; '+record['requestStatus'])
            path.write_text(json.dumps(record), encoding='utf-8')
        except Exception as exc:
            warnings.append(symbol+': official NAV retrieval failed: '+str(exc)[:150])
            if not path.exists():
                continue
            try:
                record=json.loads(path.read_text(encoding='utf-8'))
                if record['isin'] != isin or record['currency'] != 'USD':
                    continue
                record.update(recovered=True, cached=True, requestStatus='Recovered verified NAV after failure: '+str(exc)[:150])
            except (ValueError, KeyError):
                continue
        results[symbol]=record
    return results, warnings


def reconciliation(quote, nav, fx_history):
    """Compare the exact flagged dates, translating USD NAV only with dated FX."""
    if not nav:
        return [{**event,'status':'Issuer NAV unavailable; price discontinuity remains unresolved'}
                for event in quote.get('priceAnomalies',[])]
    by_day = dict(nav['points'])
    fx = {r['date']: r['close'] for r in fx_history
          if r.get('symbol') == 'GBPUSD=X' and isinstance(r.get('close'), (int,float))
          and math.isfinite(r['close']) and r['close'] > 0}
    out = []
    for event in quote.get('priceAnomalies', []):
        a,b=event['from'],event['to']
        if a not in by_day or b not in by_day:
            continue
        item={**event, 'navFrom':by_day[a], 'navTo':by_day[b], 'navCurrency':'USD',
              'navChangePct':100*(by_day[b]/by_day[a]-1), 'sourceUrl':nav['sourceUrl'],
              'sourceAsOf':nav['asOf'], 'retrievedAt':nav['retrievedAt'], 'recovered':nav['recovered'],
              'status':'Unreconciled price discontinuity; NAV is not an exchange closing price'}
        if quote.get('currency') in ('GBp','GBX','GBP') and a in fx and b in fx:
            item.update(fxFrom=fx[a],fxTo=fx[b],navGbpChangePct=100*((by_day[b]/fx[b])/(by_day[a]/fx[a])-1))
        if quote.get('currency') in ('GBp','GBX') and abs(event['priceTo']/100-by_day[b]) < .0001:
            item['unitEvidence']='The reported pence price / 100 matches official USD NAV within 0.0001; possible currency/series contamination, not a verified London close.'
        # This is an evidence gap, not an invented split or corrected price.
        out.append(item)
    return out
