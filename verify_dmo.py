"""Independent DMO network/freshness audit. No fabricated prices or yields."""
import json
from pathlib import Path
from types import SimpleNamespace
import sys
import gilt_market
if '--existing' in sys.argv:
    latest=json.loads(gilt_market.LATEST.read_text());rows=latest['bonds'];warnings=[]
    existing=json.loads(Path('.terminal_sources/dmo_verification.json').read_text());fresh=existing.get('downloadedFresh',False)
else:rows,history,warnings,fresh=gilt_market.collect(None,SimpleNamespace(offline=False))
path=Path('.terminal_sources/dmo_verification.json')
d=json.loads(path.read_text()) if path.exists() else {}
print(json.dumps(d,indent=2));print('Warnings:',warnings)
print('Fresh official download:',bool(fresh),'quotation:',d.get('quotationDate'),'expected:',d.get('expectedQuotationDate'))
# A cached or stale report cannot pass this dedicated check merely because the site builds.
if not fresh or d.get('stale') or not d.get('calendarCovered'):sys.exit(1)
# Reuse the exact existing gross/net/tax-equivalent maths against current quotes.
import subprocess,tempfile
html=Path('terminal_template.html').read_text();a=html.index('function giltDay(');b=html.index('const ladderState',a)
model=html[a:b].replace("document.getElementById('mt-gilt-tax-rate')?.value",'undefined')
js="const D={generatedAt:"+json.dumps(d['quotationDate'])+"};\n"+model+'\nconst rows='+json.dumps(rows)+''';
let reconciled=0,total=0,eligible=0;const exceptions=[],reviewRestricted=[],failures=[];
for(const g of rows){if(g.indexLinked)continue;total++;
 const v=giltValuation(g,g.askClean,g.asOf,g.askDirty),n0=giltNetYield(g,g.askClean,0,g.asOf,g.askDirty),n40=giltNetYield(g,g.askClean,40,g.asOf,g.askDirty);
 const review=giltYieldReviewReason(g);
 if(review){reviewRestricted.push({isin:g.isin,reason:review});if(giltAutoEligible(g)||giltRankingValue(g,{net:1000,model:{ytm:1000}},'net')!==null)throw Error('Review exclusion failed '+g.isin);}
 else eligible++;
 if(!review&&(!v||Math.abs(n0-v.ytm)>1e-6||!(n40<=n0+1e-6)||!Number.isFinite(n40/.6)))throw Error('Yield regression '+g.isin);
 const dp=Math.max(0,(String(g.askClean).split('.')[1]||'').length),tol=dp<=2?.0051:.0005; // clean price quoted to 2 dp is only known to +-0.005, so dirty-clean is too
 const cf=giltCashflows(g,g.asOf,true);if(cf&&Math.abs(cf.accrued-(g.askDirty-g.askClean))<tol)reconciled++;else {exceptions.push({isin:g.isin,name:g.name});if(!review)failures.push({isin:g.isin,name:g.name,quoteDate:g.asOf,coupon:g.coupon,maturity:g.maturity,askClean:g.askClean,askDirty:g.askDirty,dmoAccrued:+(g.askDirty-g.askClean).toFixed(5),modelAccrued:cf?+cf.accrued.toFixed(5):null,gap:cf?+(cf.accrued-(g.askDirty-g.askClean)).toFixed(5):null,exDividend:cf?cf.exDividend:null,settlement:cf?cf.settlement:null});}
}
if(failures.length){const NL=String.fromCharCode(10);throw Error('Unrestricted accrued interest does not reconcile for '+failures.length+' gilt(s):'+NL+failures.map(f=>[f.isin,f.name,'cpn '+f.coupon,'clean '+f.askClean,'dmoAccr '+f.dmoAccrued,'model '+f.modelAccrued,'gap '+f.gap,'exDiv '+f.exDividend,'settle '+f.settlement].join(' | ')).join(NL));}
if(reconciled/total<.95)throw Error('Accrued reconciliation failed');
console.log('Current official DMO quotes: '+eligible+' unrestricted gilt gross/net/zero-tax/gross-equivalent checks pass; '+reviewRestricted.length+' review-restricted gilts excluded from automation; accrued reconciles '+reconciled+'/'+total);
console.log(JSON.stringify({conventional:total,eligibleForAutomaticSelection:eligible,reviewRestricted,accruedReconciled:reconciled,modelConventionExceptions:exceptions}));
'''
with tempfile.NamedTemporaryFile('w',suffix='.js') as f:
 f.write(js);f.flush();result=subprocess.run(['node',f.name],text=True,capture_output=True)
 if result.returncode:
  # Show why the gilt maths check failed (it was hidden before), then fail the run.
  print('GILT MATHS CHECK FAILED (node exit %d)'%result.returncode);print('\n'.join(l for l in result.stderr.splitlines() if not l.startswith('    at ')));print(result.stdout[-1000:]);sys.exit(1)
 print(result.stdout);d['yieldValidation']=json.loads(result.stdout.strip().splitlines()[-1]);path.write_text(json.dumps(d,indent=2)+'\n')
