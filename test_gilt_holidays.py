"""Gilt settlement and ex-dividend dates must skip UK bank holidays."""
import json, re, subprocess, tempfile, unittest
from pathlib import Path

HTML = Path(__file__).with_name('terminal_template.html').read_text(encoding='utf-8')
HOLIDAYS = json.loads(Path(__file__).with_name('uk_bank_holidays.json').read_text())['holidays']

ROOT_JS = ("global.window={MT_DATA:null};global.document={readyState:'complete',body:{}};require(%s);"
           % json.dumps(str(Path(__file__).resolve().with_name('data_freshness.js'))))


class GiltHolidays(unittest.TestCase):
    def settle(self, quote, extra=''):
        a = HTML.index('function giltDay('); b = HTML.index('function giltValuation(', a)
        js = ("const D={generatedAt:'%s'};\n" % quote + HTML[a:b] +
              "\nconsole.log(giltCashflows({coupon:4,maturity:'2030-06-07'%s},'%s',true).settlement)" % (extra, quote))
        with tempfile.NamedTemporaryFile('w', suffix='.js') as f:
            f.write(js); f.flush()
            return subprocess.run(['node', f.name], text=True, capture_output=True, check=True).stdout.strip()

    def test_settlement(self):
        self.assertEqual(self.settle('2026-12-21'), '2026-12-24')
        self.assertEqual(self.settle('2026-12-22'), '2026-12-29')  # skips 25 and 28 Dec
        self.assertEqual(self.settle('2026-12-24'), '2026-12-31')
        self.assertEqual(self.settle('2026-12-22', ",cusip:'X'"), '2026-12-25')  # UK calendar not applied to Treasuries

    def test_calendar_matches_file(self):
        listed = json.loads(re.search(r'UK_BANK_HOLIDAYS=new Set\((\[.*?\])\)', HTML).group(1))
        self.assertEqual(listed, [d for d in HOLIDAYS if d >= '2025'])


    def test_christmas_is_not_a_late_source(self):
        js = ROOT_JS + '''
          const D={generatedAt:'2026-12-28 22:38 UTC',quotes:[{symbol:'EMIM.L',asOf:'2026-12-23 12:35 UTC'},{symbol:'^GSPC',asOf:'2026-12-28 21:36 UTC'}],
            gilts:[{asOf:'2026-12-24'}],us_treasuries:[{asOf:'2026-12-28'}],uk_rates:[{date:'2026-12-17',gilt10y:5.04},{date:'2026-12-23',gilt10y:null}],
            us_rates:[{date:'2026-12-24',DGS10:5}],news:[{published:'2026-12-28'}]};
          const r=window.MT_FRESH.summarise(D,Date.parse('2026-12-28T23:31:00Z'));console.log(JSON.stringify(r.behind))'''
        out = json.loads(subprocess.run(['node', '-e', js], text=True, capture_output=True, check=True).stdout)
        self.assertEqual([(b['name'], b['level'], b['note']) for b in out], [('UK spot curve', 'warn', '17 Dec')])

    def test_status_calendar_matches_file(self):
        text = Path(__file__).with_name('data_freshness.js').read_text()
        listed = json.loads(re.search(r'UK_BANK_HOLIDAYS=(\[.*?\]);', text).group(1))
        self.assertEqual(listed, [d for d in HOLIDAYS if d >= '2025'])


if __name__ == '__main__':
    unittest.main()
