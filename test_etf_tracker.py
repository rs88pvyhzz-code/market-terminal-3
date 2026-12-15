import datetime as dt
import pathlib
import sys
import types
import unittest

ROOT=pathlib.Path(__file__).parent
sys.path.insert(0,str(ROOT))
import etf_tracker

class CatalogTests(unittest.TestCase):
    def test_catalog(self):
        rows,warnings=etf_tracker.read_catalog(ROOT/'etf_catalog.csv')
        self.assertFalse(warnings)
        self.assertEqual(len(rows),122)
        self.assertGreaterEqual(len(set(x['market'] for x in rows)),45)
        self.assertEqual(len(rows),len(set(x['symbol'] for x in rows)))
        records={x['symbol']:x for x in rows}
        self.assertNotIn('CFR.L', records)
        self.assertNotIn('CFR.L', (ROOT/'verify_snapshot.py').read_text())
        # Retired at the owner's request, 14 Dec 2026: no reliable provider quote. Removed from the catalogue,
        # the consolidation evidence and the supplementary audit rows so they cannot reappear in any of them.
        for symbol in ('LGQM.L', 'ALAU.PA', 'TNOG.L', 'JPNL.L', 'MEUG.L', 'ASIL.L', 'CLIM.L', 'ANRJ.L', 'CNAL.L'):
            self.assertNotIn(symbol, records)
            self.assertNotIn(symbol, (ROOT/'verify_snapshot.py').read_text())
        import etf_consolidation
        self.assertNotIn('CFR.L', {r['symbol'] for r in etf_consolidation.facts()})
        self.assertFalse({'LGQM.L', 'ALAU.PA', 'TNOG.L', 'JPNL.L', 'MEUG.L', 'ASIL.L', 'CLIM.L', 'ANRJ.L', 'CNAL.L'} & {r['symbol'] for r in etf_consolidation.facts()})
        self.assertEqual(records['EMXC.L']['replication'],'Synthetic swap')
        self.assertEqual(records['SPOL.L']['replication'],'Physical full')
        self.assertEqual(records['FRIN.L']['market'],'India')
        self.assertEqual(records['HMCX.L']['market'],'UK FTSE 250')
        self.assertEqual(records['VAGP.L']['hedged'],'GBP')
        self.assertEqual(records['LTAM.L']['market'],'Latin America')
    def test_demo_does_not_invent_quotes(self):
        result=etf_tracker.demo(ROOT/'etf_catalog.csv')
        self.assertEqual(result['coverage']['quoted'],0)
        self.assertTrue(all(x['quote'] is None for x in result['funds']))
    def test_performance_uses_real_span(self):
        first=dt.date(2020,1,1)
        pts=[]
        for i in range(6*365):
            date=(first+dt.timedelta(days=i)).isoformat()
            price=100*1.05**(i/365.25)
            pts.append({'date':date,'close':price,'adjClose':price})
        compact=etf_tracker.compact_history(pts)
        self.assertGreater(len(compact),1800)
        for year in (1,3,5):
            ret,basis=etf_tracker.annualised_performance(compact,year)
            self.assertAlmostEqual(ret,5,delta=0.15)
            self.assertEqual(basis,etf_tracker.TOTAL_RETURN)
    def test_november_anniversary_uses_closest_trading_day(self):
        # Nov 9 2025 was a Sunday: use Monday Nov 10, not Friday Nov 7.
        history=[['2025-11-07',124.6,124.6],
                 ['2025-11-10',126.84,126.84],
                 ['2026-11-09',139.80,139.80]]
        # Before the chart has today's bar, 1Y is calculated to Nov 9.
        ret,basis=etf_tracker.annualised_performance(history,1)
        expected=100*(139.80/126.84-1)
        self.assertAlmostEqual(ret,round(expected,2),places=2)
        self.assertEqual(basis,etf_tracker.TOTAL_RETURN)

    def test_quote_only_completed_session_with_dates(self):
        history=[['2021-11-10',95,None],['2023-11-10',105,105],
                 ['2025-11-07',124.6,124.6],
                 ['2025-11-10',126.84,126.84],
                 ['2026-11-09',139.80,139.80]]
        q={'symbol':'VWRP.L','source':'Yahoo Finance',
           'price':140.36,'currency':'GBP','tradingDay':'2026-11-10',
           'asOf':'2026-11-10 16:35 UTC','quoteAfterRegularClose':True}
        points,appended=etf_tracker.include_completed_quote(history,q)
        self.assertTrue(appended)
        self.assertEqual(points[-1],['2026-11-10',140.36,None])
        value,basis=etf_tracker.annualised_performance(points,1)
        self.assertEqual(value,10.66)
        self.assertEqual(basis,etf_tracker.TOTAL_RETURN_LINKED)
        fund={}
        etf_tracker.attach(fund,q,points,quote_as_history=appended)
        self.assertEqual(fund['return1Y'],10.66)
        self.assertEqual(fund['returnPeriods']['1Y']['start'],'2025-11-10')
        self.assertEqual(fund['returnPeriods']['1Y']['end'],'2026-11-10')
        self.assertEqual(fund['returnEndSource'],'Yahoo after-close quote, chain-linked to last adjusted close')
        self.assertEqual(fund['returnBasis'],etf_tracker.TOTAL_RETURN_LINKED)

    def test_never_append_intraday_old_or_wrong_source(self):
        history=[['2026-11-09',139.80,139.80]]
        template={'symbol':'VWRP.L','source':'Yahoo Finance','price':140.36,
                  'tradingDay':'2026-11-10','quoteAfterRegularClose':False}
        for changes in ({},{'tradingDay':'2026-11-20','quoteAfterRegularClose':True},
                        {'source':'Unknown','quoteAfterRegularClose':True}):
            q=dict(template,**changes)
            p,used=etf_tracker.include_completed_quote(history,q)
            self.assertFalse(used)
            self.assertEqual(p,history)

    def test_london_after_close_quote_when_yahoo_period_has_advanced(self):
        # Yahoo can publish a dated 16:35 London close while reporting the
        # *next* day's regular-trading window in currentTradingPeriod.
        import build_terminal
        stamp=int(dt.datetime(2026,11,10,16,35,tzinfo=dt.timezone.utc).timestamp())
        next_day=int(dt.datetime(2026,11,11,16,30,tzinfo=dt.timezone.utc).timestamp())
        meta={'currentTradingPeriod':{'regular':{'end':next_day}}}
        eligible,evidence=build_terminal.is_market_close_quote('VWRP.L',stamp,'Europe/London',meta)
        self.assertTrue(eligible)
        self.assertIn('LSE',evidence)
        intraday=stamp-60
        self.assertFalse(build_terminal.is_market_close_quote('VWRP.L',intraday,'Europe/London',meta)[0])
        self.assertFalse(build_terminal.is_market_close_quote('VWRP.NY',stamp,'America/New_York',meta)[0])
        self.assertFalse(build_terminal.is_market_close_quote('VWRP.L',stamp,'UTC',meta)[0])

    def test_distributions_are_included(self):
        # Dist share class: price flat, 3% distribution on ex-date -> ~3% total return.
        h=[['2025-11-10',97.0873,100.0],['2026-05-01',100.0,103.0],['2026-11-10',100.0,103.0]]
        value,basis=etf_tracker.annualised_performance(h,1)
        self.assertAlmostEqual(value,3.0,places=1)
        self.assertEqual(basis,etf_tracker.TOTAL_RETURN)
    def test_linked_end_uses_prior_adjustment_factor(self):
        h=[['2025-11-10',97.0873,100.0],['2026-11-09',100.0,103.0],['2026-11-10',101.0,None]]
        value,basis=etf_tracker.annualised_performance(h,1)
        self.assertAlmostEqual(value,round(100*(101*1.03/100-1),2),places=2)
        self.assertEqual(basis,etf_tracker.TOTAL_RETURN_LINKED)
    def test_price_only_when_no_adjusted_history(self):
        h=[['2025-11-10',100,None],['2026-11-10',110,None]]
        self.assertEqual(etf_tracker.annualised_performance(h,1),(10.0,etf_tracker.PRICE_ONLY))
    def test_missing_anniversary_is_not_imputed(self):
        points=[['2024-10-01',80,80],['2026-11-10',140,140]]
        self.assertEqual(etf_tracker.annualised_performance(points,1),(None,''))

    def test_missing_data_not_fabricated(self):
        record={'symbol':'FOO','quoteStatus':'Not downloaded','return1Y':None,'return3Y':None,'return5Y':None,'returnBasis':''}
        etf_tracker.attach(record,None,[])
        self.assertEqual(record['quoteStatus'],'Unavailable')
        self.assertIsNone(record['return1Y'])
    def test_collect_graceful_failures(self):
        class Core:
            @staticmethod
            def fetch_quote(info,opts):
                return (None,[],None,'not available')
        opts=types.SimpleNamespace(workers=3,years=5)
        payload,warnings,cached=etf_tracker.collect(Core(),opts,ROOT/'etf_catalog.csv',[],[],[],[])
        self.assertEqual(payload["coverage"]["catalogued"],122)
        self.assertEqual(payload['coverage']["unavailable"],122)
        self.assertTrue(warnings)
        self.assertEqual(cached,0)

class ConsolidationRuns(unittest.TestCase):
    """The production build runs the issuer snapshot over every catalogued fund;
    the demo build does not, so check it here. A blank snapshot field (e.g. a
    fund with fees but no dated AUM) must not stop the build."""
    def test_enrich_runs_over_whole_catalogue(self):
        import etf_consolidation
        data=etf_tracker.demo(ROOT/'etf_catalog.csv')
        out=etf_consolidation.enrich(data)
        funds={f['symbol']:f for f in out['funds']}
        self.assertAlmostEqual(funds['NDIA.L']['terPct'],0.65)
        self.assertEqual(funds['EMXC.L']['isin'],'LU2009202107')
        self.assertIsNone(funds['CNYA.L'].get('fundSize'))


if __name__=='__main__':unittest.main()
