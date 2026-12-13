"""Coverage schema and navigation contracts; financial formulas are untouched."""
import pathlib,subprocess,unittest
ROOT=pathlib.Path(__file__).parent
class AuditTests(unittest.TestCase):
 def test_coverage_uses_canonical_profit_and_preserves_gaps(self):
  js=(ROOT/'company_coverage.js').read_text().split('function renderCompanyCoverage')[0]
  subprocess.run(['node','-e',js+'''
const assert=require('assert/strict'), now=Date.parse('2026-12-12');
const annual=[2021,2022,2023,2024,2025].map(y=>({fiscalEnd:y+'-12-31',revenue:100,netProfit:0,operatingCashFlow:15}));
const c={research:{annual},intelligence:{sources:[{kind:'results',url:'https://issuer.example/results',published:'2026-10-29'}]}};
assert.equal(companyCoverageFacts(c,now).usable,5);
assert(!companyCoverageFacts(c,now).gaps.some(x=>/missing net income/.test(x)));
delete annual[0].netProfit;assert.equal(companyCoverageFacts(c,now).usable,4);
assert(companyCoverageFacts(c,now).gaps.some(x=>/missing net income/.test(x)));
annual[0].netIncome=0;assert.equal(companyCoverageFacts(c,now).usable,5);
annual[1].operatingCashFlow=null;assert.equal(companyCoverageFacts(c,now).usable,4);
assert(companyCoverageFacts(c,now).gaps.some(x=>/operating cash flow/.test(x)));
'''],check=True)
 def test_tab_reveal_has_no_ancestor_scroll(self):
  s=(ROOT/'terminal12_design.js').read_text();a=s.index('function scrollToActiveTab()');b=s.index("document.addEventListener('DOMContentLoaded'",a)
  self.assertNotIn('scrollIntoView',s[a:b]);self.assertIn('nav.scrollTo',s[a:b])
if __name__=='__main__':unittest.main()
