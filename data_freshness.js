// Data freshness strip: one line, one entry per source, with its age in business days.
// Reads only the snapshot already embedded in the page; changes no figure.
// Green: current. Amber: one or two business days behind what is expected.
// Red: older. A source that silently falls back to saved data therefore shows up.
(function(){
  'use strict';
  var D=window.MT_DATA;if(!D)return;
  function day(v){var m=/^(\d{4})-(\d{2})-(\d{2})/.exec(v||'');return m?Date.UTC(+m[1],+m[2]-1,+m[3]):null;}
  function latest(list,pick){var best=null;(list||[]).forEach(function(x){var t=day(pick(x));if(t!==null&&(best===null||t>best))best=t;});return best;}
  function businessDays(from,to){var n=0;for(var t=from;t<to;t+=864e5){var w=new Date(t+864e5).getUTCDay();if(w!==0&&w!==6)n++;}return n;}
  var now=day(new Date().toISOString());
  var built=day(String(D.generatedAt||'').slice(0,10));
  if(built!==null)now=Math.max(now,built);
  var rows=[
    ['Prices',latest(D.quotes,function(x){return x.asOf;}),1,3],
    ['Gilts',latest(D.gilts,function(x){return x.asOf;}),1,3],
    ['US Treasuries',latest(D.us_treasuries,function(x){return x.asOf;}),2,4],
    ['UK spot curve',latest(D.uk_rates,function(x){return Number.isFinite(x.gilt10y)?x.date:null;}),3,6],
    ['US curve',latest(D.us_rates,function(x){return Number.isFinite(x.DGS10)?x.date:null;}),2,4],
    ['News',latest(D.news,function(x){return x.published;}),2,5]
  ];
  function paint(){
    var host=document.getElementById('freshness-strip');
    if(!host){
      var stamp=document.querySelector('header .stamp');if(!stamp)return;
      host=document.createElement('div');host.id='freshness-strip';host.setAttribute('aria-label','Data freshness');
      stamp.appendChild(host);
    }
    host.textContent='';
    rows.forEach(function(r){
      if(r[1]===null){var missing=document.createElement('span');missing.className='fresh-old';missing.textContent=r[0]+' unavailable';host.appendChild(missing);return;}
      var age=businessDays(r[1],now),level=age<=r[2]?'ok':age<=r[3]?'warn':'old';
      var s=document.createElement('span');s.className='fresh-'+level;
      s.textContent=r[0]+' '+new Date(r[1]).toLocaleDateString('en-GB',{day:'numeric',month:'short',timeZone:'UTC'});
      s.title=r[0]+': latest observation '+new Date(r[1]).toISOString().slice(0,10)+' ('+age+' business day'+(age===1?'':'s')+' old at viewing time). Website refresh: '+(D.generatedAt||'unavailable')+'; source observation dates are independent.';
      if(r[0]==='Prices'){
        var lagged=(D.quotes||[]).filter(function(q){var t=day(q.asOf);return t===null||businessDays(t,now)>r[2];}).length;
        var recovered=(D.quotes||[]).filter(function(q){return /stale|failed/i.test(q.cacheDetail||'');}).length;
        if(lagged)s.textContent+=' · '+lagged+' older/missing';
        if(recovered)s.textContent+=' · '+recovered+' recovered';
        if(lagged&&level==='ok')s.className='fresh-warn';
      }
      host.appendChild(s);
    });
  }
  if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',paint);else paint();
})();
