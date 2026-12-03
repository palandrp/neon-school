/* Contextual operator guidance. Static product copy only; never put client data here. */
'use strict';
const GUIDE=(()=>{
 // Context keys use entity.field or named metric/status IDs; keep explanations aligned with actual server behavior.
 const {fields,pages,forms,tasks,entries}=NEON_UI.guide;
 const escape=v=>String(v).replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
 // One active popup at a time; serial IDs avoid duplicate ARIA description targets.
 let serial=0,active=null,popup=null,pinned=false,timer,startExpanded=true;
 // Generate a keyboard-focusable help control and accessible description for a known key.
 function tip(key){const item=fields[key];if(!item)return '';const id=`guide-tip-${++serial}`;return `<span class="guide-tip"><button type="button" class="guide-question" data-guide="${escape(key)}" aria-label="Help: ${escape(item[0])}" aria-describedby="${id}">?</button><span class="sr-only" id="${id}">${escape(item[1])}</span></span>`}
 // Remove the active popup and clear timers/state when switching views or closing dialogs.
 function close(){clearTimeout(timer);if(popup){if(typeof popup.hidePopover==='function'&&popup.matches(':popover-open'))popup.hidePopover();popup.remove()}popup=null;active=null;pinned=false}
 // Clamp popup coordinates to the viewport, closing if the originating control is no longer visible.
 function place(){if(!active?.isConnected||!popup?.isConnected||!active.getClientRects().length){close();return}const r=active.getBoundingClientRect(),p=popup.getBoundingClientRect(),w=document.documentElement.clientWidth,h=document.documentElement.clientHeight;const x=Math.max(8,Math.min(r.left,p.width>=w-16?8:w-p.width-8));const y=r.bottom+8+p.height<=h-8?r.bottom+8:Math.max(8,r.top-p.height-8);popup.style.left=`${x}px`;popup.style.top=`${y}px`}
 // Support transient hover/focus and pinned click/touch modes without submitting forms.
 function open(b,lock=false){if(active===b&&popup){if(lock)pinned=true;clearTimeout(timer);return}close();active=b;pinned=lock;const item=fields[b.dataset.guide];if(!item)return;popup=document.createElement('div');popup.className='guide-popup';popup.setAttribute('aria-hidden','true');popup.setAttribute('popover','manual');const title=document.createElement('strong'),body=document.createElement('p');title.textContent=item[0];body.textContent=item[1];popup.append(title,body);(b.closest('dialog')||document.body).append(popup);if(typeof popup.showPopover==='function')popup.showPopover();popup.addEventListener('pointerenter',()=>clearTimeout(timer));popup.addEventListener('pointerleave',schedule);place()}
 // Delay transient close to permit moving the pointer into the popup.
 function schedule(){clearTimeout(timer);if(!pinned)timer=setTimeout(()=>{if(!pinned&&active!==document.activeElement)close()},180)}
 document.addEventListener('pointerover',e=>{const b=e.target.closest?.('.guide-question');if(b&&e.pointerType!=='touch'&&!pinned)open(b)});
 document.addEventListener('pointerout',e=>{if(active&&e.target.closest?.('.guide-question')===active&&!active.contains(e.relatedTarget))schedule()});
 document.addEventListener('focusin',e=>{const b=e.target.closest?.('.guide-question');if(b)open(b);else if(active)close()});
 document.addEventListener('focusout',e=>{if(e.target===active&&!pinned)schedule()});
 document.addEventListener('click',e=>{const b=e.target.closest?.('.guide-question');if(b){e.preventDefault();e.stopImmediatePropagation();if(active===b&&pinned)close();else open(b,true)}else if(active&&!popup?.contains(e.target))close()},true);
 document.addEventListener('keydown',e=>{if(e.key==='Escape'&&active){e.preventDefault();e.stopImmediatePropagation();close()}},true);
 document.addEventListener('scroll',place,true);window.addEventListener('resize',place);
 // Disambiguate status help using the current table context.
 function header(h,context){const key=NEON_UI.guide.headerKey?.(h,context)||'header.'+h;return escape(h)+tip(key)}
 // Render first-use steps for authorized destinations; retain collapse state in this page session.
 function overview(role,navs,handbook=false){return `<details class="panel guide-start" ${handbook?'':'data-start-guide'} ${handbook||startExpanded?'open':''}><summary>Start here · ${escape(role)} workflow</summary><p class="muted">Choose a task below. Question marks explain unfamiliar controls; hover, focus or tap. Open the handbook for the complete role matrix.</p><div class="guide-tasklist">${(tasks[role]||[]).filter(x=>navs.includes(x[1])).map(([title,target,body],i)=>`<div class="guide-task"><span class="guide-step">${i+1}</span><div><strong>${escape(title)}</strong><p>${escape(body)}</p></div><button type="button" data-nav="${target}">Open ${escape(NEON_UI.labels?.[target]||({users:'Access control',help:'Help & permissions',diagnostics:'Diagnostic reports',audit:'Audit trail'}[target])||target[0].toUpperCase()+target.slice(1))} →</button></div>`).join('')}</div><button type="button" data-nav="help">Open handbook &amp; role matrix →</button></details>`}
 document.addEventListener('toggle',e=>{if(e.target.matches?.('[data-start-guide]')&&e.target.isConnected)startExpanded=e.target.open},true);
 // Adapt instructions for read-only roles rather than suggesting inaccessible edits.
 function pageGuide(page,role){const [title0,text0]=pages[page]||['',''];const {title,text,readOnly}=NEON_UI.guide.pageGuideCopy?.(page,role)||{title:title0,text:text0,readOnly:false};
 return `<div class="guide-context"><div><strong>${escape(title)}</strong><p>${escape(text)}${readOnly?' <span class="guide-readonly">Read-only for your role here.</span>':''}</p></div>${page!=='help'?'<button type="button" data-nav="help">Help &amp; permissions →</button>':''}</div>`}
 function form(scope){return forms[scope]?`<p class="guide-form">${escape(forms[scope])}</p>`:''}
 // Filter practical task instructions by role and available navigation.
 function recipes(role,navs){
  return `<section class="panel helpsection" id="help-tasks"><h2>How do I…?</h2><p class="muted">Task recipes for your role. Expand a question and open the relevant workspace when ready.</p>${entries.filter(([rs,,p])=>rs.includes(role)&&navs.includes(p)).map(([,title,target,body])=>`<details class="guide-recipe"><summary>${escape(title)}</summary><p>${escape(body)}</p>${target==='help'?'':`<button type="button" data-nav="${target}">Open workspace →</button>`}</details>`).join('')}</section>`;
 }
 return {tip,close,header,overview,pageGuide,form,recipes,fields};
})();
