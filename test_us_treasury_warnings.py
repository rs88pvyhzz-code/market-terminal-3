"""US Treasury bond prices: TreasuryDirect is the primary source and the dead FiscalData dataset is never contacted.

The fixture is the real 'Today's Prices' page captured on 15 Dec 2026 (prices for 14 Dec 2026), so the primary
path is tested on real data. Dates are pinned so the test does not age.
"""
import datetime as dt, pathlib, sys, tempfile, types, unittest, urllib.error
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import us_treasury_market as ut

FIXTURE = pathlib.Path(__file__).resolve().parent / 'tests' / 'fixtures' / 'treasurydirect_todays_prices_2026-12-14.html'
PINNED_TODAY = dt.date(2026, 12, 15)
NO_DATE_PAGE = b'<html><body><table><tr><td>Today\'s Prices</td></tr></table></body></html>'


class Treasury(unittest.TestCase):
    def setUp(self):
        self.orig = (ut.api_get, ut.fetch_dated, ut.prior_file, ut.time.sleep, ut.parse_html, ut.LATEST, ut.HISTORY)
        tmp = pathlib.Path(tempfile.mkdtemp())
        ut.LATEST, ut.HISTORY = tmp / 'latest.json', tmp / 'history.json'
        self.api_calls, self.fetched = [], []
        ut.api_get = lambda *a, **k: self.api_calls.append(a) or (_ for _ in ()).throw(AssertionError('FiscalData must not be called'))
        ut.time.sleep = lambda s: None
        ut.prior_file = lambda *a, **k: None
        real_parse = ut.parse_html
        ut.parse_html = lambda raw, today=None: real_parse(raw, PINNED_TODAY)       # pin 'today' for the date-age rule
        self.real_parse = real_parse
        self.page = FIXTURE.read_bytes()
        def get_bytes(url, key, offline=False, max_age_hours=4, **kw):
            self.fetched.append(url)
            if isinstance(self.page, Exception): raise self.page
            return self.page, False, 'downloaded'
        self.core = types.SimpleNamespace(get_bytes=get_bytes)
        self.opts = types.SimpleNamespace(offline=False, cache_hours=0)
    def tearDown(self):
        (ut.api_get, ut.fetch_dated, ut.prior_file, ut.time.sleep, ut.parse_html, ut.LATEST, ut.HISTORY) = self.orig

    def test_real_page_parses_into_a_full_quote_set(self):
        rows, day = self.real_parse(FIXTURE.read_bytes(), PINNED_TODAY)
        self.assertEqual(day, dt.date(2026, 12, 14))
        self.assertGreater(len(rows), 400)
        self.assertEqual({'Bill', 'Note', 'Bond', 'FRN', 'TIPS'} <= {r['type'] for r in rows}, True)

    def test_treasurydirect_is_the_primary_source_with_no_warnings(self):
        bonds, inline, warnings, _ = ut.collect(self.core, self.opts)
        self.assertEqual(warnings, [])
        self.assertGreater(len(bonds), 400)
        self.assertEqual({b['source'] for b in bonds}, {ut.TODAY_PAGE})
        self.assertEqual(self.fetched, [ut.TODAY_PAGE])          # one request, to TreasuryDirect only
        self.assertEqual(self.api_calls, [])                      # FiscalData never contacted
        self.assertTrue(inline and all(r['date'] == '2026-12-14' for r in inline))

    def test_a_page_without_a_quote_date_falls_back_to_dated_lookups(self):
        self.page = NO_DATE_PAGE
        rows, day = self.real_parse(FIXTURE.read_bytes(), PINNED_TODAY)
        ut.fetch_dated = lambda d, today: (rows, day)
        bonds, _, warnings, _ = ut.collect(self.core, self.opts)
        self.assertEqual(len(warnings), 1)
        self.assertIn('current-price HTML: Today prices HTML has no published quote date', warnings[0])
        self.assertEqual({b['source'] for b in bonds}, {ut.DETAIL_URL})

    def test_when_everything_fails_the_final_message_is_unchanged_and_never_mentions_fiscaldata(self):
        self.page = urllib.error.HTTPError('http://x/', 503, 'down', {}, None)
        ut.fetch_dated = lambda d, today: (_ for _ in ()).throw(ValueError('No recent valid Treasury security quotations'))
        bonds, inline, warnings, _ = ut.collect(self.core, self.opts)
        self.assertEqual((bonds, inline), ([], []))
        self.assertTrue(any('current-price HTML' in w for w in warnings))
        self.assertTrue(any('TreasuryDirect 20' in w for w in warnings))
        self.assertIn('US Treasury security prices unavailable; official benchmark yield charts remain available', warnings)
        self.assertFalse([w for w in warnings if 'FiscalData' in w])
        self.assertEqual(self.api_calls, [])

    def test_offline_builds_make_no_requests(self):
        _, _, warnings, _ = ut.collect(self.core, types.SimpleNamespace(offline=True, cache_hours=0))
        self.assertEqual((self.fetched, self.api_calls), ([], []))
        self.assertFalse([w for w in warnings if 'FiscalData' in w])


if __name__ == '__main__':
    unittest.main()
