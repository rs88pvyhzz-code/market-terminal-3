"""Gilt settlement and ex-dividend dates must skip UK bank holidays."""
import json, re, subprocess, tempfile, unittest
from pathlib import Path

HTML = Path(__file__).with_name('terminal_template.html').read_text(encoding='utf-8')
HOLIDAYS = json.loads(Path(__file__).with_name('uk_bank_holidays.json').read_text())['holidays']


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


if __name__ == '__main__':
    unittest.main()
