"""Sector relative performance: index move is one benchmark figure per period (so it repeats on every row),
sector move is the equal-weight mean of its stocks' returns, and relative = sector - index, in percentage points."""
import datetime as dt, gzip, json, pathlib, sys, tempfile, unittest
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import market_analytics as ma

END = dt.date(2026, 12, 11)
DAYS = [END - dt.timedelta(days=k) for k in range(130, -1, -1) if (END - dt.timedelta(days=k)).weekday() < 5]


def series(start, end):
    n = len(DAYS) - 1
    return [(d.isoformat(), round(start + (end - start) * i / n, 6)) for i, d in enumerate(DAYS)]


class SectorMaths(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        stocks = {'AAA': ('Tech', 100, 80), 'BBB': ('Tech', 50, 40), 'CCC': ('Health', 20, 30), 'DDD': ('Health', 10, 12)}
        records = {s: {'points': [{'date': d, 'close': c} for d, c in series(a, b)]} for s, (_, a, b) in stocks.items()}
        tmp = pathlib.Path(tempfile.mkdtemp()) / 'hist.json.gz'
        tmp.write_bytes(gzip.compress(json.dumps({'records': records}).encode()))
        index = [{'symbol': '^GSPC', 'date': d, 'close': c} for d, c in series(1000, 920)]
        movers = [{'id': 'SP500', 'name': 'S&P 500', 'date': END.isoformat(), 'members': 4,
                   'constituents': [{'symbol': s, 'current': True, 'date': END.isoformat(), 'changePct': 0.1} for s in stocks]}]
        fundamentals = [{'symbol': s, 'sector': v[0]} for s, v in stocks.items()]
        out = ma.build(movers, fundamentals, index, tmp, today=END.isoformat())
        cls.sp = out['sectorPerformance'][0]
        cls.stocks = stocks

    def test_index_move_is_the_same_benchmark_figure_on_every_row(self):
        idx = {s['sector']: s['periods']['3M']['indexReturnPct'] for s in self.sp['sectors']}
        self.assertEqual(len(set(idx.values())), 1)
        self.assertEqual(list(idx.values())[0], self.sp['referencePeriods']['3M'])

    def test_index_move_matches_the_benchmark_price_return(self):
        pts = series(1000, 920)
        want = 100 * (pts[-1][1] / [c for d, c in pts if d <= (END - dt.timedelta(days=90)).isoformat()][-1] - 1)
        self.assertAlmostEqual(self.sp['referencePeriods']['3M'], want, places=2)

    def test_relative_is_sector_minus_index_in_points(self):
        for s in self.sp['sectors']:
            p = s['periods']['3M']
            self.assertAlmostEqual(p['relativePp'], p['sectorReturnPct'] - p['indexReturnPct'], places=2)

    def test_sector_move_is_the_equal_weight_mean_of_its_stocks(self):
        def ret(sym):
            pts = series(*self.stocks[sym][1:]); base = [c for d, c in pts if d <= (END - dt.timedelta(days=90)).isoformat()][-1]
            return 100 * (pts[-1][1] / base - 1)
        for s in self.sp['sectors']:
            members = [k for k, v in self.stocks.items() if v[0] == s['sector']]
            want = sum(ret(m) for m in members) / len(members)
            self.assertAlmostEqual(s['periods']['3M']['sectorReturnPct'], want, places=2)
            self.assertEqual(s['periods']['3M']['covered'], len(members))

    def _ret(self, sym):
        pts = series(*self.stocks[sym][1:]); base = [c for d, c in pts if d <= (END - dt.timedelta(days=90)).isoformat()][-1]
        return 100 * (pts[-1][1] / base - 1)

    def test_equal_weight_benchmark_is_the_mean_of_all_the_stocks_in_the_table(self):
        want = sum(self._ret(s) for s in self.stocks) / len(self.stocks)
        self.assertAlmostEqual(self.sp['equalWeightPeriods']['3M']['returnPct'], want, places=2)
        self.assertEqual(self.sp['equalWeightPeriods']['3M']['stocks'], 4)
        for s in self.sp['sectors']:
            self.assertEqual(s['periods']['3M']['equalWeightReturnPct'], self.sp['equalWeightPeriods']['3M']['returnPct'])

    def test_relative_to_equal_weight_is_sector_minus_the_same_stocks(self):
        for s in self.sp['sectors']:
            p = s['periods']['3M']
            self.assertAlmostEqual(p['relativeToEqualWeightPp'], p['sectorReturnPct'] - p['equalWeightReturnPct'], places=2)

    def test_like_for_like_comparison_nets_to_zero_across_the_stocks(self):
        # The point of the benchmark: stock-count-weighted relative figures cancel exactly.
        total = sum(s['periods']['3M']['relativeToEqualWeightPp'] * s['periods']['3M']['covered'] for s in self.sp['sectors'])
        self.assertAlmostEqual(total, 0, places=2)

    def test_index_can_differ_widely_from_the_equal_weight_average(self):
        # Documents why the old table misled: equal-weight sectors judged only against a cap-weighted index.
        self.assertGreater(self.sp['equalWeightPeriods']['3M']['returnPct'], self.sp['referencePeriods']['3M'] + 5)

    def test_history_rows_carry_the_equal_weight_line_starting_at_100(self):
        for s in self.sp['sectors']:
            rows = s['history']
            self.assertTrue(rows and all('equalWeight' in r for r in rows))
            self.assertAlmostEqual(rows[0]['equalWeight'], 100, places=3)
        self.assertEqual(len({tuple(r['equalWeight'] for r in s['history']) for s in self.sp['sectors']}), 1)  # one market-wide line

if __name__ == '__main__':
    unittest.main()
