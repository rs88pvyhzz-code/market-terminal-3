// Data freshness: (1) one status line saying whether every source is current, (2) UK time and
// "x minutes ago" for when this page was built, (3) a banner when a newer page has been published,
// (4) the per-source strip with its age in business days.
// Reads only the snapshot already embedded in the page; changes no figure.
// Green: current. Amber: one or two business days behind what is expected.
// Red: older. A source that silently falls back to saved data therefore shows up.
(function(){
  'use strict';
  var TZ='Europe/London',MONTHS=['Jan','Feb','Mar','Apr','May','Jun','Jul','Aug','Sep','Oct','Nov','Dec'];
  var POLL_MS=5*60*1000,TICK_MS=30*1000,LATE_MIN=45;
  function day(v){var m=/^(\d{4})-(\d{2})-(\d{2})/.exec(v||'');return m?Date.UTC(+m[1],+m[2]-1,+m[3]):null;}
  function latest(list,pick){var best=null;(list||[]).forEach(function(x){var t=day(pick(x));if(t!==null&&(best===null||t>best))best=t;});return best;}
  // UK bank holidays from uk_bank_holidays.json (test_gilt_holidays.py keeps the two in step).
  var UK_BANK_HOLIDAYS=["2025-01-01","2025-04-18","2025-04-21","2025-05-05","2025-05-26","2025-08-25","2025-12-25","2025-12-26","2026-01-01","2026-04-03","2026-04-06","2026-05-04","2026-05-25","2026-08-31","2026-12-25","2026-12-28","2027-01-01","2027-03-26","2027-03-29","2027-05-03","2027-05-31","2027-08-30","2027-12-27","2027-12-28","2028-01-03","2028-04-14","2028-04-17","2028-05-01","2028-05-29","2028-08-28","2028-12-25","2028-12-26"];
  // Christmas Day and New Year's Day close every market here; the rest close London only.
  function closed(t,uk){var d=new Date(t),w=d.getUTCDay(),s=d.toISOString().slice(0,10);
    return w===0||w===6||/-(12-25|01-01)$/.test(s)||!!uk&&UK_BANK_HOLIDAYS.indexOf(s)>-1;}
  function businessDays(from,to,uk){var n=0;for(var t=from;t<to;t+=864e5)if(!closed(t+864e5,uk))n++;return n;}
  function quoteUK(q){return /\.L$|^\^FT/.test(q.symbol||'');}
  // '2026-12-08 11:32 UTC' or an ISO string -> milliseconds (UTC), NaN if unreadable
  function parseStamp(v){var m=/^(\d{4})-(\d{2})-(\d{2})[ T](\d{2}):(\d{2})(?::(\d{2}))?/.exec(String(v||''));return m?Date.UTC(+m[1],+m[2]-1,+m[3],+m[4],+m[5],+(m[6]||0)):NaN;}
  // milliseconds -> UK wall-clock pieces (GMT in winter, BST in summer)
  function ukStamp(ms){
    var p={};new Intl.DateTimeFormat('en-GB',{timeZone:TZ,year:'numeric',month:'numeric',day:'numeric',hour:'2-digit',minute:'2-digit',hourCycle:'h23',weekday:'short'})
      .formatToParts(new Date(ms)).forEach(function(x){p[x.type]=x.value;});
    var hh=('0'+(+p.hour)).slice(-2),mm=('0'+(+p.month)).slice(-2),dd=('0'+(+p.day)).slice(-2);
    // Name the zone from the real offset: browsers disagree on the label (Safari gives "GMT+0").
    var off=Math.round((Date.UTC(+p.year,+p.month-1,+p.day,+p.hour,+p.minute)-Math.floor(ms/6e4)*6e4)/6e4);
    var zone=off===0?'GMT':off===60?'BST':'UK';
    return {date:(+p.day)+' '+MONTHS[+p.month-1],time:hh+':'+p.minute,zone:zone,wd:p.weekday,hour:+p.hour,ymd:p.year+'-'+mm+'-'+dd};
  }
  function ageText(min){
    if(!(min>=0))return '';
    if(min<1)return 'just now';
    if(min<60)return Math.floor(min)+' min ago';
    if(min<1440){var h=Math.floor(min/60),r=Math.floor(min%60);return h+' h'+(r?' '+r+' min':'')+' ago';}
    var d=Math.floor(min/1440);return d+' day'+(d===1?'':'s')+' ago';
  }
  // Is this page older than the publishing rhythm allows? Weekday working hours only; the timer runs every 15 minutes.
  function pageState(builtMs,nowMs){
    var min=(nowMs-builtMs)/6e4,u=ukStamp(nowMs);
    var working=u.wd!=='Sat'&&u.wd!=='Sun'&&u.hour>=6&&u.hour<22;
    return {min:min,late:working&&min>LATE_MIN};
  }
  function sourceRows(D){
    return [
      ['Prices',latest(D.quotes,function(x){return x.asOf;}),1,3],
      ['Gilts',latest(D.gilts,function(x){return x.asOf;}),1,3,true],
      ['US Treasuries',latest(D.us_treasuries,function(x){return x.asOf;}),2,4],
      ['UK spot curve',latest(D.uk_rates,function(x){return Number.isFinite(x.gilt10y)?x.date:null;}),3,6,true],
      ['US curve',latest(D.us_rates,function(x){return Number.isFinite(x.DGS10)?x.date:null;}),2,4],
      ['News',latest(D.news,function(x){return x.published;}),2,5]
    ];
  }
  function shortDate(t){var d=new Date(t);return d.getUTCDate()+' '+MONTHS[d.getUTCMonth()];}
  // One verdict for the whole page: level ok | warn | old, and the sources that are behind.
  function summarise(D,nowMs){
    var now=day(new Date(nowMs).toISOString());
    var built=day(String(D.generatedAt||'').slice(0,10));
    if(built!==null)now=Math.max(now,built);
    var behind=[],rows=sourceRows(D);
    rows.forEach(function(r){
      if(r[1]===null){behind.push({name:r[0],level:'old',note:'unavailable'});return;}
      var age=businessDays(r[1],now,r[4]),level=age<=r[2]?'ok':age<=r[3]?'warn':'old';
      var note=shortDate(r[1]);
      if(r[0]==='Prices'){
        var lagged=(D.quotes||[]).filter(function(q){var t=day(q.asOf);return t===null||businessDays(t,now,quoteUK(q))>r[2];}).length;
        if(lagged){note=lagged+' quote'+(lagged===1?'':'s')+' older or missing';if(level==='ok')level='warn';}
      }
      if(level!=='ok')behind.push({name:r[0],level:level,note:note});
    });
    var level=behind.some(function(b){return b.level==='old';})?'old':behind.length?'warn':'ok';
    var text;
    if(level==='ok')text='All sources current';
    else{
      var old=behind.filter(function(b){return b.level==='old';}),warn=behind.filter(function(b){return b.level==='warn';});
      var fmt=function(l){return l.map(function(b){return b.name+' ('+b.note+')';}).join(', ');};
      var parts=[];
      if(old.length)parts.push(old.length+' out of date: '+fmt(old));
      if(warn.length)parts.push(warn.length+' a little behind: '+fmt(warn));
      text=parts.join(' · ');
    }
    return {level:level,behind:behind,text:text};
  }
  // Is the published page newer than the one on screen?
  function isNewer(currentStamp,publishedStamp){
    var a=parseStamp(currentStamp),b=parseStamp(publishedStamp);if(isNaN(a)||isNaN(b))return false;
    // Compare only the precision actually recorded by both timestamps.
    var seconds=/\d{2}:\d{2}:\d{2}/;
    return seconds.test(String(currentStamp))&&seconds.test(String(publishedStamp))?b>a:Math.floor(b/60000)>Math.floor(a/60000);
  }
  function isNewerSnapshot(current,version){
    if(!current||!version)return false;
    var generation=current._deferred&&current._deferred.generation;
    if(generation&&version.generation){
      if(generation===version.generation)return false;
      var a=parseStamp(current.generatedAt),b=parseStamp(version.generatedAt);
      return !isNaN(a)&&!isNaN(b)&&b>=a;
    }
    return isNewer(current.generatedAt,version.generatedAt);
  }
  // "2026-11-30 21:41 UTC" or "30 Nov 2026, 21:41 UTC" -> "30 Nov, 21:41" (+ " GMT"/" BST" if withZone) in UK time.
  // Only text that says UTC is converted.
  function ukFromUtcText(t,withZone){
    var f=function(ms){var u=ukStamp(ms);return u.date+', '+u.time+(withZone?' '+u.zone:'');};
    return String(t)
      .replace(/(\d{4})-(\d{2})-(\d{2})[ T](\d{2}:\d{2})(?::\d{2})? UTC\b/g,function(m,y,mo,d,hm){return f(parseStamp(y+'-'+mo+'-'+d+' '+hm));})
      .replace(/(\d{1,2}) ([A-Z][a-z]{2}) (\d{4}),? (\d{2}:\d{2})(?::\d{2})? UTC\b/g,function(m,d,mon,y,hm){
        var i=MONTHS.indexOf(mon);if(i<0)return m;return f(parseStamp(y+'-'+('0'+(i+1)).slice(-2)+'-'+('0'+d).slice(-2)+' '+hm));});
  }
  // "2026-11-30 21:41 UTC" -> "2026-11-30 21:41" in UK time (date rolls over if needed). For code that formats ISO strings itself.
  function ukIsoFromUtcText(t){
    return String(t).replace(/(\d{4})-(\d{2})-(\d{2})[ T](\d{2}:\d{2})(?::\d{2})? UTC\b/g,function(m,y,mo,d,hm){
      var u=ukStamp(parseStamp(y+'-'+mo+'-'+d+' '+hm));return u.ymd+' '+u.time;});
  }
  // Everything else that says UTC on the page: timestamps get UK time and a zone name, "(UTC)" headings say "(UK time)".
  function ukSweepText(t){return ukFromUtcText(t,true).replace(/\(UTC\)/g,'(UK time)');}
  var api={parseStamp:parseStamp,ukStamp:ukStamp,ageText:ageText,pageState:pageState,summarise:summarise,closed:closed,isNewer:isNewer,isNewerSnapshot:isNewerSnapshot,ukFromUtcText:ukFromUtcText,ukIsoFromUtcText:ukIsoFromUtcText,ukSweepText:ukSweepText,TZ:TZ};
  if(typeof window!=='undefined')window.MT_FRESH=api;
  var D=window.MT_DATA;if(!D)return;
  var now=day(new Date().toISOString());
  var built=day(String(D.generatedAt||'').slice(0,10));
  if(built!==null)now=Math.max(now,built);
  var rows=sourceRows(D);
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
      var age=businessDays(r[1],now,r[4]),level=age<=r[2]?'ok':age<=r[3]?'warn':'old';
      var s=document.createElement('span');s.className='fresh-'+level;
      s.textContent=r[0]+' '+new Date(r[1]).toLocaleDateString('en-GB',{day:'numeric',month:'short',timeZone:'UTC'});
      s.title=r[0]+': latest observation '+new Date(r[1]).toISOString().slice(0,10)+' ('+age+' business day'+(age===1?'':'s')+' old at viewing time). Website refresh: '+(D.generatedAt||'unavailable')+'; source observation dates are independent.';
      if(r[0]==='Prices'){
        var lagged=(D.quotes||[]).filter(function(q){var t=day(q.asOf);return t===null||businessDays(t,now,quoteUK(q))>r[2];}).length;
        var recovered=(D.quotes||[]).filter(function(q){return /stale|failed/i.test(q.cacheDetail||'');}).length;
        if(lagged)s.textContent+=' · '+lagged+' older/missing';
        if(recovered)s.textContent+=' · '+recovered+' recovered';
        if(lagged&&level==='ok')s.className='fresh-warn';
      }
      host.appendChild(s);
    });
  }
  // ---- status line: one sentence, then when the page was built ----
  var builtMs=parseStamp(D.generatedAt),statusEl=null;
  function paintStatus(){
    var hdr=document.querySelector('header');if(!hdr)return;
    if(!statusEl||!statusEl.isConnected){
      statusEl=document.getElementById('status-line');
      if(!statusEl){statusEl=document.createElement('div');statusEl.id='status-line';statusEl.setAttribute('role','status');hdr.insertAdjacentElement('afterend',statusEl);}
    }
    var nowMs=Date.now(),sum=summarise(D,nowMs),line=sum.text;
    var cls='sl-'+sum.level;
    if(!isNaN(builtMs)){
      var u=ukStamp(builtMs),st=pageState(builtMs,nowMs);
      line+=' \u00b7 page built '+u.time+' '+u.zone+' ('+ageText(st.min)+')';
      if(st.late){line+=' \u00b7 behind schedule';if(cls==='sl-ok')cls='sl-warn';}
    }
    if(statusEl.textContent!==line)statusEl.textContent=line;
    if(statusEl.className!==cls)statusEl.className=cls;
    statusEl.title='Sources are current when they are within their normal publishing delay: gilts appear after 14:30 UK on the day, US Treasuries and FRED the next working day. Times are UK time ('+(isNaN(builtMs)?'':ukStamp(builtMs).zone)+').';
    var stamp=document.getElementById('stamp');
    if(stamp&&!isNaN(builtMs)){var t=ukStamp(builtMs),want='Generated '+t.date+', '+t.time+' '+t.zone;if(stamp.textContent!==want)stamp.textContent=want;}
  }
  // ---- banner: a newer page exists ----
  var banner=null,lastCheck=0;
  function showBanner(stamp){
    var ms=parseStamp(stamp),u=isNaN(ms)?null:ukStamp(ms);
    if(!banner){
      banner=document.createElement('button');banner.id='update-banner';banner.type='button';
      banner.addEventListener('click',function(){
        try{var url=new URL(location.href);url.searchParams.set('v',String(Date.now()));location.replace(url.toString());}catch(e){location.reload();}
      });
      var anchor=document.getElementById('status-line')||document.querySelector('header');
      if(anchor)anchor.insertAdjacentElement('afterend',banner);else document.body.prepend(banner);
    }
    banner.textContent='New data published'+(u?' '+u.time+' '+u.zone:'')+' \u2014 tap to refresh';
  }
  function checkVersion(){
    if(typeof fetch!=='function'||isNaN(builtMs))return;
    lastCheck=Date.now();
    fetch('version.json?t='+Date.now(),{cache:'no-store'}).then(function(r){return r.ok?r.json():null;}).then(function(v){
      if(isNewerSnapshot(D,v))showBanner(v.generatedAt);
      else if(v&&banner){banner.remove();banner=null;}
    }).catch(function(){});
  }
  // ---- page-wide sweep: leftover UTC text becomes UK time ----
  var SKIP={SCRIPT:1,STYLE:1,TEXTAREA:1,INPUT:1,SELECT:1,NOSCRIPT:1};
  function sweep(root){
    if(!root||!root.isConnected)return;   // the node may have been replaced since it was queued
    var todo=[],n;
    if(root.nodeType===3){
      if(root.nodeValue&&root.nodeValue.indexOf('UTC')>-1&&root.parentElement&&!SKIP[root.parentElement.tagName]&&!root.parentElement.closest('#market-pulse'))todo.push(root);
    }else if(root.nodeType===1&&document.createTreeWalker){
      var w=document.createTreeWalker(root,4);
      while((n=w.nextNode())){if(n.nodeValue&&n.nodeValue.indexOf('UTC')>-1&&n.parentElement&&!SKIP[n.parentElement.tagName]&&!n.parentElement.closest('#market-pulse'))todo.push(n);}
    }
    todo.forEach(function(t){var v=ukSweepText(t.nodeValue);if(v!==t.nodeValue)t.nodeValue=v;});
  }
  var pending=[],sweepTimer=null;
  function queueSweep(nodes){
    nodes.forEach(function(x){pending.push(x);});
    if(sweepTimer)return;
    sweepTimer=setTimeout(function(){sweepTimer=null;var batch=pending;pending=[];batch.forEach(sweep);},250);
  }
  function startSweep(){
    queueSweep([document.body]);
    if(typeof MutationObserver!=='function')return;
    new MutationObserver(function(recs){
      var nodes=[];
      recs.forEach(function(r){
        if(r.type==='characterData'){if(/UTC/.test(r.target.nodeValue||''))nodes.push(r.target);}
        else r.addedNodes.forEach(function(a){if(a.nodeType===1||a.nodeType===3)nodes.push(a);});
      });
      if(nodes.length)queueSweep(nodes);
    }).observe(document.body,{childList:true,subtree:true,characterData:true});
  }
  function start(){
    paint();paintStatus();startSweep();
    setInterval(paintStatus,TICK_MS);
    setInterval(function(){if(!document.hidden)checkVersion();},POLL_MS);
    document.addEventListener('visibilitychange',function(){if(!document.hidden){paintStatus();if(Date.now()-lastCheck>60000)checkVersion();}});
    checkVersion();
  }
  if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',start);else start();
})();
