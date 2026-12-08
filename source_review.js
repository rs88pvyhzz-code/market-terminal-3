// Source eligibility only. Existing risk/return formulas and raw series are unchanged.
function sourceReviewOverlaps(record,from,to){
 return (record?.sourceReconciliation||[]).some(e=>from&&to&&from<=e.to&&to>=e.from);
}
const reviewedWatchTechnical=watchTechnical;
watchTechnical=function(w,range='1Y'){
 const r=reviewedWatchTechnical(w,range),q=watchQuoteMap.get(w.symbol);
 if(sourceReviewOverlaps(q,r.from,r.to)){
  for(const key of ['volatility','beta','corr','drawdown','periodMove'])r[key]=null;
  r.sourceReview=true;r.benchError='Selected period crosses an unresolved source-price discontinuity; risk/return figures withheld.';
 }
 return r;
};
const reviewedWatchPriceRisk=watchPriceRisk;
watchPriceRisk=function(symbol){
 const r=reviewedWatchPriceRisk(symbol),q=watchQuoteMap.get(symbol),pts=watchHistoryMap.get(symbol)||[],end=pts.at(-1)?.[0];
 if(end&&sourceReviewOverlaps(q,startOf(end,'1Y'),end)){r.volatility=null;r.maxDrawdown=null;}
 if(end&&sourceReviewOverlaps(q,startOf(end,'3Y'),end))r.threeYear=null;
 return r;
};
const reviewedEtfRisk=etfRisk;
etfRisk=function(f){
 const r=reviewedEtfRisk(f),rows=etfRows(f,'MAX',etfState.basis),end=rows.at(-1)?.date;
 if(end&&sourceReviewOverlaps(f,startOf(end,'1Y'),end))r.volatility=null;
 const period=etfRows(f,etfState.range,etfState.basis);
 if(sourceReviewOverlaps(f,period[0]?.date,period.at(-1)?.date))r.drawdown=null;
 return r;
};
// Retain calculations, but do not present an unverified period as a usable return.
const reviewedEtfPerformance=etfPerformance;
etfPerformance=function(f,range='1Y',basis=etfState.basis){
 const rows=etfRows(f,range,basis);
 return sourceReviewOverlaps(f,rows[0]?.date,rows.at(-1)?.date)?null:reviewedEtfPerformance(f,range,basis);
};
const reviewedEtfDrawChart=etfDrawChart;
etfDrawChart=function(){
 reviewedEtfDrawChart();const f=ETF_BY_SYMBOL.get(etfState.selected),rows=f?etfRows(f,etfState.range,etfState.basis):[],note=$('etf-chart-note');
 if(!note)return;
 const review=sourceReviewOverlaps(f,rows[0]?.date,rows.at(-1)?.date);
 note.classList.toggle('data-warning',review);
 if(review)note.append(document.createTextNode(' Source review: this period crosses a disputed provider observation. The curve remains an unverified provider series; it is not validated fund performance.'));
};
function sourceReviewEvidence(host,f){
 if(!host||!f?.officialNav)return;
 const nav=f.officialNav,box=el('section');box.id='etf-official-nav';
 box.append(el('h4','','OFFICIAL NAV CROSS-CHECK'));
 const a=el('a','','DWS / Xtrackers · '+nav.isin);a.href=nav.sourceUrl;a.target='_blank';a.rel='noopener noreferrer';box.append(a);
 box.append(el('p','note',(nav.recovered?'RECOVERED · ':'')+'NAV as of '+nav.asOf+' · retrieved '+nav.retrievedAt+' · '+nav.basis+(nav.benchmark?' · Issuer benchmark: '+nav.benchmark:'')));
 const table=el('table','watch'),head=el('thead'),tr=el('tr');
 for(const label of ['Period','London price move','USD NAV move','GBP NAV move'])tr.append(el('th',label==='Period'?'':'n',label));
 head.append(tr);table.append(head);const body=el('tbody');
 for(const e of f.sourceReconciliation||[]){const row=el('tr');
  [e.from+' → '+e.to,etfPct(e.priceChangePct),etfPct(e.navChangePct),e.navGbpChangePct==null?'FX unavailable':etfPct(e.navGbpChangePct)].forEach((v,i)=>row.append(el('td',i?'n':'',v)));body.append(row);
 }
 if(!body.children.length){const row=el('tr'),cell=el('td','','Latest NAV: '+etfText(nav.points.at(-1)?.[1])+' USD · '+nav.asOf);cell.colSpan=4;row.append(cell);body.append(row);}
 table.append(body);box.append(table);
 for(const e of f.sourceReconciliation||[])if(e.unitEvidence)box.append(el('p','note',e.unitEvidence));
 box.append(el('p','note','NAV and exchange closing prices differ. No split, replacement price or FX rate is assumed. Raw London history is retained; affected period measures require review.'));
 host.append(box);
}
const reviewedIssuerEvidence=renderEtfIssuerVerified;
renderEtfIssuerVerified=function(){
 reviewedIssuerEvidence();const f=ETF_BY_SYMBOL.get(etfState.selected),host=$('etf-issuer-snapshot');if(!host||!f)return;
 const info=host.querySelector(':scope > p.note');
 if(info)info.textContent=(f.snapshotIssuer||'Issuer evidence')+' · snapshot '+(f.snapshotCapturedAt||'not recorded')+' · Fund AUM '+(f.fundSize?etfFundSize(f):'unavailable')+' · AUM reporting date '+(f.fundSizeAsOf||'unconfirmed');
 sourceReviewEvidence(host,f);
};
const reviewedEtfDetails=etfDetails;
etfDetails=function(){
 reviewedEtfDetails();const f=ETF_BY_SYMBOL.get(etfState.selected);if(!f)return;

 if(f.sourceReconciliation?.length){const n=$('etf-selected-coverage');n.hidden=false;n.textContent='Source history requires review. Measures crossing the disputed dates are withheld; '+(f.officialNav?'official NAV evidence is shown below.':'issuer NAV cross-check is currently unavailable.');}
 const reference=f.reference||'',note=reference==='^N225'&&!/nikkei\s*225/i.test(f.benchmark)?'Catalogue reference: Nikkei 225 is a broad Japan price-index proxy; this fund tracks '+(f.officialNav?.benchmark||f.benchmark)+'.':reference?'Catalogue reference '+reference+' is indicative; exact index/return variant is not verified.':'';
 let row=$('etf-reference-identity');if(!row){row=el('p','note');row.id='etf-reference-identity';$('etf-selected-meta').after(row);}row.textContent=note;row.hidden=!note;
};
const reviewedRenderWatchlistRisk=renderWatchlistRisk;
renderWatchlistRisk=function(w,q){
 reviewedRenderWatchlistRisk(w,q);
 const fund=ETF_BY_SYMBOL.get(w.symbol);
 if(fund?.benchmark){const n=$('watchlist-risk-period');n.append(document.createTextNode(' · Fund benchmark: '+fund.benchmark+'; reference is a comparison proxy'));
 }
 if(q?.sourceReconciliation?.length){const n=$('watchlist-anomaly');n.hidden=false;n.textContent='Source history requires review · '+q.sourceReconciliation.map(e=>e.from+' to '+e.to+': London '+etfPct(e.priceChangePct)+'; official USD NAV '+etfPct(e.navChangePct)).join(' · ')+'. Affected period measures are withheld.';if(q.sourceReconciliation[0].sourceUrl){const a=el('a','',' DWS evidence');a.href=q.sourceReconciliation[0].sourceUrl;a.target='_blank';a.rel='noopener noreferrer';n.append(a);}}
};
