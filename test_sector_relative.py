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

    def test_a_falling_cap_weighted_index_can_sit_below_an_equal_weight_average(self):
        # Documents the comparison the table makes: equal-weight sectors against a cap-weighted index.
        # Here the index is down ~8% while the equal-weight mean of all four stocks is only mildly down,
        # so most sectors show positive 'relative' without beating anything like-for-like.
        eq = sum(s['periods']['3M']['sectorReturnPct'] * s['sectorMembers'] for s in self.sp['sectors']) / 4
        self.assertGreater(eq, self.sp['referencePeriods']['3M'])


if __name__ == '__main__':
    unittest.main()
