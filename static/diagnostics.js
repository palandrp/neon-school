'use strict';
// Explicit opt-in only. No DOM text, input values, URL queries, console contents or authentication data.
const DIAGNOSTICS=(()=>{
 let capture=null,busy=false,events=[],truncated=false,clock=0,expires=0,unread=0,polling=false,timer=null,lastCount=null,lastReport=null,rows=[];
 const CAPTURE_ROUTES=new Set(['/api/state','/api/help','/api/import','/api/import/preview','/api/import/apply','/api/users','/api/audit','/api/record']);
 const ACTION_KEYS=['nav','edit','detail','grid','gapPayment','gapPause','pause','payment','enroll','att','history','close','useredit','audit'];
 const CONTROL_IDS=new Set(['refresh','search','season','group','importFiles','importValidate','importApply','importClear','deleteRecord','logout']);
 const byId=id=>document.getElementById(id);
 function track(action,fields={}){if(!capture||busy)return;if(events.length>=300){truncated=true;return}events.push({action,ms:Math.round(performance.now()-clock),page,...fields})}
 function before(path,opt){const route=path.split('?')[0];if(!capture||busy||!CAPTURE_ROUTES.has(route))return null;opt.headers={...opt.headers,'X-Diagnostic-Capture':capture};track('api_start',{route});return {route,started:performance.now(),id:capture}}
 function after(info,response){if(!info||info.id!==capture)return;const request_id=response?.headers?.get?.('X-Request-ID');track(response?'api_end':'api_failed',{route:info.route,duration_ms:Math.round(performance.now()-info.started),status:response?.status||0,request_id})}
 function view(){track('view')}
 function call(name){track('function',{function:name})}
 function controls(){return `<div class="diagnostic-controls" data-diagnostic-controls></div>`}
 function tick(){
  if(!capture)return;const left=Math.max(0,Math.ceil((expires-performance.now())/1000));
  for(const el of document.querySelectorAll('[data-diag-clock]'))el.textContent=`REC · ${Math.floor(left/60)}:${String(left%60).padStart(2,'0')}`;
 }
 function update(){
  for(const el of document.querySelectorAll('[data-diagnostic-controls]')){
   if(capture){if(!el.querySelector('[data-diag-clock]'))el.innerHTML=`<span class="badge bad" data-diag-clock aria-label="Recording active"></span><button type="button" data-diag-action="finish" ${busy?'disabled':''}>Stop &amp; send</button><button type="button" data-diag-action="cancel" ${busy?'disabled':''}>Cancel</button>`}
   else if(!el.querySelector('[data-diag-action="start"]'))el.innerHTML=`<button type="button" data-diag-action="start" ${busy?'disabled':''} title="Start a temporary diagnostic recording">Report a problem</button>`;
   for(const b of el.querySelectorAll('button'))b.disabled=busy;
  }
  tick();
  const notification=byId('diagUnread');if(notification){notification.textContent=unread?String(unread):'';notification.hidden=!unread}
 }
 function reset(){capture=null;busy=false;events=[];truncated=false;clearInterval(timer);timer=null;update()}
 async function action(which){
  if(busy||!session?.user)return;
  if(which==='start'){
   if(!confirm('Start recording? Reproduce the problem as usual, then select Stop & send. Normal changes will still be saved. The report includes diagnostic actions, selected business record identifiers, amounts and dates, and technical metrics; only administrators can access it. Do not enter secrets or unrelated private information. Recording ends after 15 minutes or when you close or refresh this tab.'))return;
   busy=true;update();try{const r=await api('/api/diagnostics/start',{});capture=r.id;clock=performance.now();expires=clock+r.expires_in*1000;events=[];truncated=false;busy=false;track('start',{width:innerWidth,height:innerHeight});timer=setInterval(()=>{if(performance.now()>=expires&&!busy){reset();toast('Recording expired. Start again.')}else tick()},1000);toast('Recording started. Reproduce the problem.')}catch(e){toast(e.message)}finally{busy=false;update()}
  }else if(which==='finish'&&capture){
   track('finish');busy=true;update();try{const r=await api('/api/diagnostics/finish',{id:capture,events,truncated});reset();toast('Report submitted · '+r.id.slice(0,12));poll(true)}catch(e){toast(e.message+' Recording has not been submitted. Retry or cancel.')}finally{busy=false;update()}
  }else if(which==='cancel'&&capture){
   if(!confirm('Discard this recording? No report will be sent. Existing business changes are not undone.'))return;
   busy=true;update();try{await api('/api/diagnostics/cancel',{id:capture});reset();toast('Recording discarded.')}catch(e){toast(e.message)}finally{busy=false;update()}
  }
 }
 // Notification polling is independent of the active workspace; each admin acknowledges their own reports.
 async function poll(force=false){if(session?.user?.role!=='admin'||polling)return;polling=true;try{const r=await api('/api/diagnostics/notifications');unread=r.unread;if(unread>0&&(lastCount===null||unread>lastCount||r.latest!==lastReport)&&!force)toast(`${unread} unacknowledged diagnostic report${unread===1?'':'s'}.`);lastCount=unread;lastReport=r.latest;update()}catch(e){/* The next poll retries; no private details are exposed. */}finally{polling=false}}
 async function loadReports(){const r=await api('/api/diagnostics/reports');rows=r.reports;unread=r.unread;lastCount=unread;lastReport=r.latest;update()}
 function panel(){return `<div class="panel"><h2>Diagnostic reports <span class="badge ${unread?'bad':''}">${unread} new</span></h2><p class="muted">Only administrators can view report metadata or download the JSON file. Reports may contain sensitive business identifiers, dates, amounts and technical internals. Share only through an approved private channel. Acknowledging a report marks it read for your account; deletion is permanent in the live database but earlier backups may retain it.</p><button type="button" data-diag-action="reload">Refresh reports</button></div><div class="tablewrap"><table><thead><tr><th>Submitted (UTC)</th><th>Reporter / role</th><th>Duration</th><th>HTTP requests / errors</th><th>UI events / errors</th><th>Size / version</th><th>Status</th><th>Actions</th></tr></thead><tbody>${rows.map(r=>`<tr><td>${esc(r.created)}<br><small class="mono">${esc(r.id.slice(0,12))}</small></td><td>${esc(r.reporter)}<br>${esc(r.role)}</td><td>${fmt(r.duration_ms/1000)} s</td><td>${r.request_count} / ${r.error_count}</td><td>${r.browser_event_count} / ${r.client_error_count}</td><td>${fmt(r.bytes/1024)} KiB<br><small>${esc(r.version)}</small></td><td>${r.acknowledged?'Acknowledged':'New'}${r.truncated?' · Partial':''}</td><td><div class="tools"><a class="primary" href="/api/diagnostics/download?id=${attr(r.id)}" download>Download JSON</a>${r.acknowledged?'':`<button type="button" data-diag-action="ack" data-report-id="${attr(r.id)}">Mark read</button>`}<button type="button" data-diag-action="delete" data-report-id="${attr(r.id)}">Delete</button></div></td></tr>`).join('')}</tbody></table></div>${rows.length?'':'<div class="empty">No reports yet. Employees can use Report a problem from any workspace.</div>'}`}
 async function adminAction(which,id){if(session?.user?.role!=='admin'||busy)return;if(which==='delete'&&!confirm('Permanently delete this report from the live database?'))return;busy=true;try{if(which!=='reload')await api('/api/diagnostics/'+which,{id});await loadReports();if(page==='diagnostics')renderView()}catch(e){toast(e.message)}finally{busy=false;update()}}
 // Capture action identifiers rather than labels; labels may contain student names or arbitrary text.
 document.addEventListener('click',e=>{const b=e.target.closest('button');if(!b)return;if(b.dataset.diagAction){e.preventDefault();e.stopImmediatePropagation();const a=b.dataset.diagAction;if(['start','finish','cancel'].includes(a))action(a);else if(['reload','ack','delete'].includes(a))adminAction(a,b.dataset.reportId);return}const key=ACTION_KEYS.find(k=>Object.hasOwn(b.dataset,k));track('click',{target:key|| (CONTROL_IDS.has(b.id)?b.id:'control'),entity:b.dataset.edit||b.dataset.detail,record_id:b.dataset.id})},true);
 document.addEventListener('change',e=>{if(e.target.matches('input,select,textarea'))track('change',{target:CONTROL_IDS.has(e.target.id)?e.target.id:'form',field:e.target.name})},true);
 document.addEventListener('submit',()=>track('submit',{target:'form'}),true);
 window.addEventListener('error',e=>{let script;try{const u=new URL(e.filename);if(u.origin===location.origin)script=u.pathname.split('/').pop()}catch{}track('js_error',{script,line:e.lineno,column:e.colno})});window.addEventListener('unhandledrejection',()=>track('rejection'));
 // Refresh/tab close intentionally discards unsent browser events; no persistent browser storage.
 window.addEventListener('pagehide',()=>{if(capture&&session?.user?.csrf){fetch('/api/diagnostics/cancel',{method:'POST',credentials:'same-origin',keepalive:true,headers:{'Content-Type':'application/json','X-CSRF-Token':session.user.csrf},body:JSON.stringify({id:capture})}).catch(()=>{})}});
 setInterval(()=>poll(),10000);
 return {before,after,view,call,controls,update,poll,loadReports,panel};
})();
