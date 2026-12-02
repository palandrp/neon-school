/* Contextual operator guidance. Static product copy only; never put client data here. */
'use strict';
const GUIDE=(()=>{
 // Context keys use entity.field or named metric/status IDs; keep explanations aligned with actual server behavior.
 const fields={
  'imports.files':['Linked source batch','Select one original XLSX workbook (including hidden sheets), or all five named UTF-8 CSV pages from the same workbook. The source is processed temporarily; validation does not save records.'],
  'seasons.start':['Season start','First possible teaching date. Group schedules are generated within these dates; changing a season recalculates coverage.'],
  'seasons.end':['Season end','Last possible teaching date, inclusive. Existing attendance must remain valid. Create a new season instead of overwriting historical dates.'],
  'students.class_name':['Class','School class or year, not the swimming group. Use Enrollments to assign a student to a swimming group.'],
  'students.contact':['Contact','Guardian contact details. Visible to roles with contact access; do not enter unnecessary sensitive information.'],
  'students.notes':['Student notes','Operational notes visible to roles with contact access. Do not include unnecessary medical or other sensitive details.'],
  'groups.season_id':['Season','The teaching period that owns this group. Fixed after creation; create a group for a different season.'],
  'groups.code':['Group code','Short identifier used in calendars and enrollment lists. Use a distinct code within the season.'],
  'groups.weekday':['Weekday','Weekly recurring lesson day. Changing it recalculates the schedule and can affect billing; changes invalidating recorded attendance are rejected.'],
  'groups.time':['Time','Local start time of the recurring group lesson.'],
  'groups.classes':['Classes','Descriptive school classes served by this group. This does not automatically enroll or restrict individual students.'],
  'groups.price':['Module price','Current tariff in ֏. Suggested monthly payments use this amount per month; estimated debt uses tariff / 5 per unpaid lesson. Changing the tariff recalculates estimates, not recorded payment amounts.'],
  'groups.capacity':['Capacity','Target maximum number of active enrollments. Negative free seats indicate overbooking.'],
  'groups.active':['Active','Inactive groups remain in history. The flag affects active membership and capacity counts; it does not cancel lessons or waive debt.'],
  'enrollments.student_id':['Student','The pupil in this membership. This relationship is fixed after creation. A student can belong to multiple groups.'],
  'enrollments.group_id':['Group','The group whose schedule and tariff govern this enrollment. For a transfer, end the old membership and create another one.'],
  'enrollments.start':['Enrollment start','First day of membership. Only dates within both this membership and the group season are eligible for lessons and billing. Not necessarily the payment date.'],
  'enrollments.end':['Enrollment end','Last eligible day, inclusive. Leave empty for membership through the season end. End the enrollment when a student leaves permanently.'],
  'payments.enrollment_id':['Enrollment','Select the student AND group. Each membership has an independent payment ledger. The link is fixed on an existing payment.'],
  'payments.date':['Payment date','Date money was actually received. For a new payment, coverage starts here by default; change Coverage starts for advance, late or resumed payments.'],
  'payments.coverage_mode':['Coverage type','Monthly: one or more months from the chosen start. Custom: exact inclusive dates, useful for settling a gap. Imported historical period: original workbook coverage, available only on existing legacy payments.'],
  'payments.period_start':['Coverage starts','First day paid for, independent of the previous payment. A return after illness can start on the return date. Earlier unpaid dates are not automatically settled.'],
  'payments.period_end':['Coverage ends','Last covered day, inclusive. Monthly mode computes the next anniversary (clamped to the last day of a short month) minus one day. Custom mode lets you choose the exact end. Only eligible scheduled lessons in the interval are covered.'],
  'payments.modules':['Months / original modules','Monthly: number of calendar months, 1–24. Legacy: original workbook module count. Custom dates do not use a month count.'],
  'payments.lessons':['Original lesson credits','Historical workbook credits retained for reference. Explicit coverage dates, not this count, govern the current coverage calculation.'],
  'payments.amount':['Amount','Actual received amount in whole drams. The monthly tariff or a debt estimate may be suggested; verify against the receipt before saving. It is not automatically reconciled with the estimated debt.'],
  'payments.void':['Void payment','Yes removes this payment from coverage without deleting the original record. Void without changing any other details; then record a replacement if necessary. A voided record cannot be reactivated.'],
  'exceptions.group_id':['Group scope','Choose one group or All groups in the selected season. An exception cancels only lessons scheduled on the chosen date.'],
  'exceptions.date':['Cancellation date','A holiday or cancelled lesson. Excludes that lesson from coverage and debt; does not extend a fixed payment period. Recorded attendance cannot be invalidated.'],
  'pauses.enrollment_id':['Enrollment','The student and group whose uncovered lessons are waived. Use a separate approval for each affected enrollment.'],
  'pauses.start':['Non-billable from','First day of an agreed interruption. Only uncovered eligible lessons within the interval are waived.'],
  'pauses.end':['Non-billable through','Last approved day, inclusive. Existing paid periods take precedence; a waiver is not a refund or an extension.'],
  'pauses.reason':['Approval reason','Record why the school agreed not to charge. The change is audited. Use a brief operational reason, not detailed health information.'],
  'attendance.enrollment_id':['Enrollment','Student and group for this attendance record. Attendance does not determine whether a lesson is paid.'],
  'attendance.date':['Lesson date','An eligible scheduled lesson on or before today. Existing attendance is tied to this date.'],
  'attendance.status':['Attendance status','Present = attended; Absent = did not attend; Excused = accepted absence; Unknown = not recorded. None of these statuses automatically waives billing.'],
  'users.first_name':['First name','Administrator-managed display name. The Google account and permissions are unchanged.'],
  'users.last_name':['Last name','Shown with the first name in the workspace, audit and report lists. Unnamed accounts display their email.'],
  'users.email':['Google account','Enter the exact Gmail or managed Google Workspace email. This allows an identity to sign in; it does not create a Google account or a local password. Existing email is fixed.'],
  'users.role':['Role','Global role across this module, not limited to one group. Admin manages accounts; Manager manages module records; Finance edits payments; Instructor edits attendance without financial/contact data; Viewer can read contacts and finances. See Help & permissions for the live matrix.'],
  'users.enabled':['Enabled','No blocks sign-in and revokes existing sessions. You cannot disable or demote the last enabled administrator.'],
  'global.season':['Selected season','Limits group, enrollment, calendar and payment lists to this teaching period. Student cards remain available across seasons. Changing the filter does not modify records.'],
  'global.asof':['As of','Date used for current debt and eligibility. Refresh retrieves a new snapshot and changes made by other operators.'],
  'global.group':['Selected group','Shows one recurring group schedule and its enrolled students. Choose a season first if the group is missing.'],
  'global.search':['Search','Filters the currently displayed records, without changing data. Clear the search to restore the full list.'],
  'metric.Active students':['Active students','Unique pupils with an active enrollment in the selected season. One pupil in two groups counts once.'],
  'metric.Enrollments':['Active enrollments','Active group memberships, not unique pupils. A pupil enrolled in two groups counts twice.'],
  'metric.Outstanding':['Outstanding','Estimated balance for uncovered elapsed lessons, at current module tariff / 5. Excludes approved waivers and cancelled lessons.'],
  'metric.Estimated outstanding':['Estimated outstanding','Sum of the displayed debtor estimates (including the current search filter), using current module price / 5 per unpaid lesson. Not a historical invoice total.'],
  'metric.Recorded payments':['Recorded payments','Sum of non-voided receipts linked to enrollments in the selected season, including payments covering future dates. Not revenue earned this month.'],
  'metric.Capacity exceptions':['Capacity exceptions','Groups whose active enrollment count exceeds configured capacity.'],
  'metric.Unique debtors':['Unique debtors','Distinct pupils with unpaid lessons in the current debtor results; one pupil may have multiple debtor enrollments.'],
  'metric.Unpaid lessons':['Unpaid lessons','Elapsed eligible dates without a payment or approved waiver. Future lessons are not yet due.'],
  'header.Coverage period':['Coverage period','Inclusive start and end dates assigned to the payment. The exact eligible lesson dates are listed separately. An interval can extend beyond the season.'],
  'header.Covered lessons':['Covered lessons','Expand the date count to see the exact eligible dates. Original credits on imported payments are historical information.'],
  'header.Unpaid period':['Unpaid period','A consecutive run of uncovered eligible dates, split at month boundaries. The endpoints are lesson dates, not necessarily the first and last calendar days of a month.'],
  'header.Estimated debt':['Estimated debt','Current group module price / 5 multiplied by unpaid lesson count. Confirm the actual amount before recording a payment.'],
  'header.Balance':['Balance','Estimated debt for this enrollment, calculated from uncovered elapsed lessons.'],
  'header.Lesson dates':['Lesson dates','Expand the count to see each unpaid scheduled lesson.'],
  'header.Google identity':['Google identity','Linked means the account has completed its first Google sign-in and its identity is bound. Not linked means authorization is configured but first sign-in has not happened.'],
  'header.UTC':['UTC','Audit timestamps use Coordinated Universal Time, not local teaching time.'],
  'status.payment':['Payment status','Recorded = covers eligible dates; Check coverage = no eligible dates; Overlap = historical payment shares eligible dates with another payment; Void = excluded from billing.'],
  'status.enrollment':['Enrollment status','Active = current membership in an active group; Planned = starts later; Ended = past its end or season end; Inactive = group inactive. Inactive alone does not waive charges.'],
  'status.paid':['Paid','An eligible lesson covered by a non-voided payment, not proof of attendance.'],
  'status.due':['Due','An elapsed eligible lesson with no payment or approved waiver. Open Debtors to resolve the gap.'],
  'status.waived':['Waived','An uncovered lesson excluded from debt by an approved non-billable period.'],
  'status.future':['Future','Uncovered lesson after the as-of date. No debt has accrued yet.'],
  'status.cancelled':['Cancelled','Lesson excluded by a school calendar exception.'],
  'status.outside':['Outside enrollment','Date falls outside the student’s membership or season.'],
  'status.unknown':['Unknown','No attendance decision recorded for this eligible date. Not the same as absent.'],
  'status.excused':['Excused','An accepted absence in the attendance ledger. Does not remove a financial obligation.']
 };
 // Workspace-level purpose and workflow guidance, separate from field-specific explanations.
 const pages={
  diagnostics:['Protected diagnostic reports','Review newly submitted reproductions, download JSON for investigation, and acknowledge or delete reports. Reports may contain private business identifiers; keep them confidential.'],
  dashboard:['Start here','Choose a season to see its current operations. Open a group for its calendar or a student for linked memberships.'],
  students:['People, not payments','Create or find a student once. Open the card to see group memberships; each enrollment has its own ledger.'],
  groups:['Schedule and capacity','Groups define recurring lessons, tariff and capacity. Open the group card for members or Calendar for its schedule.'],
  enrollments:['Connect student and group','Use one membership per student and group. Open ledger to see related records. For a transfer, close the old enrollment and create the new one.'],
  payments:['Record received money','Select the correct membership, confirm actual payment date and coverage dates, review the exact lessons, then save. Use Custom dates for a specific unpaid gap.'],
  debts:['Resolve unpaid dates','Open the unpaid lesson count to see exact dates. If authorized, use Pay this period for received money or Approve waiver for an agreed interruption.'],
  pauses:['Approve an interruption','Record a dated agreement not to charge uncovered lessons. It is separate from attendance and does not refund or extend existing payments.'],
  calendar:['Read billing coverage','Choose a group and use the legend. This grid shows financial coverage, not attendance. Open Attendance to record presence.'],
  attendance:['Record actual presence','Choose the group, then select an editable lesson cell for the student and date. Unknown means not yet recorded; future and cancelled dates are not editable.'],
  exceptions:['Cancel scheduled lessons','Use an exception for a school holiday or group cancellation, not one child’s illness. Use a non-billable period for an approved individual billing interruption.'],
  seasons:['Manage teaching periods','A season contains groups and bounds schedules. For a new school year create a new season rather than repurposing the previous one.'],
  audit:['Inspect changes','View diff shows before/after values and the actor. Use All changes to clear a record filter and Older changes to load earlier entries.'],
  users:['Control access','Allow an exact Google email and choose the least privileged role. Check the role matrix before enabling access; Viewer is not anonymized.'],
  imports:['Bring in existing records','Upload the original workbook or its five linked CSV sheets. Validate, review the report and confirm. Missing or conflicting source rows are not silently overwritten.'],
  help:['Operator handbook','Use the task guide and live role matrix. The question marks next to controls also explain their meaning in place.']
 };
 // Short instructions at the top of record editors.
 const forms={seasons:'Create a teaching period first. Its dates bound all group schedules.',students:'Create one student record. Assign swimming groups through Enrollments, not the Class field.',groups:'Set a recurring weekly schedule and capacity. A group belongs to one season.',enrollments:'Connect an existing student to a group. Dates define when lessons are eligible.',payments:'Check the student and group, actual receipt and coverage preview. To correct by voiding, change only Voided and save; record a replacement separately.',exceptions:'Cancel a scheduled date for one group or every group in the season. Individual absence belongs in Attendance or an approved waiver.',pauses:'Record a school-approved interruption for uncovered lessons. Existing payments are unchanged.',attendance:'Record presence for the chosen lesson. Attendance and financial coverage are separate.',users:'Authorize the exact account, choose a role and enable access. For local passwords ask the trusted host operator.'};
 // Role-specific first-use steps; filter destinations through the active navigation policy.
 const tasks={
  admin:[['Import existing records','imports','Upload the workbook or its five CSV sheets, validate and apply. For a new empty season use Seasons.'],['Add student records','students','Create each pupil once. Class is not the swimming group.'],['Set up groups','groups','Define the weekly schedule, capacity and tariff.'],['Enroll students','enrollments','Connect students to groups and set eligibility dates.'],['Manage billing','payments','Record receipts, then inspect Debtors and approved waivers.'],['Authorize colleagues','users','Review roles and allow Google accounts.']],
  manager:[['Import teaching records','imports','Upload the source workbook or its five CSV sheets. Validate and apply, or create records manually.'],['Create students','students','Create each pupil once, unless the data was imported.'],['Create groups','groups','Set the schedule, capacity and tariff.'],['Enroll students','enrollments','Connect each student to the right group and dates.'],['Handle payments and interruptions','debts','Review exact unpaid dates and approve justified waivers.'],['Record attendance','attendance','Choose group and lesson; mark actual presence.']],
  finance:[['Find a membership','enrollments','Open the student/group ledger to inspect historical payments.'],['Record a receipt','payments','Enter the received amount and coverage dates.'],['Resolve outstanding periods','debts','Use Pay this period; ask a manager to approve waivers.']],
  instructor:[['Find your group','groups','Select the season and group; view members and schedule.'],['Mark attendance','attendance','Select a lesson cell, choose status and save.'],['Check cancellations','exceptions','Review school cancellations; ask a manager to change the calendar.']],
  viewer:[['Find a student','students','Open a card to inspect linked memberships.'],['Review coverage','calendar','Use the group calendar and legend to understand dates.'],['Inspect outstanding periods','debts','Read exact unpaid dates; ask an authorized colleague to make changes.']]
 };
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
 function header(h,context){const key=h==='Status'?(context==='payments'?'status.payment':context==='enrollments'?'status.enrollment':''):'header.'+h;return escape(h)+tip(key)}
 // Render first-use steps for authorized destinations; retain collapse state in this page session.
 function overview(role,navs,handbook=false){return `<details class="panel guide-start" ${handbook?'':'data-start-guide'} ${handbook||startExpanded?'open':''}><summary>Start here · ${escape(role)} workflow</summary><p class="muted">Choose a task below. Question marks explain unfamiliar controls; hover, focus or tap. Open the handbook for the complete role matrix.</p><div class="guide-tasklist">${(tasks[role]||[]).filter(x=>navs.includes(x[1])).map(([title,target,body],i)=>`<div class="guide-task"><span class="guide-step">${i+1}</span><div><strong>${escape(title)}</strong><p>${escape(body)}</p></div><button type="button" data-nav="${target}">Open ${escape(target==='debts'?'Debtors':target==='users'?'Access control':target==='imports'?'Data import':target[0].toUpperCase()+target.slice(1))} →</button></div>`).join('')}</div><button type="button" data-nav="help">Open handbook &amp; role matrix →</button></details>`}
 document.addEventListener('toggle',e=>{if(e.target.matches?.('[data-start-guide]')&&e.target.isConnected)startExpanded=e.target.open},true);
 // Adapt instructions for read-only roles rather than suggesting inaccessible edits.
 function pageGuide(page,role){let [title,body]=pages[page]||['',''];const readOnly=page!=='help'&&(role==='viewer'||(role==='finance'&&page!=='payments'&&page!=='debts')||(role==='instructor'&&page!=='attendance'));
 const readCopy={students:'Open a student card to see linked memberships.',groups:'Open a group to review its members, schedule and capacity.',enrollments:'Open a membership to see its dates and available linked records.',payments:'Review recorded receipts and expand the covered date counts.',debts:'Review exact unpaid dates and estimated balances. Ask an authorized colleague to resolve them.',pauses:'Review approved interruptions and their dates. Ask a manager to approve or change a waiver.',attendance:'Choose a group and review recorded presence. Unknown means not recorded.',exceptions:'Review school or group cancellations. Ask a manager to change the calendar.',seasons:'Review the teaching periods. Ask a manager to set up new seasons.'};
 let text=readOnly&&readCopy[page]?readCopy[page]:body;
 if(readOnly&&readCopy[page])title='Review '+({students:'student records',groups:'groups',enrollments:'memberships',payments:'receipts',debts:'unpaid dates',pauses:'approved interruptions',attendance:'attendance',exceptions:'cancellations',seasons:'teaching periods'}[page]);
 if(role==='instructor'&&page==='dashboard')text='Choose a season and group. Open Attendance to record actual presence.';
 if(role==='instructor'&&page==='calendar'){title='Read the group schedule';text='Choose a group to view its schedule. Financial coverage is hidden for your role; use Attendance to record presence.';}
 if(role==='finance'&&page==='debts')text='Expand the unpaid lesson count to see exact dates. Use Pay this period for received money; ask a manager to approve a waiver.';
 return `<div class="guide-context"><div><strong>${escape(title)}</strong><p>${escape(text)}${readOnly?' <span class="guide-readonly">Read-only for your role here.</span>':''}</p></div>${page!=='help'?'<button type="button" data-nav="help">Help &amp; permissions →</button>':''}</div>`}
 function form(scope){return forms[scope]?`<p class="guide-form">${escape(forms[scope])}</p>`:''}
 // Filter practical task instructions by role and available navigation.
 function recipes(role,navs){
  const all=['admin','manager','finance','instructor','viewer'],billing=all.filter(r=>r!=='instructor'),editBilling=['admin','manager','finance'],manage=['admin','manager'];
  const entries=[
   [manage,'Import or update the source workbook','imports','Open Data import and select one saved XLSX workbook or all five named UTF-8 CSV files from the same workbook. Validate, review warnings and counts, then apply. If a conflict is reported, correct the source or reconcile the existing record before retrying.'],
   [all,'Find the correct membership','students','Open Students, search for the pupil, then open the student card. Select a linked enrollment to see its group, dates and available ledger. Use the season filter to narrow the main lists.'],
   [manage,'Set up a new pupil and group','enrollments','Create a season if needed. Create the student under Students and define the recurring group under Groups. In Enrollments select Enroll student, choose both records and enter the membership dates.'],
   [editBilling,'Record a new monthly payment','payments','Select Record payment. Choose the student/group enrollment, enter the actual receipt date and Monthly coverage. Check coverage start, month count, suggested amount and exact lesson dates. Confirm the actual received amount and save.'],
   [editBilling,'Settle an old unpaid period','debts','Find the student in Debtors. Expand the unpaid lesson count. Select Pay this period beside the relevant gap; Custom dates and the estimated amount are prefilled. Confirm the actual receipt date and amount, then save.'],
   [manage,'A pupil returns after illness','pauses','If the school approved a non-billable interruption, register the exact dates and a brief reason in Non-billable periods, or select Approve waiver for a debt gap. Record the new payment from its intended coverage start. A new payment alone does not erase earlier debt.'],
   [billing,'Understand a balance or payment','debts','Open Debtors to see each enrollment and exact unpaid dates. Open Full payment ledger to inspect all payments, covered dates and approved interruptions. Estimated debt uses current tariff / 5 per unpaid lesson.'],
   [editBilling,'Correct a receipt without deleting history','payments','Open an unvoided payment. Correct its details if appropriate. To cancel it, set Voided to Yes without changing any other field, save, then record a replacement if required. Check the ledger before retrying an uncertain submission.'],
   [['admin','manager','instructor'],'Mark attendance','attendance','Choose season and group, select the cell for the student and eligible elapsed lesson, choose the actual attendance status and save. Excused absence is not a billing waiver.'],
   [manage,'Cancel a lesson for a whole group','exceptions','Choose New exception, select the season, group (or All groups), and date. Save. The lesson is excluded from billing; the payment end date does not move.'],
   [manage,'Move a student to another group','enrollments','Edit the old enrollment and set its last eligible day. Create a membership in the new group. Payments remain attached to the original membership; resolve any remaining balance separately.'],
   [all,'A control or record is unavailable','help','Check the selected season and group, clear search, and refresh. A missing edit action can be intentional: check the live role matrix. Ask an administrator for the correct role, not another user’s password.'],
   [['admin'],'Authorize a colleague','users','Open Access control, select Allow Google account, enter the exact email and assign the minimum required role. Check the live permissions matrix. In public mode, the colleague signs in with that account.']
  ];
  return `<section class="panel helpsection" id="help-tasks"><h2>How do I…?</h2><p class="muted">Task recipes for your role. Expand a question and open the relevant workspace when ready.</p>${entries.filter(([rs,,p])=>rs.includes(role)&&navs.includes(p)).map(([,title,target,body])=>`<details class="guide-recipe"><summary>${escape(title)}</summary><p>${escape(body)}</p>${target==='help'?'':`<button type="button" data-nav="${target}">Open workspace →</button>`}</details>`).join('')}</section>`;
 }
 return {tip,close,header,overview,pageGuide,form,recipes,fields};
})();
