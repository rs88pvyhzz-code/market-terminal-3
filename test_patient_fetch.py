"""get_bytes: normal behaviour unchanged; patient mode (used for the ECB, which returns brief 503s)
retries 5 times with growing waits, only for errors that can clear, and falls back to a saved copy."""
import io, pathlib, sys, tempfile, unittest, urllib.error
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import build_terminal as bt


class Resp(io.BytesIO):
    def __enter__(self): return self
    def __exit__(self, *a): return False


def err(code): return urllib.error.HTTPError('http://x/', code, 'err', {}, None)


class Patient(unittest.TestCase):
    def setUp(self):
        self.orig = (bt.urllib.request.urlopen, bt.time.sleep, bt.CACHE)
        self.tmp = tempfile.TemporaryDirectory(); bt.CACHE = pathlib.Path(self.tmp.name)
        self.calls = 0; self.sleeps = []; bt.time.sleep = self.sleeps.append
    def tearDown(self):
        bt.urllib.request.urlopen, bt.time.sleep, bt.CACHE = self.orig; self.tmp.cleanup()
    def script(self, outcomes):
        seq = list(outcomes)
        def fake(req, timeout=0):
            self.calls += 1
            o = seq.pop(0) if seq else seq_last[0]
            if isinstance(o, Exception): raise o
            return Resp(o)
        seq_last = [outcomes[-1]]
        bt.urllib.request.urlopen = fake

    def test_patient_recovers_from_brief_503s(self):
        self.script([err(503), err(503), err(503), b'date,value\n2026-12-08,2.1\n'])
        raw, cached, msg = bt.get_bytes('http://x/a', 'a', patient=True)
        self.assertEqual((cached, msg, self.calls), (False, 'downloaded', 4))
        self.assertEqual(self.sleeps, [2, 4, 8])

    def test_patient_gives_up_after_five_attempts(self):
        self.script([err(503)])
        with self.assertRaises(RuntimeError): bt.get_bytes('http://x/b', 'b', patient=True)
        self.assertEqual(self.calls, 5); self.assertEqual(self.sleeps, [2, 4, 8, 12])

    def test_patient_does_not_retry_a_404(self):
        self.script([err(404)])
        with self.assertRaises(RuntimeError): bt.get_bytes('http://x/c', 'c', patient=True)
        self.assertEqual(self.calls, 1); self.assertEqual(self.sleeps, [])

    def test_timeouts_are_retried(self):
        self.script([TimeoutError('timed out'), b'0123456789 ok'])
        self.assertEqual(bt.get_bytes('http://x/d', 'd', patient=True)[2], 'downloaded'); self.assertEqual(self.calls, 2)

    def test_normal_mode_is_unchanged(self):
        self.script([err(503)])
        with self.assertRaises(RuntimeError): bt.get_bytes('http://x/e', 'e')
        self.assertEqual(self.calls, 3); self.assertEqual(self.sleeps, [0.6, 1.2])

    def test_saved_copy_used_when_every_attempt_fails(self):
        (bt.CACHE / 'f.bin').write_bytes(b'date,value\n2026-12-07,2.0\n')
        self.script([err(503)])
        raw, cached, msg = bt.get_bytes('http://x/f', 'f', max_age_hours=0, patient=True)  # production runs with --cache-hours 0
        self.assertTrue(cached); self.assertTrue(msg.startswith('stale cache after fetch failed'))
        self.assertEqual(self.calls, 5)


GOOD = b'{"chart":{"result":[{"indicators":{"quote":[{"close":[1.0,2.0,3.0]}]}}]}}'
THIN = b'{"chart":{"result":[{"indicators":{"quote":[{"close":[null,1.0]}]}}]}}'


class Validated(Patient):
    def setUp(self):
        super().setUp(); self.left = list(bt._PATIENT_LEFT); bt._PATIENT_LEFT[0] = 240.0
    def tearDown(self):
        bt._PATIENT_LEFT[:] = self.left; super().tearDown()

    def test_chart_validator(self):
        self.assertTrue(bt._chart_has_closes(GOOD))
        self.assertFalse(bt._chart_has_closes(THIN))
        self.assertFalse(bt._chart_has_closes(b'not json'))
        self.assertFalse(bt._chart_has_closes(b'{"chart":{"result":null}}'))

    def test_thin_then_good_is_retried_and_saved(self):
        self.script([THIN, THIN, GOOD])
        raw, cached, msg = bt.get_bytes('http://x/a', 'a', patient=True, validate=bt._chart_has_closes, invalid_message='thin')
        self.assertEqual((raw, msg, self.calls), (GOOD, 'downloaded', 3))
        self.assertEqual((bt.CACHE / 'a.bin').read_bytes(), GOOD)

    def test_thin_never_overwrites_good_copy_and_stale_is_served(self):
        f = bt.CACHE / 'a.bin'; f.write_bytes(GOOD)
        import os; os.utime(f, (1, 1))   # old, so a download is attempted
        self.script([THIN])
        raw, cached, msg = bt.get_bytes('http://x/a', 'a', patient=True, validate=bt._chart_has_closes, invalid_message='thin')
        self.assertEqual((raw, cached), (GOOD, True)); self.assertIn('stale cache', msg)
        self.assertEqual(f.read_bytes(), GOOD)

    def test_thin_saved_copy_is_never_served(self):
        f = bt.CACHE / 'a.bin'; f.write_bytes(THIN)
        self.script([THIN])
        with self.assertRaises(RuntimeError) as c:
            bt.get_bytes('http://x/a', 'a', patient=True, validate=bt._chart_has_closes, invalid_message='thin')
        self.assertEqual(str(c.exception), 'thin')

    def test_fresh_but_thin_cache_is_refetched(self):
        (bt.CACHE / 'a.bin').write_bytes(THIN)
        self.script([GOOD])
        raw, cached, msg = bt.get_bytes('http://x/a', 'a', validate=bt._chart_has_closes)
        self.assertEqual((raw, msg), (GOOD, 'downloaded'))

    def test_patience_budget_stops_retries(self):
        bt._PATIENT_LEFT[0] = 3.0
        self.script([err(503)])
        with self.assertRaises(RuntimeError): bt.get_bytes('http://x/a', 'a', patient=True)
        self.assertEqual(self.calls, 2)   # first wait (2 s) allowed, second (4 s) exceeds the budget

    def test_etf_options_are_patient_with_own_cache(self):
        import etf_tracker, inspect
        src = inspect.getsource(etf_tracker.collect)
        self.assertIn('options.patient = True', src); self.assertIn("options.cache_prefix = 'yfetf'", src)


if __name__ == '__main__':
    unittest.main()
