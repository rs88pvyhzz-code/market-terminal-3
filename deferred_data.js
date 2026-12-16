/* Delivery only: the verified snapshot remains the authority for every figure. */
(function(){
 const manifest=D._deferred;if(!manifest)return;
 const pending=new Map(),failed=new Set(),done=new Set();let sequence=0,network=0,lastProgress=0,historyRevision=0;
 const baseActivate=activateWorkspace,baseHistory=loadCompanyHistory;
 const notice=document.createElement('div');notice.id='mt-data-loading';notice.setAttribute('role','status');
 notice.style.cssText='padding:8px 12px;border:1px solid #45515e;background:#151c24;color:#dbe4ed;position:fixed;bottom:env(safe-area-inset-bottom,0px);left:0;right:0;z-index:10001';notice.hidden=true;
 document.body.prepend(notice);
 const offline=document.createElement('p');offline.className='note';const download=document.createElement('a');
 download.href=manifest.snapshot.url;download.textContent='Download the complete offline snapshot';download.setAttribute('download','terminal-full.html');offline.append(download);
 document.getElementById('quality-panel')?.append(offline);
 function status(message,retry){notice.replaceChildren(document.createTextNode(message));notice.hidden=false;
  if(retry){const button=document.createElement('button');button.textContent='Retry';button.onclick=retry;notice.append(' ',button);
   const link=document.createElement('a');link.href=manifest.snapshot.url;link.textContent='Complete snapshot';notice.append(' · ',link);}}
 function get(desc){
  if(pending.has(desc.url))return pending.get(desc.url);
  const task=(async()=>{
   if(!/^data\/[a-f0-9]{64}\.json$/.test(desc.url)||desc.url!==`data/${desc.sha256}.json`)throw Error('Invalid snapshot asset');
   network++;const response=await fetch(desc.url,{cache:failed.has(desc.url)?'reload':'force-cache'});if(!response.ok)throw Error('HTTP '+response.status);
   const bytes=await response.arrayBuffer();if(bytes.byteLength!==desc.bytes)throw Error('Incomplete snapshot asset');
   if(!crypto.subtle)throw Error('Open the secure website to load verified data');
   const hash=Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',bytes)),b=>b.toString(16).padStart(2,'0')).join('');
   if(hash!==desc.sha256)throw Error('Snapshot checksum mismatch');
   return JSON.parse(new TextDecoder().decode(bytes));
  })();pending.set(desc.url,task);task.then(()=>failed.delete(desc.url),()=>{pending.delete(desc.url);failed.add(desc.url);});return task;
 }
 async function pool(entries,apply){let cursor=0;await Promise.all(Array.from({length:Math.min(4,entries.length)},async()=>{
  while(cursor<entries.length){const [symbol,desc]=entries[cursor++];if(done.has(desc.url))continue;
   const value=await get(desc);if(done.has(desc.url))continue;apply(value,symbol);done.add(desc.url);
   if(!notice.hidden&&notice.textContent.startsWith('Loading')&&Date.now()-lastProgress>200){lastProgress=Date.now();notice.textContent='Loading verified snapshot data… '+done.size+' files loaded';}}
 }));}
 function replaceRecord(array,record){if(!record)return;const index=array.findIndex(c=>c.symbol===record.symbol);if(index<0)array.push(record);else array[index]=record;}
 function entries(catalog,symbols){return [...new Set(symbols||Object.keys(catalog))].filter(s=>catalog[s]).map(s=>[s,catalog[s]]);}
 function histories(symbols){return pool(entries(manifest.history,symbols),(value,symbol)=>{
  if(value.kind!=='history'||value.symbol!==symbol||!Array.isArray(value.rows))throw Error('Invalid history asset');
  historyRevision++;
  D.history=D.history.filter(r=>r.symbol!==symbol).concat(value.rows);
  histMap.set(symbol,value.rows.map(r=>({date:r.date,v:Number(r.close),adj:r.adjClose==null?null:Number(r.adjClose)})).sort((a,b)=>a.date.localeCompare(b.date)));
 });}
 function companies(symbols){return pool(entries(manifest.companies,symbols),(value,symbol)=>{
  if(value.kind!=='company'||value.symbol!==symbol||!Array.isArray(value.history))throw Error('Invalid research asset');
  if(value.company){replaceRecord(D.companies,value.company);companyMap.set(symbol,value.company);}
  if(value.profile){replaceRecord(D.companyProfiles,value.profile);profileMap.set(symbol,value.profile);if(!value.company)companyMap.delete(symbol);}
  D.company_history=D.company_history.filter(r=>r.symbol!==symbol).concat(value.history);
  companyHistory.set(symbol,value.history.map(r=>({date:r.date,v:Number(r.close)})).sort((a,b)=>a.date.localeCompare(b.date)));
 });}
 async function etfs(){if(!manifest.etfHistory||done.has(manifest.etfHistory.url))return;const value=await get(manifest.etfHistory);
  if(done.has(manifest.etfHistory.url))return;
  if(value.kind!=='etfHistory'||!Array.isArray(value.rows))throw Error('Invalid ETF history asset');
  ETF_DATA.history=value.rows;ETF_HISTORY.clear();value.rows.forEach(row=>ETF_HISTORY.set(row.symbol,row.points||[]));done.add(manifest.etfHistory.url);
 }
 const fxSymbols=Object.keys(manifest.history).filter(s=>s.endsWith('=X'));
 function required(key,symbol){
  if(key==='quality')return {history:null,companies:null,etfs:true};
  if(key==='etfs')return {history:null,etfs:true};
  if(['fx','analytics','equities'].includes(key))return {history:null};
  if(key==='companies'){
   const selected=symbol||state.companySymbol,saved=watchlistRecords.find(w=>w.symbol===selected);
   const benchmark=saved?.benchmark||(selected.endsWith('.L')?'^FTSE':selected.endsWith('.DE')?'^GDAXI':'^GSPC');
   return {companies:[selected,...state.peers.filter(Boolean)],history:[...fxSymbols,benchmark]};
  }
  if(key==='watchlist')return {companies:[symbol||watchState.symbol],history:[...fxSymbols,...watchlistRecords.map(w=>w.benchmark).filter(Boolean)]};
  return {};
 }
 function ready(req){return (!Object.hasOwn(req,'history')||entries(manifest.history,req.history).every(([,d])=>done.has(d.url)))&&
  (!Object.hasOwn(req,'companies')||entries(manifest.companies,req.companies).every(([,d])=>done.has(d.url)))&&
  (!req.etfs||!manifest.etfHistory||done.has(manifest.etfHistory.url));}
 async function ensure(req){
  const before=historyRevision;
  await Promise.all([Object.hasOwn(req,'history')?histories(req.history):null,
   Object.hasOwn(req,'companies')?companies(req.companies):null,req.etfs?etfs():null]);
  if(historyRevision!==before)window.dispatchEvent(new CustomEvent('mt-data-loaded'));
 }
 function gate(names,action){const ticket=++sequence;if(ready(names)){notice.hidden=true;return action();}
  const run=()=>{status('Loading verified snapshot data…');return ensure(names).then(()=>{
   if(ticket===sequence){notice.hidden=true;return action();}
  }).catch(error=>{if(ticket===sequence)status('Data could not be loaded ('+error.message+'). The current view is retained. Retry or refresh the page.',run);});};return run();}
 activateWorkspace=function(key,options={}){const route=terminalResolveRoute(key),names=required(route.key);
  return gate(names,()=>{const result=baseActivate(key,options);
   // Scroll section hashes after their destination has rendered, whether its
   // source assets were newly loaded or already available from an earlier visit.
   if(!WORKSPACES.includes(key)&&document.getElementById(key))requestAnimationFrame(()=>{
    if(activeWorkspace===route.key)document.getElementById(key)?.scrollIntoView({behavior:'instant',block:'start'});
   });return result;});};
 // Search jumps call renderers immediately after navigation; wait before those
 // calls as well, so no model or chart is rendered from a partial record.
 const oldOpen=openConstituent;openConstituent=function(symbol){return gate(required('companies',symbol),()=>oldOpen(symbol));};
 const oldMarket=marketInstrument;marketInstrument=function(symbol){return gate(required('fx'),()=>oldMarket(symbol));};
 const oldChoose=chooseGlobalResult;chooseGlobalResult=function(item){if(!item)return;
  const key=item.kind==='company'?'companies':item.kind==='etfTracker'?'etfs':item.kind==='watchlist'?'watchlist':item.kind==='index'?'equities':'fx';
  return gate(required(key,item.code),()=>oldChoose(item));};
 // Legacy init paints hidden panels. Do not fetch history or derive ETF returns
 // until their complete source series has arrived.
 loadCompanyHistory=function(symbol){const desc=manifest.companies[symbol];if(desc&&!done.has(desc.url))return;return baseHistory(symbol);};
 const oldETF=renderEtfTracker;renderEtfTracker=function(){if(!ready({etfs:true}))return;return oldETF.apply(this,arguments);};
 // Local selectors also render directly, without a workspace navigation.
 const oldCompany=renderCompany;renderCompany=function(){
  const req=required('companies');
  if(activeWorkspace==='companies'&&!ready(req))return gate(req,()=>oldCompany.apply(this,arguments));
  return oldCompany.apply(this,arguments);
 };
 const oldPeers=renderPeers;renderPeers=function(){
  const req={companies:state.peers.filter(Boolean)};
  if(activeWorkspace==='companies'&&!ready(req))return gate(req,()=>oldPeers.apply(this,arguments));
  return oldPeers.apply(this,arguments);
 };
 const oldWatch=renderWatchlist;renderWatchlist=function(){
  const req=required('watchlist');
  if(activeWorkspace==='watchlist'&&!ready(req))return gate(req,()=>oldWatch.apply(this,arguments));
  return oldWatch.apply(this,arguments);
 };
 window.MT_DEFERRED={ensure:async key=>ensure(required(terminalResolveRoute(key).key)),
  status:()=>({requests:network,loaded:['history','companies','etfs'].filter(kind=>ready(kind==='etfs'?{etfs:true}:{[kind]:null})),
   companySymbols:entries(manifest.companies).filter(([,d])=>done.has(d.url)).map(([s])=>s),
   historySymbols:entries(manifest.history).filter(([,d])=>done.has(d.url)).map(([s])=>s),generation:manifest.generation}),
  inspect:()=>({history:[...histMap].map(([s,r])=>[s,r.length]),companyHistory:[...companyHistory].map(([s,r])=>[s,r.length]),etfHistory:ETF_DATA.history.length})};
})();
