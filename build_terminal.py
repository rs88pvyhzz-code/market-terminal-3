#!/usr/bin/env python3
"""Build a self-contained, Bloomberg-inspired global market research dashboard.

Usage:
    python build_terminal.py                     # market data -> terminal.html
    python build_terminal.py --years 20           # up to 20-year history where available
    python build_terminal.py --demo               # SYNTHETIC demonstration, no network
    python build_terminal.py --offline            # read prior successful download cache

Python 3.9+ standard library only. Data: Yahoo Finance (unofficial), Bank of
England IADB and FRED graph CSV (an undocumented no-key download route).
This is an end-of-run SNAPSHOT, not a live trading service. See README.
"""
import argparse
import concurrent.futures
import csv
import datetime as dt
import io
import os
import json
import math
import pathlib
import random
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from bisect import bisect_right
from zoneinfo import ZoneInfo
import market_movers
import company_data
import regional_data
import market_intelligence
import market_fundamentals
import market_price_history
import market_analytics
import return_risk
import gilt_market
import us_treasury_market
import economic_forecasts
import market_additions
import personal_watchlist
import etf_tracker
import etf_metrics
import etf_structure
import etf_issuer_db
import etf_consolidation
import company_profiles

ROOT = pathlib.Path(__file__).resolve().parent
CACHE = ROOT / '.terminal_cache'
UA = {'User-Agent': 'Mozilla/5.0 (compatible; PersonalMarketResearch/1.0)', 'Accept': 'application/json,text/csv,text/plain,*/*'}
# Group, ticker, label, kind: yield = an interest-rate quote in percent,
# volatility = an index level, otherwise a price level (NOT necessarily a total return).
INSTRUMENTS = [
 ('Equities','^FTSE','FTSE 100','index'),('Equities','^FTMC','FTSE 250','index'),
 ('Equities','^GSPC','S&P 500','index'),('Equities','^IXIC','Nasdaq Composite','index'),
 ('Equities','^DJI','Dow Jones Industrial','index'),('Equities','^RUT','Russell 2000','index'),
 ('Equities','^STOXX50E','Euro Stoxx 50','index'),('Equities','^STOXX','STOXX Europe 600','index'),
 ('Equities','^GDAXI','DAX','index'),('Equities','^FCHI','CAC 40','index'),
 ('Equities','FTSEMIB.MI','FTSE MIB','index'),('Equities','^IBEX','IBEX 35','index'),
 ('Equities','^SSMI','Swiss Market Index','index'),('Equities','^N225','Nikkei 225','index'),
('Equities','^HSI','Hang Seng','index'),
 ('Equities','^KS11','KOSPI','index'),
 ('Equities','^AXJO','ASX 200','index'),('Equities','^NSEI','Nifty 50','index'),
 ('Equities','^BVSP','Brazil Bovespa','index'),('Equities','^MXX','Mexico IPC','index'),
 ('Equities','^GSPTSE','S&P/TSX Composite','index'),('Equities','^TWII','Taiwan Weighted','index'),
 ('Equities','^JKSE','Jakarta Composite','index'),('Equities','^STI','Singapore STI','index'),
 ('Equities','^VIX','VIX volatility','volatility'),
 ('ETFs','ACWI','iShares MSCI ACWI ETF','etf'),('ETFs','URTH','iShares MSCI World ETF','etf'),
 ('ETFs','EEM','iShares MSCI EM ETF','etf'),('ETFs','EMIM.L','iShares Core MSCI EM IMI (LSE)','etf'),('ETFs','EFA','iShares MSCI EAFE ETF','etf'),
 ('ETFs','SPY','S&P 500 ETF (SPY)','etf'),('ETFs','QQQ','Nasdaq 100 ETF (QQQ)','etf'),
 ('ETFs','IEUR','European equities ETF','etf'),('ETFs','EWJ','Japan equities ETF','etf'),
 ('ETFs','EWU','UK equities ETF','etf'),('ETFs','INDA','India equities ETF','etf'),
 ('ETFs','EWZ','Brazil equities ETF','etf'),('ETFs','EWT','Taiwan equities ETF','etf'),
 ('ETFs','XLK','US Technology ETF','etf'),('ETFs','XLF','US Financials ETF','etf'),
 ('ETFs','XLE','US Energy ETF','etf'),('ETFs','XLV','US Healthcare ETF','etf'),
 ('ETFs','XLI','US Industrials ETF','etf'),('ETFs','XLP','US Staples ETF','etf'),
 ('ETFs','XLY','US Discretionary ETF','etf'),('ETFs','XLU','US Utilities ETF','etf'),
 ('ETFs','VNQ','US REIT ETF','etf'),('ETFs','TLT','20Y+ Treasury ETF','etf'),
 ('ETFs','IEF','7–10Y Treasury ETF','etf'),('ETFs','SHY','1–3Y Treasury ETF','etf'),
 ('ETFs','LQD','IG corporate bond ETF','etf'),('ETFs','HYG','High-yield bond ETF','etf'),
 ('ETFs','TIP','Inflation-linked bond ETF','etf'),
 ('FX','GBPUSD=X','GBP/USD','fx'),('FX','GBPEUR=X','GBP/EUR','fx'),
 ('FX','EURUSD=X','EUR/USD','fx'),('FX','USDJPY=X','USD/JPY','fx'),
 ('FX','USDCHF=X','USD/CHF','fx'),('FX','AUDUSD=X','AUD/USD','fx'),
 ('FX','USDCNY=X','USD/CNY','fx'),('FX','EURGBP=X','EUR/GBP','fx'),
 ('Rates','^IRX','US 13-week bill yield¹','yield'),('Rates','^FVX','US 5Y yield¹','yield'),
 ('Rates','^TNX','US 10Y yield¹','yield'),('Rates','^TYX','US 30Y yield¹','yield'),
 ('Commodities','BZ=F','Brent crude futures','future'),('Commodities','CL=F','WTI crude futures','future'),
 ('Commodities','GC=F','Gold futures','future'),('Commodities','SI=F','Silver futures','future'),
 ('Commodities','HG=F','Copper futures','future'),('Commodities','NG=F','US natural gas futures','future'),
 ('Commodities','ZC=F','Corn futures','future'),('Commodities','ZW=F','Wheat futures','future'),
 ('Crypto','BTC-USD','Bitcoin/USD','crypto'),('Crypto','ETH-USD','Ethereum/USD','crypto'),
]
# Each official / public series has its own frequency. No attempt to call these 'live'.
FRED_MACRO = [
 ('UNRATE','us_unemployment','US unemployment','%', 'level'),
 ('CPIAUCSL','us_cpi','US CPI, 12m change','%', 'yoy12'),
 ('FEDFUNDS','fed_funds','US effective Fed funds','%', 'level'),
 ('GDPC1','us_real_gdp','US real GDP, 4q change','%', 'yoy4'),
 ('M2SL','us_m2','US M2 money supply, 12m change','%', 'yoy12'),
 ('CPILFESL','us_core_cpi','US core CPI, 12m change','%', 'yoy12'),
 ('PCEPILFE','us_core_pce','US core PCE prices, 12m change','%', 'yoy12'),
 ('PAYEMS','us_payrolls','US nonfarm payrolls, monthly change','k', 'diff'),
 ('RSAFS','us_retail_mom','US retail sales (m/m)','%', 'mom'),
 ('RSAFS','us_retail_yoy','US retail sales, 12m change','%', 'yoy12'),
]
FRED_US_YIELDS = ['DGS1','DGS2','DGS3','DGS5','DGS7','DGS10','DGS20','DGS30']
BOE_CODES = {'gilt5y':'IUDSNZC','gilt10y':'IUDMNZC','gilt20y':'IUDLNZC','bankRate':'IUDBEDR',
             'gilt5yReal':'IUDSRZC','gilt10yReal':'IUDMRZC','gilt20yReal':'IUDLRZC',
             'gilt5yInflation':'IUDSIZC','gilt10yInflation':'IUDMIZC','gilt20yInflation':'IUDLIZC'}


def today_utc(): return dt.datetime.now(dt.timezone.utc)
def iso_date(unix, tz='UTC'):
    try: zone=ZoneInfo(tz)
    except (KeyError, ValueError): zone=dt.timezone.utc
    return dt.datetime.fromtimestamp(unix, zone).date().isoformat()
def safe_float(v):
    try:
        f=float(v)
        return f if math.isfinite(f) else None
    except (TypeError, ValueError, OverflowError): return None

def rounded(v, d=5): return None if v is None else round(v, d)

def _retryable(exc):
    """Worth another try: no HTTP status (timeout, reset), 408/425/429, or a 5xx. A 404 or 403 will not improve."""
    code=getattr(exc,'code',None)
    return code is None or code in (408,425,429) or code>=500

_PATIENT_LEFT=[240.0]          # seconds of waiting any run may spend on patient retries, summed over all threads
_PATIENT_LOCK=threading.Lock()

def _spend_patience(seconds):
    with _PATIENT_LOCK:
        if _PATIENT_LEFT[0]<seconds:return False
        _PATIENT_LEFT[0]-=seconds;return True

def get_bytes(url, key, offline=False, max_age_hours=4, stale_ok=True, patient=False, validate=None, invalid_message='Response failed validation'):
    """Download with a saved copy as the last resort.

    validate(bytes)->bool: a response that fails it is treated as a failed attempt, is never saved over a good copy,
    and a saved copy that fails it is never served. patient: 5 tries 2/4/8/12 s apart for errors that can clear
    (no HTTP status, 408/425/429, 5xx) and for invalid responses, within a per-run waiting budget."""
    CACHE.mkdir(exist_ok=True)
    file=CACHE / (key + '.bin')
    usable=lambda data: validate is None or validate(data)
    if file.exists() and (offline or time.time()-file.stat().st_mtime < max_age_hours*3600):
        data=file.read_bytes()
        if offline or usable(data): return data, True, 'cached'
    if offline:
        if file.exists(): return file.read_bytes(), True, 'cached (offline)'
        raise RuntimeError('Not present in offline cache')
    last_error=None
    waits=[2,4,8,12] if patient else [0.6,1.2]
    for n in range(len(waits)+1):
        try:
            req=urllib.request.Request(url, headers=UA)
            with urllib.request.urlopen(req, timeout=25) as r: b=r.read()
            if len(b)<10: raise RuntimeError('Suspiciously short response')
            if not usable(b): raise RuntimeError(invalid_message)
            file.write_bytes(b)
            return b, False, 'downloaded'
        except Exception as exc:
            last_error=exc
            if patient and not _retryable(exc) and str(exc)!=invalid_message: break
            if n<len(waits):
                if patient and not _spend_patience(waits[n]): break
                time.sleep(waits[n])
    if stale_ok and file.exists():
        data=file.read_bytes()
        if usable(data): return data, True, 'stale cache after fetch failed: '+str(last_error)
    raise RuntimeError(str(last_error))

CNBC_UK10Y='https://quote.cnbc.com/quote-html-webservice/restQuote/symbolType/symbol?'+urllib.parse.urlencode(
    {'symbols':'UK10Y-GB','requestMethod':'itv','noform':'1','partnerId':'2','fund':'1','exthrs':'1','output':'json'})

def fetch_cnbc_uk10y(opts):
    """Indicative intraday UK 10Y gilt yield from CNBC's public quote feed.

    Undocumented, unofficial endpoint: labelled INDICATIVE on the page and never
    used for any calculation, chart or history. Fails closed (returns None) on
    any format change or implausible value; the DMO/BoE figures are unaffected.
    """
    if opts.offline: return None,None
    try:
        raw,cached,_=get_bytes(CNBC_UK10Y,'cnbc_uk10y',False,0.25)
        q=json.loads(raw.decode('utf-8'))['FormattedQuoteResult']['FormattedQuote'][0]
        if str(q.get('symbol','')).upper()!='UK10Y-GB': raise ValueError('unexpected symbol')
        num=lambda v: safe_float(str(v or '').replace('%','').replace('+','').replace(',','').strip())
        value=num(q.get('last'))
        if value is None or not 0<value<15: raise ValueError('implausible yield '+str(q.get('last')))
        change=num(q.get('change'))
        if change is not None and abs(change)>1: change=None
        return {'value':round(value,3),'changePct':change,'time':q.get('last_time') or q.get('last_timedate'),
                'retrievedAt':today_utc().isoformat(timespec='seconds'),'cached':bool(cached),
                'source':'CNBC UK10Y-GB','sourceUrl':'https://www.cnbc.com/quotes/UK10Y-GB',
                'status':'Indicative intraday quote; unofficial, not used in any calculation'},None
    except Exception as exc:
        return None,'CNBC UK 10Y indicative quote unavailable: '+str(exc)[:80]

def prior_close(pts, last_day, meta):
    # The chart's 'chartPreviousClose' is the start-of-chart comparison and is
    # NOT the prior trading close. Prefer previousClose when provided.
    p=safe_float(meta.get('previousClose'))
    if p and p>0: return p
    past=[v for d,v in pts if d < last_day]
    return past[-1] if past else (pts[-2][1] if len(pts)>1 else None)

def prior_on_or_before(pts, cutoff):
    keys=[date for date,_ in pts]
    i=bisect_right(keys, cutoff)-1
    return pts[i][1] if i>=0 else None

def fetch_intraday(symbol, opts):
    """Last 5 trading days of 30-minute closes for the 1D / 1W chart views.
    Snapshot at build time (3 builds a day), not a live feed."""
    url=('https://query1.finance.yahoo.com/v8/finance/chart/'+urllib.parse.quote(symbol,safe='')+
         '?range=5d&interval=30m&includePrePost=false')
    try:
        if not opts.offline: time.sleep(0.12)
        b,_,_=get_bytes(url,'yfi_'+urllib.parse.quote(symbol,safe='').replace('%','_'),opts.offline,opts.cache_hours)
        res=json.loads(b.decode('utf-8'))['chart']['result'][0]
        closes=res['indicators']['quote'][0].get('close',[])
        pts=[[int(t),round(v,5)] for t,v in zip(res.get('timestamp',[]),closes)
             if safe_float(v) is not None and v>0]
        return symbol,(pts if len(pts)>=4 else []),None
    except Exception as exc:
        return symbol,[],symbol+': '+str(exc)[:80]

def is_market_close_quote(symbol, quote_time, timezone, meta):
    """Identify a completed exchange session for a dated Yahoo regular quote.

    Yahoo currentTradingPeriod can refer to today's *next* session while the
    latest regularMarketTime is yesterday. On the LSE the closing auction
    completes at roughly 16:35 London time. The narrow fallback only accepts
    a London-listed security with a dated quote at or after 16:35 London time.
    It is price-only, not a fabricated adjusted-close or audited NAV.
    """
    if not isinstance(quote_time,(int,float)) or quote_time<=0:
        return False,'unverified'
    session=(meta.get('currentTradingPeriod') or {}).get('regular') or {}
    end=session.get('end')
    if isinstance(end,(int,float)) and quote_time>=end and iso_date(quote_time,timezone)==iso_date(end,timezone):
        return True,'Yahoo regular session'
    if symbol.endswith('.L') and timezone=='Europe/London':
        local=dt.datetime.fromtimestamp(quote_time,dt.timezone.utc).astimezone(ZoneInfo('Europe/London'))
        if local.weekday()<5 and (local.hour,local.minute)>=(16,35):
            return True,'LSE closing auction 16:35 London time'
    return False,'unverified'


def _chart_has_closes(b):
    """A Yahoo chart response worth keeping: at least two positive daily closes."""
    try:
        res=json.loads(b.decode('utf-8'))['chart']['result'][0]
        closes=res['indicators']['quote'][0].get('close') or []
        return sum(1 for v in closes if v is not None and safe_float(v) is not None and safe_float(v)>0)>=2
    except Exception:
        return False

def fetch_quote(info, opts):
    group, symbol, name, kind=info
    start=dt.datetime.now(dt.timezone.utc)-dt.timedelta(days=int(opts.years*365.25)+16)
    end=today_utc()+dt.timedelta(days=2)
    query=urllib.parse.urlencode({'period1':int(start.timestamp()),'period2':int(end.timestamp()),'interval':'1d','events':'div,splits','includeAdjustedClose':'true'})
    url='https://query1.finance.yahoo.com/v8/finance/chart/'+urllib.parse.quote(symbol,safe='')+'?'+query
    try:
        if not opts.offline: time.sleep(0.12)  # avoid bursty parallel requests
        b,cached,info_msg=get_bytes(url, getattr(opts,'cache_prefix','yf')+'_'+urllib.parse.quote(symbol,safe='').replace('%','_')+'_y'+str(opts.years),opts.offline,opts.cache_hours,
                                    patient=bool(getattr(opts,'patient',False)),validate=_chart_has_closes,invalid_message='Under two historical closes')
        res=json.loads(b.decode('utf-8'))['chart']['result'][0]
        m=res['meta']; tz=m.get('exchangeTimezoneName','UTC')
        closes=res['indicators']['quote'][0].get('close',[])
        adj_block=res.get('indicators',{}).get('adjclose') or []
        adjusted=adj_block[0].get('adjclose',[]) if adj_block else []
        adj_by_day={}
        if kind in ('etf','equity'):
            for t,value in zip(res.get('timestamp',[]),adjusted):
                v=safe_float(value)
                if v is not None and v>0:adj_by_day[iso_date(t,tz)]=v
        pts_by_day={}
        for t,v in zip(res.get('timestamp',[]),closes):
            vf=safe_float(v)
            if vf is not None and vf>0: pts_by_day[iso_date(t,tz)]=vf
        pts=sorted(pts_by_day.items())
        if len(pts)<2: raise RuntimeError('Under two historical closes')
        quote_time=m.get('regularMarketTime') or res['timestamp'][-1]
        last_day=iso_date(quote_time,tz)
        raw=safe_float(m.get('regularMarketPrice'))
        price=raw if raw and raw>0 else pts[-1][1]
        # A current Yahoo regularMarketPrice can be newer than the chart's
        # completed daily candle. Expose the exchange-session boundary; ETF
        # ingestion may use this quotation for *price-only* returns after close.
        # Never call it an adjusted close or silently invent dividend history.
        quote_after_close,quote_close_evidence=is_market_close_quote(symbol,quote_time,tz,m)
        prev=prior_close(pts,last_day,m)
        if not prev or prev<=0: raise RuntimeError('Invalid previous close')
        y0=last_day[:4]+'-01-01'
        # On 1 Jan, use the last observation from the prior calendar year.
        ref_ytd=prior_on_or_before(pts, (dt.date.fromisoformat(y0)-dt.timedelta(days=1)).isoformat())
        cutoff=(dt.date.fromisoformat(last_day)-dt.timedelta(days=365)).isoformat()
        ref_year=prior_on_or_before(pts,cutoff)
        # Require at least ~330 days of history to call it a 1Y price move.
        earliest=dt.date.fromisoformat(pts[0][0]); last=dt.date.fromisoformat(last_day)
        if (last-earliest).days<330: ref_year=None
        pc=lambda p: rounded(100*(price/p-1),2) if p and p>0 else None
        bp=lambda p: rounded(100*(price-p),1) if p is not None else None
        yield_quote=kind=='yield'
        q={
          'group':group,'symbol':symbol,'name':name,'kind':kind,
          'currency':m.get('currency') or ('%' if yield_quote else ''),
          'price':rounded(price,5),
          'tradingDay':last_day,
          'quoteAfterRegularClose':quote_after_close,
          'quoteCloseEvidence':quote_close_evidence,
          'changePct':None if yield_quote else pc(prev),
          'changeBp':bp(prev) if yield_quote else None,
          'ytdPct':None if yield_quote or kind=='volatility' else pc(ref_ytd),
          'yearPct':None if yield_quote or kind=='volatility' else pc(ref_year),
          'ytdBp':bp(ref_ytd) if yield_quote else None,
          'yearBp':bp(ref_year) if yield_quote else None,
          'high52':rounded(safe_float(m.get('fiftyTwoWeekHigh')),4),
          'low52':rounded(safe_float(m.get('fiftyTwoWeekLow')),4),
          'asOf':dt.datetime.fromtimestamp(quote_time,dt.timezone.utc).strftime('%Y-%m-%d %H:%M UTC'),
          'delayedMin':m.get('exchangeDataDelayedBy'),
          'cached':cached,'cacheDetail':info_msg,'source':'Yahoo Finance',
          'adjustedAvailable':len(adj_by_day)>=2,
          'returnBasis':('Dividend-adjusted close proxy (Yahoo, not verified NAV)'
                          if kind in ('etf','equity') and len(adj_by_day)>=2
                          else 'Price only (dividends excluded)')
        }
        hh=[{'date':date,'symbol':symbol,'close':rounded(val,5),
             **({'adjClose':rounded(adj_by_day[date],5)} if date in adj_by_day else {})} for date,val in pts]
        return q,hh,info_msg,None
    except Exception as exc: return None,[],None,(symbol+': '+str(exc))

def parse_boe(opts):
    start=(dt.date.today()-dt.timedelta(days=int(opts.years*365.25)+16)).strftime('%d/%b/%Y')
    url=('https://www.bankofengland.co.uk/boeapps/database/_iadb-fromshowcolumns.asp?csv.x=yes'
        +'&'+urllib.parse.urlencode({'Datefrom':start,'Dateto':'now','SeriesCodes':','.join(BOE_CODES.values()),'CSVF':'TN','UsingCodes':'Y','VPD':'Y','VFD':'N'}))
    raw,cached,msg=get_bytes(url,'boe_rates_y'+str(opts.years),opts.offline,opts.cache_hours)
    text=raw.decode('utf-8-sig',errors='replace')
    rows=[]
    for r in csv.DictReader(io.StringIO(text)):
        day=r.get('DATE') or r.get('Date') or r.get('date')
        if not day: continue
        try: date=dt.datetime.strptime(day.strip(),'%d %b %Y').date().isoformat()
        except ValueError: continue
        x={'date':date}
        for label,code in BOE_CODES.items(): x[label]=safe_float((r.get(code) or '').strip())
        if any(x[k] is not None for k in BOE_CODES): rows.append(x)
    if not rows: raise RuntimeError('No valid BoE rows; data format or access changed')
    rows.sort(key=lambda r:r['date'])
    return rows,cached,msg

def _fred_rows_csv(raw,code):
    out=[]
    for r in csv.DictReader(io.StringIO(raw.decode('utf-8-sig',errors='replace'))):
        date=r.get('observation_date') or r.get('DATE') or r.get('date')
        v=safe_float(r.get(code))
        if date and v is not None:
            try: dt.date.fromisoformat(date)
            except ValueError: continue
            out.append({'date':date,'value':v})
    return out

def _fred_rows_api(raw):
    out=[]
    for o in json.loads(raw.decode('utf-8')).get('observations',[]):
        date=o.get('date');v=safe_float(o.get('value'))  # FRED marks a missing value '.'
        if date and v is not None:
            try: dt.date.fromisoformat(date)
            except ValueError: continue
            out.append({'date':date,'value':v})
    return out

# Daily par yield curve published by the US Treasury; FRED's DGS* series are this same data.
TREASURY_COLS={'DGS1':'1 Yr','DGS2':'2 Yr','DGS3':'3 Yr','DGS5':'5 Yr','DGS7':'7 Yr','DGS10':'10 Yr','DGS20':'20 Yr','DGS30':'30 Yr'}
_TREASURY_MEMO={}
_TREASURY_LOCK=threading.Lock()

def _treasury_rows(raw_by_year,code):
    col=TREASURY_COLS[code];out={}
    for raw in raw_by_year:
        for r in csv.DictReader(io.StringIO(raw.decode('utf-8-sig',errors='replace'))):
            try: day=dt.datetime.strptime((r.get('Date') or '').strip(),'%m/%d/%Y').date().isoformat()
            except ValueError: continue
            v=safe_float((r.get(col) or '').strip())
            if v is not None: out[day]=v
    return [{'date':d,'value':v} for d,v in sorted(out.items())]

def fetch_treasury(code,opts):
    if code not in TREASURY_COLS: raise RuntimeError('No US Treasury series for '+code)
    this_year=dt.date.today().year;first=this_year-int(opts.years)-1
    with _TREASURY_LOCK:
      memo=_TREASURY_MEMO.get(first)
      if isinstance(memo,Exception): raise memo   # already failed this run; do not repeat 75 s of retries per series
      if memo is None:
       try:
        raws=[];flags=[]
        for y in range(first,this_year+1):
            url=('https://home.treasury.gov/resource-center/data-chart-center/interest-rates/daily-treasury-rates.csv/'
                 +str(y)+'/all?'+urllib.parse.urlencode({'type':'daily_treasury_yield_curve','field_tdr_date_value':y,'page':'','_format':'csv'}))
            # Completed years never change, so reuse them for a month; only the current year must be fresh.
            raw,cached,_=get_bytes(url,'ust_curve_'+str(y),opts.offline,opts.cache_hours if y==this_year else max(opts.cache_hours,720),stale_ok=False)
            raws.append(raw);flags.append(cached)
        memo=_TREASURY_MEMO[first]=(raws,all(flags))
       except Exception as e:
        _TREASURY_MEMO[first]=RuntimeError('US Treasury unavailable this run: '+str(e)[:120]);raise
    rows=_treasury_rows(memo[0],code)
    if len(rows)<2: raise RuntimeError('No data from US Treasury for '+code)
    return rows,memo[1],'downloaded from US Treasury'

_SRC_FAILS={};_SRC_OK=set()
def _source_dead(src): return _SRC_FAILS.get(src,0)>=3 and src not in _SRC_OK
def _source_result(src,ok):
    if ok: _SRC_OK.add(src);_SRC_FAILS[src]=0
    else: _SRC_FAILS[src]=_SRC_FAILS.get(src,0)+1

def fetch_fred(code,opts):
    """Official FRED API when FRED_API_KEY is set, else FRED's public CSV (not an official API; can change).
    If those fail, US Treasury yields come from the Treasury itself, then any saved copy (marked stale)."""
    start=(dt.date.today()-dt.timedelta(days=int(opts.years*365.25)+410)).isoformat()
    tag='_y'+str(opts.years);errors=[]
    key=os.environ.get('FRED_API_KEY','').strip()
    if key and _source_dead('api'): errors.append('FRED API: skipped after repeated failures this run')
    elif key:
        url='https://api.stlouisfed.org/fred/series/observations?'+urllib.parse.urlencode({'series_id':code,'api_key':key,'file_type':'json','observation_start':start})
        try:
            raw,cached,msg=get_bytes(url,'fredapi_'+code+tag,opts.offline,opts.cache_hours,stale_ok=False)
            out=_fred_rows_api(raw)
            if len(out)<2: raise RuntimeError('No data from FRED API '+code)
            _source_result('api',True)
            return sorted(out,key=lambda r:r['date']),cached,msg
        except Exception as e: _source_result('api',False);errors.append('FRED API: '+_scrub(e,key))
    url='https://fred.stlouisfed.org/graph/fredgraph.csv?'+urllib.parse.urlencode({'id':code,'cosd':start})
    if _source_dead('csv'): errors.append('FRED CSV: skipped after repeated failures this run')
    else:
      try:
        raw,cached,msg=get_bytes(url,'fred_'+code+tag,opts.offline,opts.cache_hours,stale_ok=False)
        out=_fred_rows_csv(raw,code)
        if len(out)<2: raise RuntimeError('No data from FRED '+code)
        _source_result('csv',True)
        return sorted(out,key=lambda r:r['date']),cached,msg
      except Exception as e: _source_result('csv',False);errors.append('FRED CSV: '+_scrub(e,key))
    if code in TREASURY_COLS:
        try: return fetch_treasury(code,opts)
        except Exception as e: errors.append('US Treasury: '+_scrub(e,key))
    for name,parse in (('fredapi_',_fred_rows_api),('fred_',None)):  # last resort: any saved copy, flagged stale
        f=CACHE/(name+code+tag+'.bin')
        if f.exists():
            try:
                raw=f.read_bytes();out=parse(raw) if parse else _fred_rows_csv(raw,code)
                if len(out)>=2: return sorted(out,key=lambda r:r['date']),True,'stale cache after fetch failed: '+'; '.join(errors)
            except Exception: pass
    raise RuntimeError('; '.join(errors) or 'No FRED data for '+code)

def _scrub(exc,secret):
    t=str(exc);return t.replace(secret,'***') if secret else t

def derived_yoy(rows,offset):
    # Calendar series: monthly offset 12 and quarterly offset 4.
    out=[]
    for i in range(offset,len(rows)):
        cur,prev=rows[i],rows[i-offset]
        # Avoid comparing months separated by nonstandard gaps.
        a,b=dt.date.fromisoformat(cur['date']),dt.date.fromisoformat(prev['date'])
        expected=365 if offset==12 else 365
        if abs((a-b).days-expected)>50 or prev['value']==0: continue
        out.append({'date':cur['date'],'value':round(100*(cur['value']/prev['value']-1),3)})
    return out

def derived_change(rows,percent):
    # Month-on-month change between consecutive monthly observations only.
    out=[]
    for prev,cur in zip(rows,rows[1:]):
        gap=(dt.date.fromisoformat(cur['date'])-dt.date.fromisoformat(prev['date'])).days
        if not 25<=gap<=35 or (percent and prev['value']==0):continue
        value=100*(cur['value']/prev['value']-1) if percent else cur['value']-prev['value']
        out.append({'date':cur['date'],'value':round(value,3)})
    return out

def macro_series(key,name,unit,method,rows,cached):
    if method=='level':history=rows
    elif method=='mom':history=derived_change(rows,True)
    elif method=='diff':history=derived_change(rows,False)
    else:history=derived_yoy(rows,12 if method=='yoy12' else 4)
    return {'key':key,'name':name,'unit':unit,'history':history,
            'value':rounded(history[-1]['value'],3) if history else None,
            'date':history[-1]['date'] if history else None,'cached':cached,'source':'FRED','region':'US','frequency':'monthly' if method in ('level','yoy12','mom','diff') else 'quarterly'}

def parse_us_rates(opts):
    # Pull maturities as independent series because FRED CSV can differ by frequency/date.
    datasets={}; warnings=[];cached_n=0
    with concurrent.futures.ThreadPoolExecutor(max_workers=min(4,opts.workers)) as ex:
        futures={ex.submit(fetch_fred,code,opts):code for code in FRED_US_YIELDS}
        for fut in concurrent.futures.as_completed(futures):
            code=futures[fut]
            try:
                rows,cached,message=fut.result()
                if 'stale cache' in message:warnings.append(code+': recovered dated source after retrieval failure; latest '+rows[-1]['date'])
                datasets[code]=rows;cached_n+=int(cached)
            except Exception as e: warnings.append(code+': '+str(e))
    # Daily rates can include holidays; use exact dates for coherent comparisons.
    days={}
    for code,rows in datasets.items():
        for r in rows: days.setdefault(r['date'],{'date':r['date']})[code]=r['value']
    return sorted(days.values(),key=lambda r:r['date']),warnings,cached_n

def demo_data():
    """Synthetic offline TEST fixture. Clearly labelled; never present as market data."""
    rng=random.Random(17)
    end=dt.date(2026,11,5)
    quotes=[];hist=[]
    for j,(g,s,n,k) in enumerate(INSTRUMENTS):
        initial=2500 if k=='index' else 150 if k=='etf' else 1.22 if k=='fx' else 4.1 if k=='yield' else 95
        v=initial*(1+(j%7)*0.11)
        observations=[]
        for d in range(730, -1, -1):
            day=end-dt.timedelta(days=d)
            if day.weekday()>4: continue
            v*=1+rng.gauss(.00022, .01 if k!='yield' else .003)
            observations.append((day.isoformat(),v))
        prev=observations[-2][1];start_year=next((val for date,val in reversed(observations) if date<'2026-01-01'),None)
        last=observations[-1][1]
        quotes.append({'group':g,'symbol':s,'name':n,'kind':k,'currency':'GBP' if s=='^FTSE' else 'USD',
            'price':round(last,4),'changePct':round((last/prev-1)*100,2) if k!='yield' else None,
            'changeBp':round(100*(last-prev),2) if k=='yield' else None,
            'ytdPct':round((last/start_year-1)*100,2) if start_year and k not in ['yield','volatility'] else None,
            'yearPct':round((last/observations[-252][1]-1)*100,2) if k not in ['yield','volatility'] else None,
            'ytdBp':round(100*(last-start_year),2) if k=='yield' else None,
            'yearBp':round(100*(last-observations[-252][1]),2) if k=='yield' else None,
            'low52':None,'high52':None,'asOf':'2026-11-05 16:30 UTC','delayedMin':None,'cached':False,'cacheDetail':'demo','source':'SYNTHETIC DEMO'})
        hist += [{'symbol':s,'date':date,'close':round(x,5)} for date,x in observations]
    uk=[];us=[]
    for d in range(730,-1,-1):
        day=end-dt.timedelta(days=d)
        if day.weekday()>4:continue
        k=(730-d)/730
        uk.append({'date':day.isoformat(),'gilt5y':round(4+.35*k+.09*math.sin(k*12),3),
          'gilt10y':round(4.5+.35*k+.1*math.sin(k*11),3),'gilt20y':round(5.1+.25*k+.1*math.sin(k*10),3),'bankRate':4.25 if k<.5 else 4.0,
          'gilt5yReal':round(1.3+.24*k+.1*math.sin(k*11),3),'gilt10yReal':round(1.4+.25*k+.09*math.sin(k*10),3),'gilt20yReal':round(1.65+.2*k+.07*math.sin(k*11),3),
          'gilt5yInflation':round(2.7+.11*k+.08*math.sin(k*9),3),'gilt10yInflation':round(3.1+.1*k+.07*math.sin(k*12),3),'gilt20yInflation':round(3.45+.1*k+.08*math.sin(k*9),3)})
        us.append({'date':day.isoformat(),**{'DGS'+str(y):round(3.5+.025*y+.15*math.sin(k*8),3) for y in [1,2,3,5,7,10,20,30]}})
    macro=[]
    for j,(_,key,name,unit,method) in enumerate(FRED_MACRO):
        hh=[]
        for m in range(42):
            year=2023+(m//12);month=m%12+1
            if year>2026:break
            hh.append({'date':f'{year}-{month:02d}-01','value':round(2.1+j*.45+.2*math.sin(m/4+j),2)})
        macro.append({'key':key,'name':name,'unit':unit,'value':hh[-1]['value'],'date':hh[-1]['date'],'history':hh,'cached':False,'source':'SYNTHETIC DEMO','region':'US','frequency':'monthly' if method in ('level','yoy12','mom','diff') else 'quarterly'})
    regional,eu=regional_data.demo_regional(end)
    macro.extend(regional)
    macro.append(regional_data.economic_series('uk_policy','Bank of England Bank Rate',
        [{'date':r['date'],'value':r['bankRate']} for r in uk if r['bankRate'] is not None],
        'SYNTHETIC DEMO','UK','policy',False))
    companies, company_history = company_data.demo_companies()
    extras=market_intelligence.demo_extras(end)
    demo_f=[{'symbol':c['symbol'],'trailingPE':c.get('trailingPE'),'forwardPE':c.get('forwardPE'),
              'marketCap':c.get('marketCap'),'dividendYieldPct':c.get('dividendYieldPct'),
              'revenueTTM':c.get('revenueTTM'),'netIncomeTTM':c.get('netIncomeTTM'),
              'financialCurrency':c.get('financialCurrency'),'asOf':'SYNTHETIC DEMO'} for c in companies]
    demo_news=[{'symbol':'SHEL.L','name':'Shell plc','articles':[],
                'retrievedAt':'SYNTHETIC DEMO','source':'SYNTHETIC DEMO'}]
    demo_prints,_,demo_forecasts=economic_forecasts.collect(macro,ROOT/'__none_demo_forecasts.csv')
    return {**extras,'marketHistoryMetrics':[], 'priceHistoryCoverage':{'eligible':0,'available':0,'fullFiveYears':0,'fullTenYears':0},'economicPrints':demo_prints,'forecastCoverage':{'sourced':demo_forecasts,'series':len(demo_prints)},'company_news':demo_news,'fundamentals':demo_f,'fundamentalsCoverage':{'eligible':0,'available':0,'summaries':len(demo_f),'fetchedThisRun':0},'quotes':quotes,'history':hist,'uk_rates':uk,'us_rates':us,'eu_rates':eu,'macro':macro,
            'companies':companies,'company_history':company_history,
            'movers':market_movers.demo_movers(),'generatedAt':today_utc().strftime('%Y-%m-%d %H:%M UTC'),
            'demo':True,'warnings':['DEMONSTRATION ONLY: all values and historical series are synthetic.'],
            'sources':['SYNTHETIC DEMO'],'yearsRequested':2}

def build_quality(quotes,hist,movers,fundamentals,coverage,calendar,gilts,us_bonds,macro,warnings):
    """Transparent coverage and freshness counts, not an arbitrary accuracy score."""
    today=today_utc().date()
    def age(iso):
        try:return (today-dt.date.fromisoformat(str(iso)[:10])).days
        except (ValueError,TypeError):return None
    stale=[q['symbol'] for q in quotes if (age(q.get('asOf')) or 0)>4]
    suspicious=[q['symbol'] for q in quotes if q.get('changePct') is not None
        and abs(q['changePct'])>(15 if q.get('kind')=='index' else 35)]
    coverage_by_index=[]
    fund={f['symbol'] for f in fundamentals if f.get('trailingPE') is not None}
    for m in movers:
        members=m.get('constituents',[])
        coverage_by_index.append({'name':m.get('name',m.get('id','')),
            'members':m.get('members') or len(members),'quoted':sum(bool(q.get('current')) for q in members),
            'peAvailable':sum(q.get('symbol') in fund for q in members)})
    return {'requested':len(INSTRUMENTS),'quoted':len(quotes),'staleQuotes':stale,
      'unusualPriceMoves':suspicious[:20], 'adjustedSeries':len({r['symbol'] for r in hist if r.get('adjClose') is not None}),
      'fundamentalsCovered':coverage.get('summaries',len(fundamentals)),
      'fundamentalsEligible':coverage.get('eligible',0),
      'indexCoverage':coverage_by_index,'futureCalendar':len(calendar),
      'macroeconomicSeries':len(macro),'pricedGilts':sum(bool(x.get('quoted')) for x in gilts),
      'pricedUSTreasuries':sum(bool(x.get('quoted')) for x in us_bonds),
      'retrievalWarnings':len(warnings),'generatedAt':today_utc().isoformat()}

def build(opts):
    if not opts.demo:
        import source_archive
        source_archive.restore(published=not opts.offline)
    watchlist,watch_errors=personal_watchlist.read_watchlist(ROOT/'personal_watchlist.csv')
    if opts.demo:
        demo=demo_data()
        demo['credit_spreads']=[]
        demo['market_valuations']=market_additions.market_valuation(demo['movers'],demo.get('fundamentals',[]),demo['companies'],demo['us_rates'],demo['uk_rates'])
        # Demonstration uses only synthetic company data; never show invented facts as live.
        import company_research
        for c in demo['companies']:
            c['research']=company_research.analyse(c.get('annual',[]),company_research.financial_sector(c))
        import research_intelligence
        for c in demo['companies']:
            c['intelligence']=research_intelligence.compose(c,{},demo['companies'],asof=demo['generatedAt'][:10])
        demo_profiles={c['symbol']:c for c in demo['companies']}
        demo_hist={}
        for r in demo.get('company_history',[]):demo_hist.setdefault(r['symbol'],[]).append(r)
        demo['marketAnalytics']={'breadth':[],'sectorPerformance':[],'historyCount':0,'generatedDate':today_utc().date().isoformat()}
        demo['personalWatchlist']=watchlist
        demo['watchlist_quotes']=[{'symbol':w['symbol'],'name':w['name'],'kind':'equity','price':demo_profiles[w['symbol']]['price'],
            'currency':demo_profiles[w['symbol']]['priceCurrency'],'changePct':demo_profiles[w['symbol']]['changePct'],
            'asOf':'2026-11-05 16:30 UTC','source':'SYNTHETIC DEMO'} for w in watchlist if w['symbol'] in demo_profiles]
        demo['watchlist_history']=[{'symbol':w['symbol'],'points':personal_watchlist.thin_history(demo_hist.get(w['symbol'],[]))} for w in watchlist if w['symbol'] in demo_hist]
        demo['watchlist_news']=[]
        demo['watchlistCoverage']=personal_watchlist.coverage(watchlist,demo['watchlist_quotes'],[],demo['watchlist_history'],demo['companies'])
        demo['company_events']=[]
        demo['companyEventCoverage']={'detailedProfiles':len(demo['companies']),'datedEvents':0,'issuerSourced':0}
        demo['etfTracker']=etf_tracker.demo(ROOT/'etf_catalog.csv')
        return demo
    # Persist the visible watchlist in source control; it contains symbols only.
    # The site's public repository must not receive personal position values.
    existing={s.upper() for s in opts.companies}
    for item in watchlist:
        if item['assetType'] in ('stock','investment_trust') and item['symbol'].upper() not in existing:
            opts.companies.append(item['symbol'])
            existing.add(item['symbol'].upper())
    quotes=[];hist=[];warnings=list(watch_errors);cached_count=0
    print(f'Downloading {len(INSTRUMENTS)} market series ({opts.years} years requested) ...',flush=True)
    with concurrent.futures.ThreadPoolExecutor(max_workers=opts.workers) as ex:
        futures={ex.submit(fetch_quote,rec,opts):rec[1] for rec in INSTRUMENTS}
        for i,fut in enumerate(concurrent.futures.as_completed(futures),1):
            q,hh,msg,err=fut.result()
            if err: warnings.append('Yahoo '+err)
            else:
                quotes.append(q);hist.extend(hh);cached_count+=int(q['cached'])
                if 'stale cache' in (q.get('cacheDetail') or ''): warnings.append('Yahoo '+q['symbol']+': stale cached response')
            if i%10==0 or i==len(INSTRUMENTS): print(f'  {i}/{len(INSTRUMENTS)} checked; {len(quotes)} successful',flush=True)
    intraday={}
    if not opts.offline:
        with concurrent.futures.ThreadPoolExecutor(max_workers=opts.workers) as ex:
            for sym,pts,err in ex.map(lambda r:fetch_intraday(r[1],opts),[r for r in INSTRUMENTS if r[1] in {q['symbol'] for q in quotes}]):
                if pts:intraday[sym]=pts
        print(f'Intraday 30-minute bars: {len(intraday)}/{len(quotes)} instruments',flush=True)
    order={rec[1]:i for i,rec in enumerate(INSTRUMENTS)}
    quotes.sort(key=lambda x:order[x['symbol']]);hist.sort(key=lambda x:(order[x['symbol']],x['date']))
    # Quarantine defective individual observations; do not fail a complete
    # source download because one instrument supplied a bad close or duplicate.
    hist,return_validation=return_risk.validate_market_history(hist)
    if (return_validation['invalidPricePoints'] or return_validation['invalidAdjustedPoints']
            or return_validation['conflictingDates']):
        warnings.append('Historical return validation quarantined '+
            str(return_validation['invalidPricePoints'])+' invalid closes, '+
            str(return_validation['invalidAdjustedPoints'])+' invalid adjusted closes and '+
            str(return_validation['conflictingDates'])+' conflicting dates; details in Data Quality.')
    if return_validation['suspiciousMoveSymbols']:
        warnings.append('Suspicious historical return windows (not rewritten): '+
            ', '.join(return_validation['suspiciousMoveSymbols'][:15]))
    try:
        uk,b_c,boe_msg=parse_boe(opts);cached_count+=int(b_c)
        if 'stale cache' in boe_msg: warnings.append('BoE: stale cached response')
        print(f'BoE: {len(uk)} daily observations',flush=True)
    except Exception as e: uk=[];warnings.append('BoE: '+str(e))
    macro=[]
    with concurrent.futures.ThreadPoolExecutor(max_workers=min(4,opts.workers)) as ex:
        # One download per FRED code; several series (e.g. m/m and 12m) can derive from it.
        future={ex.submit(fetch_fred,code,opts):code for code in dict.fromkeys(c for c,*_ in FRED_MACRO)}
        for fut in concurrent.futures.as_completed(future):
            code=future[fut]
            try:
                series,cached,msg=fut.result();cached_count+=int(cached)
                for c,key,name,unit,method in FRED_MACRO:
                    if c==code:macro.append(macro_series(key,name,unit,method,series,cached))
                if 'stale cache' in msg: warnings.append('FRED '+code+': stale cached response')
            except Exception as e: warnings.append('FRED '+code+': '+str(e))
    regional,eu,regional_warnings,n_region_cached=regional_data.get_regional_data(sys.modules[__name__],opts)
    macro.extend(regional);cached_count+=n_region_cached
    if uk:
        uk_policy=[{'date':r['date'],'value':r['bankRate']} for r in uk if r.get('bankRate') is not None]
        if uk_policy:
            macro.append(regional_data.economic_series('uk_policy','Bank of England Bank Rate',uk_policy,
              'Bank of England','UK','policy',False,'https://www.bankofengland.co.uk/boeapps/database/Bank-Rate.asp'))
    warnings.extend(regional_warnings)
    order_macro={x[1]:i for i,x in enumerate(FRED_MACRO)}
    macro.sort(key=lambda x:order_macro.get(x['key'],len(order_macro)))
    economic_prints,forecast_warn,forecast_count=economic_forecasts.collect(macro,ROOT/'consensus_forecasts.csv')
    warnings.extend(forecast_warn)
    us,uswarn,n_us_cached=parse_us_rates(opts);cached_count+=n_us_cached
    warnings.extend('FRED '+w for w in uswarn)
    us_real,realwarn,n_real_cached=market_intelligence.collect_us_real(sys.modules[__name__],opts)
    warnings.extend(realwarn);cached_count+=n_real_cached
    # Use one common fetch/cache layer and the validated Eurostat JSON-stat parser.
    class SovereignAdapter:
        get_bytes=staticmethod(get_bytes)
        parse_jsonstat=staticmethod(regional_data.parse_jsonstat)
    sovereign,sovwarn,n_sov_cached=market_intelligence.collect_sovereign(SovereignAdapter,opts)
    warnings.extend(sovwarn);cached_count+=n_sov_cached
    news,newwarn,n_news_cached=market_intelligence.collect_news(sys.modules[__name__],opts)
    warnings.extend(newwarn);cached_count+=n_news_cached
    calendar,calwarn,n_cal_cached=market_intelligence.collect_calendar(sys.modules[__name__],opts)
    warnings.extend(calwarn);cached_count+=n_cal_cached
    movers=[]
    if not opts.no_movers:
        movers,mwarn=market_movers.build_market_movers(sys.modules[__name__],opts)
        warnings.extend(mwarn)
    companies=[]; company_history=[]
    if not opts.no_companies:
        selections=company_data.company_universe(opts.companies)
        print(f'Companies: retrieving selected-company data for {len(selections)} tickers ...',flush=True)
        with concurrent.futures.ThreadPoolExecutor(max_workers=min(2, opts.workers)) as ex:
            fs={ex.submit(company_data.fetch_company,sym,name,sys.modules[__name__],opts):sym for sym,name in selections}
            for f in concurrent.futures.as_completed(fs):
                sym=fs[f]
                try:
                    company, hh, err=f.result()
                    companies.append(company)
                    company_history.extend(hh)
                    if err: warnings.append('Company '+err)
                except Exception as exc: warnings.append(f'Company {sym}: {exc}')
        company_order={sym:i for i,(sym,_) in enumerate(selections)}
        companies.sort(key=lambda r:company_order.get(r['symbol'],9999))
    # Save historical prices for the most unusual movers, without needing a paid
    # API or downloading financial statements for every index constituent.
    focus=market_intelligence.focus_movers(movers,limit=opts.mover_history_limit)
    detailed_syms={c['symbol'] for c in companies}
    price_targets=[c for c in focus if c['symbol'] not in detailed_syms]
    if price_targets and not opts.offline:
        import copy
        hist_opts=copy.copy(opts);hist_opts.years=min(opts.years,10)
        print(f'Mover price history: retrieving {len(price_targets)} ticker histories ...',flush=True)
        with concurrent.futures.ThreadPoolExecutor(max_workers=min(2,opts.workers)) as pool:
            tasks={pool.submit(fetch_quote,('Companies',x['symbol'],x['name'],'equity'),hist_opts):x for x in price_targets}
            for fut in concurrent.futures.as_completed(tasks):
                x=tasks[fut]
                try:
                    q,hh,msg,err=fut.result()
                    if hh: company_history.extend(hh)
                    if err and len(warnings)<35:warnings.append('Mover history '+x['symbol']+': '+str(err)[:130])
                except Exception as e:
                    if len(warnings)<35:warnings.append('Mover history '+x['symbol']+': '+str(e)[:130])
    watch_quotes,watch_history,wqw,watch_cached=personal_watchlist.collect_quotes(sys.modules[__name__],opts,watchlist)
    warnings.extend(wqw);cached_count+=watch_cached
    watch_news,wnw,wn_cached=personal_watchlist.collect_news(sys.modules[__name__],opts,watchlist)
    warnings.extend(wnw);cached_count+=wn_cached
    watch_coverage=personal_watchlist.coverage(watchlist,watch_quotes,watch_news,watch_history,companies)
    print(f'Personal watchlist: {watch_coverage["quoted"]}/{len(watchlist)} quotes, {watch_coverage["historical"]} charts, {watch_coverage["newsWithResults"]} news matches',flush=True)
    company_news,nwarn,nnews_cached=market_intelligence.collect_company_news(
        sys.modules[__name__],opts,movers,limit=opts.company_news_limit,companies=companies)
    warnings.extend(nwarn);cached_count+=nnews_cached
    fundamentals, fcoverage, fwarnings=market_fundamentals.collect(
        movers,companies, ROOT/'.terminal_fundamentals', batch_size=opts.fundamentals_batch,
        offline=opts.offline or opts.no_fundamentals)
    warnings.extend(fwarnings)
    retained=market_fundamentals.fill_missing(companies,fundamentals)
    if retained:warnings.append('Provider ratios unavailable today; last good figures shown for '+', '.join(retained))
    # Full profiles (accounts, valuation, calendar) for FTSE 100 + the 100 largest US
    # companies, refreshed in rotation and published for the next build to restore.
    profiles,profile_coverage,profile_warnings=company_profiles.collect(
        movers,fundamentals,companies,ROOT/'.terminal_profiles',batch=35,
        offline=opts.offline or opts.no_fundamentals or opts.no_companies)
    warnings.extend(profile_warnings)
    import company_research
    company_research.enrich(companies,profiles,ROOT/'.terminal_profiles',offline=opts.offline)
    import research_intelligence
    try:
        research_coverage,research_warnings=research_intelligence.collect(companies,profiles,ROOT/'.terminal_research',news=[*watch_news,*company_news],offline=opts.offline or opts.no_companies,batch=6)
        warnings.extend(research_warnings)
        research_intelligence.publish(ROOT/'.terminal_research',ROOT/'public')
        print(f'Research evidence: {research_coverage["primaryCovered"]}/{research_coverage["companies"]} with primary documents; {research_coverage["refreshed"]} refreshed',flush=True)
    except Exception as exc:
        warnings.append('Research evidence unavailable; core terminal preserved: '+str(exc)[:150])
        for c in [*companies,*profiles]:
            c['intelligence']=research_intelligence.compose(c,{},[*companies,*profiles])
    import source_integrity
    source_integrity.annotate([*companies,*profiles])
    source_archive.publish()
    company_profiles.publish(ROOT/'.terminal_profiles',ROOT/'public')
    print(f'Company profiles: {profile_coverage["profiles"]}/{profile_coverage["universe"]} cached; {profile_coverage["fetchedThisRun"]} refreshed this run',flush=True)
    print(f'Fundamentals: {fcoverage["summaries"]} of {fcoverage["eligible"]} unique constituents have summaries; {fcoverage["available"]} have P/E',flush=True)
    history_symbols, history_coverage, history_warnings=market_price_history.collect(
        sys.modules[__name__], opts, movers, company_history,
        cache_dir=ROOT/'.terminal_price_history', batch=opts.price_history_batch, watchlist=watchlist)
    warnings.extend(history_warnings)
    market_history_metrics=market_price_history.screener_metrics(ROOT/'.terminal_price_history')
    market_analytics_data=market_analytics.build(
        movers, fundamentals, hist, ROOT/'.terminal_price_history'/market_price_history.CACHE_NAME,
        today=today_utc().date().isoformat())
    print('Market analytics: '+str(len(market_analytics_data['breadth']))+
          ' breadth indices and '+str(sum(len(m['sectors']) for m in market_analytics_data['sectorPerformance']))+
          ' sector groups', flush=True)
    print('History coverage: '+str(history_coverage.get('available',0))+'/'+str(history_coverage.get('eligible',0))+' available; '+str(history_coverage.get('fullFiveYears',0))+' span five years',flush=True)
    # Official FedInvest U.S. Treasury security quotations; dated, not live.
    us_bonds,us_treasury_history,ust_warnings,ust_cached=us_treasury_market.collect(sys.modules[__name__],opts)
    warnings.extend(ust_warnings);cached_count+=ust_cached
    print(f'US Treasuries: {len(us_bonds)} listed with dated quotations, {len(us_treasury_history)} prices',flush=True)
    # Optional individual UK government-bond indicative clean-price snapshot.
    # Never invent missing quotes; source and date are retained for every bond.
    gilts,gilt_history,gilt_warnings,gilt_cached=gilt_market.collect(sys.modules[__name__],opts)
    warnings.extend(gilt_warnings)
    gilt_market.publish(ROOT/'public')
    uk10y_indicative,cnbc_warning=fetch_cnbc_uk10y(opts)
    if cnbc_warning:warnings.append(cnbc_warning)
    cached_count+=gilt_cached
    print(f'Gilts: {len(gilts)} DMO bonds ({sum(x.get("indexLinked",False) for x in gilts)} index-linked), {sum(x["quoted"] for x in gilts)} dated price quotes; {len(gilt_history)} saved observations',flush=True)
    # Corporate spreads are sourced ICE/FRED OAS index levels, not single-bond yields.
    credit_spreads,credit_warnings,credit_cached=market_additions.collect_credit(sys.modules[__name__],opts)
    warnings.extend(credit_warnings);cached_count+=credit_cached
    market_valuations=market_additions.market_valuation(movers,fundamentals,companies,us,uk,asof=today_utc().date().isoformat())
    bulk_events,bulk_warnings=market_additions.collect_market_earnings(movers,companies,offline=opts.offline or opts.no_companies)
    warnings.extend(bulk_warnings)
    # Earnings / dividend dates for every index constituent with a financial summary.
    constituent_names={}
    for market in movers:
        for row in market.get('constituents') or []:
            if row.get('symbol'):constituent_names.setdefault(str(row['symbol']).upper(),row.get('name') or row['symbol'])
    summary_events=[]
    for f in fundamentals:
        sym=str(f.get('symbol') or '').upper()
        if not sym:continue
        for key,typ,title in (('nextEarningsDate','earnings','Earnings date (provider estimate)'),
                              ('exDividendDate','ex-dividend','Ex-dividend date'),
                              ('dividendPaymentDate','dividend-payment','Dividend payment date')):
            if f.get(key):
                summary_events.append({'symbol':sym,'company':constituent_names.get(sym,sym),'date':f[key],'endDate':None,
                    'type':typ,'title':title,'time':None,'status':'Indicative — index summary',
                    'source':'Yahoo Finance summary (unverified, refreshed fortnightly)',
                    'sourceUrl':'https://finance.yahoo.com/quote/'+urllib.parse.quote(sym,safe='.')+'/'})
    company_events,event_warnings,event_coverage=market_additions.issuer_events(companies+profiles,ROOT/'company_events.csv',bulk_events=bulk_events,summary_events=summary_events)
    warnings.extend(event_warnings)
    print(f'Credit: {len(credit_spreads)} / {len(market_additions.CREDIT_SERIES)} FRED series; market valuation: {len(market_valuations)} indices; issuer events: {len(company_events)}',flush=True)
    etf_data,etf_warnings,etf_cached=etf_tracker.collect(sys.modules[__name__],opts,ROOT/'etf_catalog.csv',quotes,hist,watch_quotes,watch_history)
    warnings.extend(etf_warnings);cached_count+=etf_cached
    etf_data,metric_warnings,metric_cached=etf_metrics.enrich(etf_data,sys.modules[__name__],opts,hist)
    warnings.extend(metric_warnings);cached_count+=metric_cached
    etf_data,structure_warnings,structure_cached=etf_structure.enrich(etf_data,offline=opts.offline)
    warnings.extend(structure_warnings);cached_count+=structure_cached
    etf_data,issuer_warnings,issuer_cached=etf_issuer_db.enrich(etf_data,offline=opts.offline)
    warnings.extend(issuer_warnings);cached_count+=issuer_cached
    etf_data=etf_consolidation.enrich(etf_data)
    import etf_source_review
    issuer_nav,nav_warnings=etf_source_review.collect(sys.modules[__name__],opts,[f['symbol'] for f in etf_data['funds']])
    warnings.extend(nav_warnings)
    for q in watch_quotes:
        if q['symbol'] in etf_source_review.PRODUCTS:
            q['sourceReconciliation']=etf_source_review.reconciliation(q,issuer_nav.get(q['symbol']),hist)
    for f in etf_data['funds']:
        if f['symbol'] in issuer_nav:
            f['officialNav']=issuer_nav[f['symbol']]
        q=next((q for q in watch_quotes if q['symbol']==f['symbol']),{})
        if q.get('sourceReconciliation'):
            f['sourceReconciliation']=q['sourceReconciliation']

    quality=build_quality(quotes,hist,movers,fundamentals,fcoverage,calendar,gilts,us_bonds,macro,warnings)
    quality['returnValidation']=return_validation
    quality['returnMethod']={
        'equitiesEtfs':'Actual Yahoo dividend/split-adjusted closes where available; proxy, not NAV',
        'marketIndices':'Price only unless a separately identified official total-return index is supplied',
        'doubleCountPrevention':'Never add cash dividend events to Yahoo adjClose',
        'sharpe':'Not calculated without a dated, currency-matched overnight risk-free series',
        'annualisation':'Daily exchange-traded returns use 252; weekly data use 52; calendar-daily crypto requires 365'
    }
    quality['personalWatchlist']=watch_coverage
    quality['priceHistory']=history_coverage
    return {'etfTracker':etf_data,'personalWatchlist':watchlist,'watchlist_quotes':watch_quotes,'watchlist_history':watch_history,
            'watchlist_news':watch_news,'watchlistCoverage':watch_coverage,
            'credit_spreads':credit_spreads,'market_valuations':market_valuations,'company_events':company_events,'companyEventCoverage':event_coverage,'companyProfiles':profiles,'companyProfilesCoverage':profile_coverage,
            'quality':quality,'economicPrints':economic_prints,'forecastCoverage':{'sourced':forecast_count,'series':len(economic_prints)},
            'us_treasuries':us_bonds,'us_treasury_history':us_treasury_history,'gilts':gilts,'gilt_history':gilt_history,'ukGilt10yIndicative':uk10y_indicative,'giltFreshness':json.loads((ROOT/'.terminal_sources/dmo_verification.json').read_text()) if (ROOT/'.terminal_sources/dmo_verification.json').exists() else {},
'fundamentals':fundamentals,'fundamentalsCoverage':fcoverage,
            'priceHistorySymbols':history_symbols,'priceHistoryCoverage':history_coverage,
            'marketHistoryMetrics':market_history_metrics,
            'marketAnalytics':market_analytics_data,
            'company_news':company_news,
            'news':news,'calendar':calendar,'us_real':us_real,'sovereign_yields':sovereign,
        'companies':companies,'company_history':company_history,
       'movers':movers,'quotes':quotes,'history':hist,'intraday':intraday,'uk_rates':uk,'us_rates':us,'eu_rates':eu,'macro':macro,
       'generatedAt':today_utc().strftime('%Y-%m-%d %H:%M UTC'),'demo':False,
       'warnings':warnings,'sources':['Yahoo Finance (unofficial)','Bank of England','FRED graph CSV (unofficial download)','Office for National Statistics','Eurostat','European Central Bank','UK Debt Management Office D10B purchase/sale service prices (dated)','US Treasury FedInvest rates/prices (dated)','FRED / ICE BofA corporate OAS (third-party licensed)', 'Yahoo Finance / yfinance calendar (indicative issuer dates)','Personal watchlist: source tickers only; no holdings or valuations'],
       'yearsRequested':opts.years,'cachedSeries':cached_count}

# ---------------------------------------------------------------------------
# Front-end assembly: one ordered manifest instead of chained string replaces.
# Order matters: later stylesheets and scripts override earlier ones.
# Each insertion point must exist exactly once or the build stops; previously a
# missing marker silently dropped a whole layer from the published page.
# terminal_layout.css/js are deliberately NOT listed: build_site.py injects them
# last, after the post-build processors, so the layout has the final word.
# ---------------------------------------------------------------------------
FRONTEND_EARLY_JS = ['equity_research.js', 'equity_research_r2.js', 'terminal_navigation.js', 'market_briefing.js']
FRONTEND_LATE_JS = ['terminal_redesign.js', 'terminal_etf_presentation.js', 'etf_original_presentation.js',
                    'terminal_release28.js', 'terminal_release29.js', 'terminal_release210.js',
                    'terminal11_restoration.js', 'terminal12_design.js', 'news_dates.js', 'watchlist_changes.js', 'company_coverage.js', 'news_visits.js', 'source_review.js', 'deferred_data.js']
FRONTEND_CSS = [('release24-styles', 'terminal_redesign.css'),
                ('etf-original-styles', 'etf_original_presentation.css'),
                ('release28-styles', 'terminal_release28.css'),
                ('release29-styles', 'terminal_release29.css'),
                ('release210-styles', 'terminal_release210.css'),
                ('terminal1-original-theme', 'terminal1_original_theme.css'),  # original Terminal 1 visual specification
                ('terminal11-layout-adapter', 'terminal11_adapter.css'),
                ('terminal12-styles', 'terminal12_design.css')]


def _asset(name):
    path = ROOT / name
    if not path.is_file():
        raise SystemExit(f'Front-end asset missing: {name}')
    return path.read_text('utf-8')


def _inject_once(template, marker, text, label):
    n = template.count(marker)
    if n != 1:
        raise SystemExit(f'Template insertion point for {label} found {n} times (expected exactly 1): {marker!r}')
    return template.replace(marker, text)


def assemble_frontend(template):
    # Terminal's historical template still embeds a legacy ETF frontend.
    # Use the maintained ETF source exactly once, inside the same app scope.
    # Without this, edits to etf_frontend.js never reach the live terminal.
    etf_start='const ETF_DATA = D.etfTracker || {funds:[],history:[],coverage:{}};'
    etf_end='// ETF CHARGES + INDICATIVE TRACKING ERROR'
    if template.count(etf_start)!=1 or template.count(etf_end)!=1:
        raise SystemExit('Expected a unique inline ETF frontend and subsequent analytics boundary')
    lo=template.index(etf_start)
    hi=template.index(etf_end,lo)
    template=template[:lo]+_asset('etf_frontend.js').rstrip()+'\n\n'+template[hi:]
    template = _inject_once(template, '/*__EQUITY_RESEARCH__*/',
                            '\n'.join(_asset(f) for f in FRONTEND_EARLY_JS), 'early scripts')
    template = _inject_once(template, '\ninit();\n',
                            '\n' + '\n'.join(_asset(f) for f in FRONTEND_LATE_JS) + '\ninit();\n', 'late scripts')
    styles = ''.join(f'<style id="{sid}">{_asset(f)}</style>' for sid, f in FRONTEND_CSS)
    return _inject_once(template, '</head>', styles + '</head>', 'stylesheets')


def main():
    p=argparse.ArgumentParser(description=__doc__,formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('--years',type=int,default=20,help='historical years requested (1–25, default 20)')
    p.add_argument('--workers',type=int,default=3,help='concurrent network requests (1–6, default 3)')
    p.add_argument('--cache-hours',type=float,default=4,help='re-use recent downloads (default 4h)')
    p.add_argument('--offline',action='store_true',help='build using only previously cached responses')
    p.add_argument('--demo',action='store_true',help='generate an explicitly SYNTHETIC, offline interactive demo')
    p.add_argument('--output',default=None,help='output HTML filename')
    p.add_argument('--movers-markets',default=','.join(market_movers.DEFAULT_MARKETS),
        help='index constituent markets for top 10 movers: FTSE100,FTSE250,SP500,NASDAQ100 (default all four)')
    p.add_argument('--no-movers',action='store_true',help='skip constituent-level mover downloads')
    p.add_argument('--companies',default='',help='extra company tickers separated by commas (e.g. SHEL.L,MSFT)')
    p.add_argument('--no-companies',action='store_true',help='skip detailed company collection')
    p.add_argument('--fundamentals-batch',type=int,default=150,help='maximum new constituent financial summaries per build (default 150)')
    p.add_argument('--mover-history-limit',type=int,default=12,help='up to 12 daily movers receive ten-year price history')
    p.add_argument('--price-history-batch',type=int,default=60,help='number of additional ten-year charts downloaded per update')
    p.add_argument('--company-news-limit',type=int,default=12,help='fetch related headlines for up to 12 large daily movers')
    p.add_argument('--no-fundamentals',action='store_true',help='read existing financial cache only')
    a=p.parse_args()
    if not 1<=a.years<=25: p.error('--years must be 1–25')
    if not 1<=a.workers<=6: p.error('--workers must be 1–6')
    if not 0<=a.fundamentals_batch<=150:p.error('--fundamentals-batch must be 0–150')
    if not 0<=a.mover_history_limit<=30:p.error('--mover-history-limit must be 0–30')
    if not 0<=a.price_history_batch<=125:p.error('--price-history-batch must be 0–125')
    if not 0<=a.company_news_limit<=30:p.error('--company-news-limit must be 0–30')
    if not a.no_movers:
        unknown=set(a.movers_markets.upper().split(','))-set(market_movers.MARKET_CONFIG)
        if unknown: p.error('unknown movers market(s): '+', '.join(sorted(unknown)))
    a.companies=[x.strip() for x in a.companies.split(',') if x.strip()]
    payload=build(a)
    import market_briefing
    market_briefing.enrich(payload)
    payload["newsDiagnostics"]=market_intelligence.NEWS_DIAGNOSTICS if not a.demo else []
    if not payload['quotes'] and not payload['uk_rates'] and not payload['macro'] and not payload['us_rates']:
        raise SystemExit('No data was retrieved. Check internet access; use --demo to preview the interface.')
    template=(ROOT/'terminal_template.html').read_text('utf-8')
    template=assemble_frontend(template)
    # Links to the repository (e.g. 'edit watchlist') follow whichever repo builds the site.
    repo=__import__('os').environ.get('GITHUB_REPOSITORY')
    if repo and '/' in repo: template=template.replace('rs88pvyhzz-code/market-terminal',repo)
    marker='/*__DATA__*/null'
    if template.count(marker)!=1: raise SystemExit('Missing template data placeholder')
    js=json.dumps(payload,ensure_ascii=False,separators=(',',':')).replace('</','<\\/')
    if not a.demo:
        import source_integrity
        (ROOT/'public').mkdir(exist_ok=True)
        source_integrity.report(payload,ROOT/'public'/'source_verification.json')
    dest=ROOT/(a.output or ('terminal_demo.html' if a.demo else 'terminal.html'))
    dest.write_text(template.replace(marker,js),'utf-8')
    print(f'Wrote {dest.name}: {len(payload["quotes"])} instruments, {len(payload["history"])} closes, '
          f'{len(payload["uk_rates"])} UK rates, {len(payload["us_rates"])} US rates, {len(payload["eu_rates"])} euro rates, '
          f'{len(payload["macro"])} economic series, {len(payload["sovereign_yields"])} sovereign-yield observations, {len(payload["news"])} news headlines, {len(payload["calendar"])} scheduled releases, {len(payload["movers"])} mover markets, '+
          f'{len(payload["companies"])} company profiles; {len(payload["warnings"])} warnings')
    if payload['warnings']:
        for w in payload['warnings'][:12]: print('WARNING:',w)
    return 0

if __name__=='__main__': sys.exit(main())
