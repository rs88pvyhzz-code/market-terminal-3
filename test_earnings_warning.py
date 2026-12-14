"""The optional bulk earnings calendar says plainly that it is off, and names the yfinance version."""
import pathlib, sys, types, unittest
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import market_additions as ma


class Earnings(unittest.TestCase):
    def setUp(self):
        self.saved = sys.modules.get('yfinance')
    def tearDown(self):
        if self.saved is None: sys.modules.pop('yfinance', None)
        else: sys.modules['yfinance'] = self.saved

    def test_old_yfinance_turns_the_feature_off_with_a_clear_message(self):
        fake = types.ModuleType('yfinance'); fake.__version__ = '0.2.66'      # no Calendars attribute
        sys.modules['yfinance'] = fake
        rows, warnings = ma.collect_market_earnings([], [{'symbol': 'AAA', 'name': 'A'}], today=None)
        self.assertEqual(rows, [])
        self.assertEqual(len(warnings), 1)
        self.assertIn('Optional bulk earnings calendar is off', warnings[0])
        self.assertIn('yfinance 0.2.66', warnings[0])
        self.assertIn('per-company calendars are used', warnings[0])

    def test_offline_and_untracked_runs_stay_silent(self):
        self.assertEqual(ma.collect_market_earnings([], [{'symbol': 'AAA'}], offline=True), ([], []))
        self.assertEqual(ma.collect_market_earnings([], []), ([], []))


if __name__ == '__main__':
    unittest.main()
