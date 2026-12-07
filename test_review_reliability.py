"""Synthetic edge cases; separately validate real production sources in CI/browser."""
import datetime as dt
import json
from pathlib import Path
import subprocess
import unittest
from market_briefing import classify,enrich
from official_calendars import parse_bea,parse_fed
from gilt_market import price_decimals

NOW=dt.datetime(2026,12,7,21,tzinfo=dt.timezone.utc)
class ReviewReliability(unittest.TestCase):
    def news(self,title,**extra):
        return classify(dict(title=title,url='https://example.org/fixture',published='2026-12-07 19:00 UTC',retrievedAt='2026-12-07T20:00:00Z',source='Fixture',**extra),NOW,['Nvidia','Microsoft'])
    def test_unrelated_departure_not_briefing_or_significant(self):
        item=self.news('Promise Keepers CEO steps down')
        self.assertFalse(item['briefingEligible']);self.assertNotIn('market_moving',item['categories'])
    def test_known_departure_retained_but_not_invented_significance(self):
        item=self.news('Nvidia CEO resigns')
        self.assertTrue(item['briefingEligible']);self.assertNotIn('market_moving',item['categories'])
    def test_real_financial_evidence_still_significant(self):
        self.assertIn('market_moving',self.news('Microsoft shares plunge 8% after results')['categories'])
        self.assertTrue(self.news('Federal Reserve cuts interest rates',official=True,**{})['briefingEligible'])
    def test_material_unknown_issuer_is_not_blocked_by_relevance_gate(self):
        for title in ['Acme CEO issues profit warning','Acme withdraws annual guidance','Acme CEO announces acquisition for $5 billion']:
            item=self.news(title)
            self.assertTrue(item['briefingEligible'],title)
            self.assertIn('market_moving',item['categories'],title)
    def test_covered_universe_does_not_expand_personal_watchlist(self):
        p={'generatedAt':'2026-12-07 21:00 UTC','personalWatchlist':[{'symbol':'SHEL.L','name':'Shell plc'}],'companies':[{'symbol':'MSFT','name':'Microsoft Corporation'}],
           'news':[dict(title=t,url='https://example.org/'+str(i),published='2026-12-07 19:00 UTC',retrievedAt='2026-12-07T20:00:00Z',source='Fixture') for i,t in enumerate(['Shell announces earnings','Microsoft announces earnings'])]}
        enrich(p)
        shell=next(x for x in p['news'] if x['title'].startswith('Shell'));msft=next(x for x in p['news'] if x['title'].startswith('Microsoft'))
        self.assertIn('watchlist',shell['categories']);self.assertNotIn('watchlist',msft['categories']);self.assertTrue(msft['briefingEligible'])
    def test_fed_published_year_and_last_day_only(self):
        html='<h4>2026 FOMC Meetings</h4><div class="fomc-meeting__month">December</div><div class="fomc-meeting__date">8-9*</div>'
        rows=parse_fed(html,NOW.date());self.assertEqual(rows[0]['date'],'2026-12-09');self.assertEqual(rows[0]['time'],'')
        self.assertEqual(parse_fed(html.replace('2026','2025'),NOW.date()),[])
    def test_bea_explicit_date_time_subject(self):
        html='<table><th>Year 2026</th><tr><td>December 23 8:30 AM</td><td>News</td><td>GDP, Third Estimate</td></tr></table>'
        row=parse_bea(html,NOW.date())[0];self.assertEqual(row['title'],'GDP, Third Estimate');self.assertEqual(row['time'],'08:30 ET')
        self.assertFalse(parse_bea(html.replace('Year 2026','No published year'),NOW.date()))
    def test_production_verification_has_publishing_source_configuration(self):
        workflow=Path('.github/workflows/live-source-checks.yml').read_text()
        self.assertIn('FRED_API_KEY: ${{ secrets.FRED_API_KEY }}',workflow)
        self.assertIn('.terminal_cache/fred*',workflow);self.assertIn('.terminal_cache/ust_*',workflow)
        self.assertIn("'economic series': (len(payload.get('macro') or []), 60)",Path('verify_terminal3_coverage.py').read_text())
    def test_source_precision_not_blanket_tolerance(self):
        self.assertEqual(price_decimals('95.71'),2);self.assertEqual(price_decimals('95.710'),3)
        source=Path('terminal_template.html').read_text();model=source[source.index('function giltDay('):source.index('function giltTaxRate(')]
        review=source[source.index('const GILT_YIELD_REVIEW='):source.index('function giltAutoEligible(')]
        script='const D={};'+model+review+'''const b={isin:'FIXTURE',coupon:.125,maturity:'2028-01-31',asOf:'2026-12-07',askClean:95.71,askDirty:95.758837,pricePrecision:{askClean:2,askDirty:6}};
        console.log(JSON.stringify([giltAccrualMismatch(b),giltAccrualMismatch({...b,askDirty:96}),giltAccrualMismatch({...b,pricePrecision:undefined}),giltYieldReviewReason({...b,isin:'GB00BVP99566'}),giltYieldReviewReason({...b,isin:'GB00BWGDRG14'})]));'''
        r=json.loads(subprocess.check_output(['node','-e',script],text=True));self.assertEqual(r[:3],[False,True,True]);self.assertTrue(r[3]);self.assertTrue(r[4])
if __name__=='__main__':unittest.main()
