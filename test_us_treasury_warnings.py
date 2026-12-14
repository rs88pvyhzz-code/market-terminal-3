"""US Treasury bond prices: the dead backup host is not tried and a FiscalData failure is one clear warning."""
import pathlib, sys, types, unittest, urllib.error
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import us_treasury_market as ut


def http404(url='http://x/'):
    return urllib.error.HTTPError(url, 404, 'Not Found', {}, None)


class Warnings(unittest.TestCase):
    def setUp(self):
        self.orig = (ut.api_get, ut.fetch_dated, ut.prior_file, ut.time.sleep)
        self.api_urls, self.cache_urls = [], []
        def api_get(url, tries=3, timeout=60):
            self.api_urls.append(url); raise http404(url)
        def get_bytes(url, key, offline=False, max_age_hours=4, **kw):
            self.cache_urls.append(url); raise http404(url)
        ut.api_get, ut.time.sleep = api_get, lambda s: None
        ut.fetch_dated = lambda d, today: (_ for _ in ()).throw(ValueError('No recent valid Treasury security quotations'))
        ut.prior_file = lambda *a, **k: None
        self.core = types.SimpleNamespace(get_bytes=get_bytes)
        self.opts = types.SimpleNamespace(offline=False, cache_hours=0)
    def tearDown(self):
        ut.api_get, ut.fetch_dated, ut.prior_file, ut.time.sleep = self.orig

    def test_dead_backup_host_is_never_contacted(self):
        ut.collect(self.core, self.opts)
        self.assertFalse(any('transparency.treasury.gov' in u for u in self.api_urls + self.cache_urls))
        self.assertTrue(self.api_urls and all(u.startswith(ut.BASE) for u in self.api_urls))

    def test_fiscaldata_failure_is_one_warning_not_four(self):
        _, _, warnings, _ = ut.collect(self.core, self.opts)
        fiscal = [w for w in warnings if 'FiscalData' in w]
        self.assertEqual(len(fiscal), 1, fiscal)
        self.assertIn('FiscalData API unavailable (HTTP Error 404', fiscal[0])
        self.assertIn('TreasuryDirect', fiscal[0])

    def test_the_fallback_chain_and_final_message_are_unchanged(self):
        _, _, warnings, _ = ut.collect(self.core, self.opts)
        self.assertTrue(any('current-price HTML' in w for w in warnings))
        self.assertTrue(any('TreasuryDirect 20' in w for w in warnings))      # per-day attempts, dated
        self.assertIn('US Treasury security prices unavailable; official benchmark yield charts remain available', warnings)

    def test_offline_builds_add_no_api_warning(self):
        _, _, warnings, _ = ut.collect(self.core, types.SimpleNamespace(offline=True, cache_hours=0))
        self.assertFalse([w for w in warnings if 'FiscalData' in w])


if __name__ == '__main__':
    unittest.main()
