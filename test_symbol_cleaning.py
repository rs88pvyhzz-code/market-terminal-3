"""Index constituent tickers from Wikipedia become the symbols Yahoo Finance knows."""
import pathlib, sys, unittest
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import market_movers as m


class Symbols(unittest.TestCase):
    def test_london_class_shares_use_a_hyphen(self):
        self.assertEqual(m.clean_symbol('BT.A', '.L'), 'BT-A.L')   # Yahoo returned 404 for BT.A.L, leaving FTSE 100 at 99/100

    def test_london_trailing_dot_is_dropped(self):
        self.assertEqual([m.clean_symbol(x, '.L') for x in ('BP.', 'RR.', 'AAF', 'III')], ['BP.L', 'RR.L', 'AAF.L', 'III.L'])

    def test_us_class_shares_still_use_a_hyphen(self):
        self.assertEqual([m.clean_symbol(x, '') for x in ('BRK.B', 'BF.B', 'AAPL')], ['BRK-B', 'BF-B', 'AAPL'])

    def test_wikipedia_footnotes_and_junk_are_ignored(self):
        self.assertEqual(m.clean_symbol('SHEL[1]', '.L'), 'SHEL.L')
        self.assertIsNone(m.clean_symbol('', '.L'))


if __name__ == '__main__':
    unittest.main()
