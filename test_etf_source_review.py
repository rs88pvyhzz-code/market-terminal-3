"""Source eligibility, exact identity, units and cache recovery (synthetic fixtures)."""
import datetime as dt
import json
import pathlib
import subprocess
import tempfile
import types
import unittest
import etf_source_review as review

ROOT=pathlib.Path(__file__).parent


def fixture():
    # Deliberately synthetic values: never used as live records.
    def stamp(d):return int(dt.datetime.fromisoformat(d).replace(tzinfo=dt.timezone.utc).timestamp()*1000)
    return {'identifier':'LU0274209740'}, {'asOfDate':'24/10/2025',
        'seriesConfiguration':[{'chartType':'Nav','identifier':'NAV (USD)'}],
        'values':[[stamp('2025-10-23'),[[100,100,0]]],[stamp('2025-10-24'),[[101,101,0]]]]}


class SourceReview(unittest.TestCase):
    def test_identity_currency_dates_and_no_imputation(self):
        settings,chart=fixture();nav=review.parse_nav(settings,chart,'LU0274209740')
        self.assertEqual(nav['points'],[['2025-10-23',100],['2025-10-24',101]])
        with self.assertRaises(ValueError):review.parse_nav({'identifier':'wrong'},chart,'LU0274209740')
        chart['seriesConfiguration'][0]['identifier']='NAV (JPY)'
        with self.assertRaises(ValueError):review.parse_nav(settings,chart,'LU0274209740')

    def test_missing_nav_retains_the_unresolved_period(self):
        event={'from':'2025-10-23','to':'2025-10-24','priceChangePct':33}
        r=review.reconciliation({'priceAnomalies':[event]},None,[])
        self.assertEqual(r[0]['from'],event['from'])
        self.assertNotIn('navChangePct',r[0])

    def test_fx_and_currency_contamination_evidence(self):
        settings,chart=fixture();nav=review.parse_nav(settings,chart,'LU0274209740')
        nav.update(sourceUrl='https://example.org/issuer',retrievedAt='2025-10-25',recovered=False)
        event={'from':'2025-10-23','to':'2025-10-24','priceFrom':7500,'priceTo':10100,'priceChangePct':100*(10100/7500-1)}
        quote={'currency':'GBp','priceAnomalies':[event]}
        r=review.reconciliation(quote,nav,[{'symbol':'GBPUSD=X','date':'2025-10-23','close':None}])[0]
        self.assertNotIn('navGbpChangePct',r);self.assertIn('unitEvidence',r)
        fx=[{'date':'2025-10-23','symbol':'GBPUSD=X','close':1.3},{'date':'2025-10-24','symbol':'GBPUSD=X','close':1.31}]
        r=review.reconciliation(quote,nav,fx)[0]
        self.assertAlmostEqual(r['navGbpChangePct'],100*((101/1.31)/(100/1.3)-1))
        self.assertEqual(quote['priceAnomalies'][0]['priceTo'],10100)

    def test_failed_fetch_retains_verified_date_and_flags_recovery(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=pathlib.Path(tmp);(root/'.terminal_sources').mkdir()
            settings,chart=fixture();record=review.parse_nav(settings,chart,'LU0274209740')
            record.update(retrievedAt='2025-10-25T12:00:00Z',sourceUrl='https://example.org/issuer')
            p=root/'.terminal_sources/issuer-nav-LU0274209740.json';p.write_text(json.dumps(record))
            def fail(*a):raise ValueError('HTTP 403')
            result,warnings=review.collect(types.SimpleNamespace(ROOT=root,get_bytes=fail),types.SimpleNamespace(offline=False,cache_hours=0),['XMJP.L'])
            self.assertTrue(warnings);self.assertTrue(result['XMJP.L']['recovered'])
            self.assertEqual(result['XMJP.L']['retrievedAt'],record['retrievedAt'])
            self.assertEqual(json.loads(p.read_text()),record)

    def test_js_period_guard_and_currency_conversion(self):
        js=(ROOT/'source_review.js').read_text().split('const reviewedWatchTechnical=')[0]
        template=(ROOT/'terminal_template.html').read_text()
        convert=template[template.index('function priceToGBP('):template.index('function comparisonPoints(')]
        subprocess.run(['node','-e',js+convert+'''
const assert=require('assert/strict');
const r={sourceReconciliation:[{from:'2025-10-23',to:'2025-10-24'}]};
assert(sourceReviewOverlaps(r,'2023-12-07','2026-12-07'));
assert(!sourceReviewOverlaps(r,'2025-12-07','2026-12-07'));
assert(!sourceReviewOverlaps({},'2020-01-01','2026-12-07'));
function historicalFx(s,d){return d==='2026-12-07'?({'GBPUSD=X':1.3,'GBPEUR=X':1.2}[s]||null):null;}
assert.equal(priceToGBP(100,'GBp','2026-12-07'),1);
assert.equal(priceToGBP(100,'GBX','2026-12-07'),1);
assert.equal(priceToGBP(100,'GBP','2026-12-07'),100);
assert.equal(priceToGBP(130,'USD','2026-12-07'),100);
assert.equal(priceToGBP(130,'USD','2020-01-01'),null);
assert.equal(priceToGBP(130,'UNKNOWN','2026-12-07'),null);
'''],check=True)

if __name__=='__main__':unittest.main()
