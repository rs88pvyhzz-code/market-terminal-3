"""FRED / US Treasury source chain: official API when keyed, public CSV, Treasury for yields,
saved stale copy last. No network: get_bytes is replaced by a recorder."""
import datetime as dt, json, os, pathlib, sys, tempfile, types, unittest
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import build_terminal as bt

OPTS = types.SimpleNamespace(years=1, offline=False, cache_hours=0, workers=1)
KEY = 'abcd1234secretkey'
THIS = dt.date.today().year
API = json.dumps({'observations': [{'date': '2026-11-25', 'value': '4.01'}, {'date': '2026-11-26', 'value': '.'},
                                   {'date': '2026-11-27', 'value': '4.05'}]}).encode()
FRED_CSV = b'observation_date,UNRATE\n2026-08-01,4.3\n2026-09-01,4.4\n'
TSY = ('Date,"1 Mo","2 Yr","10 Yr","20 Yr"\n11/28/2026,4.0,3.5,4.2,N/A\n11/27/2026,4.1,3.6,4.3,4.8\n11/26/2026,4.1,3.6,4.3,4.7\n').encode()
TSY_OLD = b'Date,"1 Yr","2 Yr","10 Yr"\n12/31/2025,3.9,3.7,4.1\n12/30/2025,3.8,3.7,4.0\n'


class Fake:
    """Stands in for get_bytes. Rules map a URL fragment to bytes or an Exception."""
    def __init__(self, rules): self.rules, self.urls = rules, []
    def __call__(self, url, key, offline=False, max_age_hours=4, stale_ok=True):
        self.urls.append(url)
        for frag, out in self.rules.items():
            if frag in url:
                if isinstance(out, Exception): raise out
                return out, False, 'downloaded'
        raise RuntimeError('no rule for ' + url)


class Chain(unittest.TestCase):
    def setUp(self):
        self.orig, self.cache, self.env = bt.get_bytes, bt.CACHE, os.environ.get('FRED_API_KEY')
        self.tmp = tempfile.TemporaryDirectory(); bt.CACHE = pathlib.Path(self.tmp.name)
        bt._TREASURY_MEMO.clear(); bt._SRC_FAILS.clear(); bt._SRC_OK.clear(); os.environ.pop('FRED_API_KEY', None)
    def tearDown(self):
        bt.get_bytes, bt.CACHE = self.orig, self.cache
        os.environ.pop('FRED_API_KEY', None)
        if self.env is not None: os.environ['FRED_API_KEY'] = self.env
        self.tmp.cleanup()

    def test_api_used_when_keyed_and_missing_values_skipped(self):
        os.environ['FRED_API_KEY'] = KEY
        bt.get_bytes = Fake({'api.stlouisfed.org': API})
        rows, cached, _ = bt.fetch_fred('DGS10', OPTS)
        self.assertEqual(rows, [{'date': '2026-11-25', 'value': 4.01}, {'date': '2026-11-27', 'value': 4.05}])
        self.assertFalse(any('fredgraph' in u for u in bt.get_bytes.urls))

    def test_csv_used_without_key_and_key_never_requested(self):
        bt.get_bytes = Fake({'fredgraph.csv': FRED_CSV})
        rows, _, _ = bt.fetch_fred('UNRATE', OPTS)
        self.assertEqual([r['value'] for r in rows], [4.3, 4.4])
        self.assertFalse(any('api_key' in u or 'api.stlouisfed' in u for u in bt.get_bytes.urls))

    def test_api_failure_falls_to_csv_and_error_text_hides_key(self):
        os.environ['FRED_API_KEY'] = KEY
        bt.get_bytes = Fake({'api.stlouisfed.org': RuntimeError('boom ' + KEY), 'fredgraph.csv': RuntimeError('timed out')})
        with self.assertRaises(RuntimeError) as cm: bt.fetch_fred('UNRATE', OPTS)   # no Treasury series, no saved copy
        self.assertNotIn(KEY, str(cm.exception))
        self.assertIn('FRED API', str(cm.exception)); self.assertIn('FRED CSV', str(cm.exception))

    def test_treasury_backup_for_yields(self):
        bt.get_bytes = Fake({'fredgraph.csv': RuntimeError('timed out'),
                             'daily-treasury-rates.csv/%d/' % THIS: TSY, 'daily-treasury-rates.csv/%d/' % (THIS - 1): TSY_OLD,
                             'daily-treasury-rates.csv/%d/' % (THIS - 2): TSY_OLD})
        rows, cached, msg = bt.fetch_fred('DGS10', OPTS)
        self.assertEqual({r['date']: r['value'] for r in rows}, {'2025-12-30': 4.0, '2025-12-31': 4.1, '2026-11-26': 4.3, '2026-11-27': 4.3, '2026-11-28': 4.2})
        self.assertIn('Treasury', msg)
        y20 = bt.fetch_fred('DGS20', OPTS)[0]      # N/A on 28 Nov must be dropped, not turned into zero
        self.assertEqual([r['date'] for r in y20], ['2026-11-26', '2026-11-27'])
        self.assertEqual(sorted(r['date'] for r in bt.fetch_fred('DGS1', OPTS)[0]), ['2025-12-30', '2025-12-31'])

    def test_saved_copy_is_last_resort_and_marked_stale(self):
        (bt.CACHE / ('fred_UNRATE_y1.bin')).write_bytes(FRED_CSV)
        bt.get_bytes = Fake({'fredgraph.csv': RuntimeError('timed out')})
        rows, cached, msg = bt.fetch_fred('UNRATE', OPTS)
        self.assertTrue(cached); self.assertTrue(msg.startswith('stale cache after fetch failed'))
        self.assertEqual(len(rows), 2)

    def test_stale_copy_never_beats_a_fresh_source(self):
        (bt.CACHE / 'fred_DGS10_y1.bin').write_bytes(b'observation_date,DGS10\n2020-01-02,1.0\n2020-01-03,1.1\n')
        bt.get_bytes = Fake({'fredgraph.csv': b'observation_date,DGS10\n2026-11-27,4.3\n2026-11-28,4.2\n'})
        rows, cached, msg = bt.fetch_fred('DGS10', OPTS)
        self.assertEqual(rows[-1]['value'], 4.2); self.assertEqual(msg, 'downloaded')

    def test_get_bytes_strict_mode_refuses_stale(self):
        f = bt.CACHE / 'x.bin'; f.write_bytes(b'0123456789ABC')
        bt.time.sleep = lambda s: None
        real = bt.get_bytes if bt.get_bytes is not Fake else None
        bt.get_bytes = self.orig
        with self.assertRaises(RuntimeError): bt.get_bytes('http://127.0.0.1:9/none', 'x', False, 0, stale_ok=False)
        self.assertTrue(bt.get_bytes('http://127.0.0.1:9/none', 'x', False, 0)[2].startswith('stale cache'))

    def test_dead_sources_are_skipped_after_three_failures(self):
        os.environ['FRED_API_KEY'] = KEY
        bt.get_bytes = Fake({'api.stlouisfed.org': RuntimeError('timed out'), 'fredgraph.csv': RuntimeError('timed out'),
                             'daily-treasury-rates': RuntimeError('timed out')})
        for code in ('UNRATE', 'PAYEMS', 'CPIAUCSL', 'M2SL', 'FEDFUNDS', 'GDPC1'):
            with self.assertRaises(RuntimeError): bt.fetch_fred(code, OPTS)
        api = sum('api.stlouisfed' in u for u in bt.get_bytes.urls); csv_ = sum('fredgraph' in u for u in bt.get_bytes.urls)
        self.assertEqual((api, csv_), (3, 3))     # tried 3 times each, then skipped for the other 3 series

    def test_a_source_that_has_worked_is_never_skipped(self):
        bt.get_bytes = Fake({'fredgraph.csv': FRED_CSV}); bt.fetch_fred('UNRATE', OPTS)
        bt.get_bytes = Fake({'fredgraph.csv': RuntimeError('blip')})
        for _ in range(5):
            with self.assertRaises(RuntimeError): bt.fetch_fred('UNRATE', OPTS)
        self.assertEqual(len(bt.get_bytes.urls), 5)

    def test_failed_treasury_download_is_not_repeated_per_series(self):
        bt.get_bytes = Fake({'fredgraph.csv': RuntimeError('x'), 'daily-treasury-rates': RuntimeError('x')})
        for code in ('DGS1', 'DGS2', 'DGS3', 'DGS5', 'DGS7', 'DGS10'):
            with self.assertRaises(RuntimeError): bt.fetch_fred(code, OPTS)
        self.assertEqual(sum('daily-treasury' in u for u in bt.get_bytes.urls), 1)


if __name__ == '__main__':
    unittest.main()
