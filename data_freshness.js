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
  function businessDays(from,to){var n=0;for(var t=from;t<to;t+=864e5){var w=new Date(t+864e5).getUTCDay();if(w!==0&&w!==6)n++;}return n;}
  // '2026-12-08 11:32 UTC' or an ISO string -> milliseconds (UTC), NaN if unreadable
  function parseStamp(v){var m=/^(\d{4})-(\d{2})-(\d{2})[ T](\d{2}):(\d{2})(?::(\d{2}))?/.exec(String(v||''));return m?Date.UTC(+m[1],+m[2]-1,+m[3],+m[4],+m[5],+(m[6]||0)):NaN;}
  // milliseconds -> UK wall-clock pieces (GMT in winter, BST in summer)
  function ukStamp(ms){
    var p={};new Intl.DateTimeFormat('en-GB',{timeZone:TZ,year:'numeric',month:'numeric',day:'numeric',hour:'2-digit',minute:'2-digit',hourCycle:'h23',weekday:'short',timeZoneName:'short'})
      .formatToParts(new Date(ms)).forEach(function(x){p[x.type]=x.value;});
    var hh=('0'+(+p.hour)).slice(-2);
    return {date:(+p.day)+' '+MONTHS[+p.month-1],time:hh+':'+p.minute,zone:p.timeZoneName,wd:p.weekday,hour:+p.hour};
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
      ['Gilts',latest(D.gilts,function(x){return x.asOf;}),1,3],
      ['US Treasuries',latest(D.us_treasuries,function(x){return x.asOf;}),2,4],
      ['UK spot curve',latest(D.uk_rates,function(x){return Number.isFinite(x.gilt10y)?x.date:null;}),3,6],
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
      var age=businessDays(r[1],now),level=age<=r[2]?'ok':age<=r[3]?'warn':'old';
      var note=shortDate(r[1]);
      if(r[0]==='Prices'){
        var lagged=(D.quotes||[]).filter(function(q){var t=day(q.asOf);return t===null||businessDays(t,now)>r[2];}).length;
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
  function isNewer(currentStamp,publishedStamp){var a=parseStamp(currentStamp),b=parseStamp(publishedStamp);return !isNaN(a)&&!isNaN(b)&&b>a;}
  // "2026-11-30 21:41 UTC" or "30 Nov 2026, 21:41 UTC" -> "30 Nov, 21:41" in UK time. Only text that says UTC is converted.
  function ukFromUtcText(t){
    var f=function(ms){var u=ukStamp(ms);return u.date+', '+u.time;};
    return String(t)
      .replace(/(\d{4})-(\d{2})-(\d{2})[ T](\d{2}:\d{2})(?::\d{2})? UTC\b/g,function(m,y,mo,d,hm){return f(parseStamp(y+'-'+mo+'-'+d+' '+hm));})
      .replace(/(\d{1,2}) ([A-Z][a-z]{2}) (\d{4}),? (\d{2}:\d{2})(?::\d{2})? UTC\b/g,function(m,d,mon,y,hm){
        var i=MONTHS.indexOf(mon);if(i<0)return m;return f(parseStamp(y+'-'+('0'+(i+1)).slice(-2)+'-'+('0'+d).slice(-2)+' '+hm));});
  }
  var api={parseStamp:parseStamp,ukStamp:ukStamp,ageText:ageText,pageState:pageState,summarise:summarise,isNewer:isNewer,ukFromUtcText:ukFromUtcText,TZ:TZ};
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
      document.body.appendChild(banner);
    }
    banner.textContent='New data published'+(u?' '+u.time+' '+u.zone:'')+' \u2014 tap to refresh';
  }
  function checkVersion(){
    if(typeof fetch!=='function'||isNaN(builtMs))return;
    lastCheck=Date.now();
    fetch('version.json?t='+Date.now(),{cache:'no-store'}).then(function(r){return r.ok?r.json():null;}).then(function(v){
      if(v&&v.generatedAt&&isNewer(D.generatedAt,v.generatedAt))showBanner(v.generatedAt);
    }).catch(function(){});
  }
  function start(){
    paint();paintStatus();
    setInterval(paintStatus,TICK_MS);
    setInterval(function(){if(!document.hidden)checkVersion();},POLL_MS);
    document.addEventListener('visibilitychange',function(){if(!document.hidden){paintStatus();if(Date.now()-lastCheck>60000)checkVersion();}});
    checkVersion();
  }
  if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',start);else start();
})();
