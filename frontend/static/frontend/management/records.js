import { bindParticipantSearch } from './participant-search.js';
import { DISPLAY_KINDS,contentBlock,formHTML,bindForm } from '../form-renderer.js';
import { decisionHTML, bindDecision } from './registration-review.js';
import { reviewStatus } from '../registration-review.js';
import {
  api,
  e,
  fa,
  icon,
  money,
  date,
  badge,
  pageTitle,
  table,
  pager,
  filterBar,
  bindFilters,
  allPrograms,
  registrationRows,
  paymentStateBadge,
  paymentMethod,
  paymentRows,
  go,
  confirmAction,
  toast,
  privatePreview,
  bindDownloads,
  bindImageViewer,
} from "./shared.js";
import { download } from "../api.js";
import { showError, busy, normalizeDigits } from "../ui.js";
import { toPersianDate, fromPersianDate } from '../persian-date.js';

function participantHeading(data,program) {
  return pageTitle(program ? `شرکت‌کنندگان ${program.title}` : 'ثبت‌نام‌های کانون',`${fa(data.count)} نتیجه مطابق جست‌وجو و فیلترهای فعلی`,program ? `<a class="button button-outline button-small" href="/admin/registrations/">بازگشت به فهرست برنامه‌ها</a><a class="button button-outline button-small" href="/admin/registrations/programs/${program.id}/new/">ثبت‌نام جدید</a><a class="button button-outline button-small" href="/admin/programs/${program.id}/edit/">مدیریت برنامه</a>` : '');
}
function participantStatsLegacy(data,program) {
  const stats=data.summary || {};
  const remaining=!program ? 'انتخاب برنامه' : program.registration_enabled===false ? 'بدون ثبت‌نام' : program.capacity_mode==='segmented' ? Object.values(program.group_capacities).filter(group=>group.enabled).map(group=>`${group.label}: ${fa(group.remaining)}`).join(' · ') : program.remaining_capacity==null ? 'نامحدود' : fa(program.remaining_capacity);
  const cards=[['کل ثبت‌نام‌ها',fa(stats.total || 0)],['تأییدشده',fa(stats.approved || 0)],['در انتظار بررسی',fa(stats.awaiting_review || 0)],['نیازمند اصلاح',fa(stats.needs_correction || 0)],['ظرفیت باقی‌مانده',remaining]];
  return `<section class="participant-stats" aria-label="آمار کل برنامه">${cards.map(([label,value])=>`<article class="management-card"><span>${label}</span><strong>${e(value)}</strong></article>`).join('')}</section><p class="editor-note participant-stats-note">آمار ${program ? 'کل این برنامه' : 'همه برنامه‌ها'} مستقل از فیلترهای جدول است؛ ظرفیت، ثبت‌نام‌های مؤثر را در نظر می‌گیرد.</p>`;
}
function managementPager(data) {
  if(!data.next && !data.previous) return `<div class="management-pagination"><span>نمایش ${fa(data.count || 0)} مورد</span></div>`;
  const current=Number(new URLSearchParams(location.search).get('page') || 1);
  const pageSize=Number(new URL(data.next || data.previous,location.origin).searchParams.get('page_size') || data.results?.length || 20);
  const pages=Math.max(1,Math.ceil((data.count || 0)/pageSize));
  const link=(url,label)=>{const target=new URL(url,location.origin);return `<a class="button button-outline button-small" href="${e(target.pathname+target.search)}">${label}</a>`;};
  const start=data.count ? ((current-1)*pageSize)+1 : 0, end=Math.min(current*pageSize,data.count||0);
  return `<div class="management-pagination"><span>نمایش ${fa(start)} تا ${fa(end)} از ${fa(data.count||0)} ثبت‌نام</span><span>صفحه ${fa(current)} از ${fa(pages)}</span>${data.previous ? link(data.previous,'قبلی') : '<span class="pagination-disabled">قبلی</span>'}${data.next ? link(data.next,'بعدی') : '<span class="pagination-disabled">بعدی</span>'}</div>`;
}
function participantResults(data,program) {
  const identityFields=data.identity_fields || [];
  const identityLabels={name:'نام شرکت‌کننده',mobile:'موبایل',national_id:'کد ملی'};
  return `<section class="management-card table-card participant-table">${table(['کد پیگیری',...identityFields.map(key=>identityLabels[key]),'تاریخ ثبت‌نام','گروه','وضعیت ثبت‌نام','وضعیت پرداخت','عملیات'],registrationRows(data.results,{identityFields,showProgram:!program}) || `<tr><td class="table-empty" colspan="${identityFields.length+6}">هیچ ثبت‌نامی با این جست‌وجو و فیلترها پیدا نشد.</td></tr>`,'شرکت‌کنندگان برنامه')}</section>${managementPager(data)}`;
}

/*
// Compact operational summary: keep the API projection read-only while making
// the six high-value signals visible above the list.
function participantStats(data,program) {
  const stats=data.summary || {};
  const remaining=!program ? '\u0627\u0646\u062a\u062e\u0627\u0628 \u0628\u0631\u0646\u0627\u0645\u0647' : program.registration_enabled===false ? '\u0628\u062f\u0648\u0646 \u062b\u0628\u062a\u200c\u0646\u0627\u0645' : program.capacity_mode==='segmented' ? Object.values(program.group_capacities).filter(group=>group.enabled).map(group=>`${group.label}: ${fa(group.remaining)}`).join(' \u00b7 ') : program.remaining_capacity==null ? '\u0646\u0627\u0645\u062d\u062f\u0648\u062f' : fa(program.remaining_capacity);
  const cards=[['\u06a9\u0644 \u062b\u0628\u062a\u200c\u0646\u0627\u0645\u200c\u0647\u0627',fa(stats.total||0)],['\u062f\0631 \u0627\0646\062a\0638\0627\0631 \u0628\0631\0631\0633\06cc',fa(stats.awaiting_review||0)],['\u0646\06cc\0627\0632\0645\0646\062f \u0627\0635\0644\0627\062d',fa(stats.needs_correction||0)],['\062a\0627\06cc\06cc\062f\0634\062f\0647',fa(stats.approved||0)],['\062f\0631 \0627\0646\062a\0638\0627\0631 \067e\0631\062f\0627\062e\062a',fa(stats.awaiting_payment||0)],['\0638\0631\0641\06cc\062a \0628\0627\0642\06cc\200c\0645\0627\0646\062f\0647',remaining]];
  return `<section class="participant-stats" aria-label="\062e\0644\0627\0635\0647 \u0639\0645\0644\06cc\0627\062a\06cc">${cards.map(([label,value])=>`<article class="management-card"><span>${label}</span><strong>${e(value)}</strong></article>`).join('')}</section><p class="editor-note participant-stats-note">\0627\06cc\0646 \u0634\0627\062e\0635\200c\0647\0627 \0628\0631\0627\06cc \062a\0635\0645\06cc\0645\200c\06af\06cc\0631\06cc \0633\0631\06cc\0639 \0645\062f\06cc\0631 \0645\0646\0627\0633\0628 \0627\0633\062a.</p>`;
}*/

function participantStats(data,program) {
  const stats=data.summary || {};
  const remaining=!program ? 'انتخاب برنامه' : program.registration_enabled===false ? 'بدون ثبت‌نام' : program.capacity_mode==='segmented' ? Object.values(program.group_capacities).filter(group=>group.enabled).map(group=>`${group.label}: ${fa(group.remaining)}`).join(' · ') : program.remaining_capacity==null ? 'نامحدود' : fa(program.remaining_capacity);
  const cards=[['کل ثبت‌نام‌ها',fa(stats.total||0),null],['در انتظار تأیید اولیه',fa(stats.initial ?? stats.awaiting_initial_approval ?? 0),'initial'],['در انتظار پرداخت',fa(stats.awaiting_payment||0),'awaiting_payment'],['در انتظار بررسی رسید',fa(stats.receipt_review||0),'receipt_review'],['ثبت‌نام نهایی‌شده',fa(stats.approved||0),'approved'],['نیازمند اصلاح',fa(stats.needs_correction||0),'needs_correction'],['لغوشده و منقضی‌شده',fa(stats.closed||0),'closed']];
  const active=Number(program?.active_registration_count || 0), finalCount=Number(stats.approved || 0), temporary=Math.max(0,active-finalCount);
  const groups=program?.capacity_mode==='segmented' ? Object.entries(program.group_capacities||{}).filter(([,group])=>group.enabled) : [];
  const capacityData=stats.capacity_groups || {};
  const progress=(used,total)=>total==null ? '' : `<div class="capacity-progress" role="progressbar" aria-valuemin="0" aria-valuemax="${e(total)}" aria-valuenow="${e(Math.min(used,total))}"><span style="width:${Math.min(100,total ? (used/total)*100 : 0)}%"></span></div>`;
  const groupCards=groups.map(([key,group])=>{const values=capacityData[key] || {active:group.count||0,approved:0,temporary:group.count||0};return `<article class="capacity-group-card"><h3>${e(group.label)}</h3><div class="capacity-metrics"><span>ظرفیت کل<strong>${fa(group.capacity)}</strong></span><span class="capacity-final">قطعی‌شده<strong>${fa(values.approved)}</strong></span><span class="capacity-temporary">رزرو موقت<strong>${fa(values.temporary)}</strong></span><span>باقی‌مانده<strong>${fa(group.remaining)}</strong></span></div>${progress(values.active,group.capacity)}</article>`}).join('');
  const capacityBody=groups.length ? `<div class="capacity-group-grid">${groupCards}</div>` : `<div class="capacity-metrics capacity-shared-metrics"><span>ظرفیت کل<strong>${program?.capacity==null ? 'نامحدود' : fa(program.capacity)}</strong></span><span class="capacity-final">قطعی‌شده<strong>${program?.capacity==null ? fa(finalCount) : fa(finalCount)}</strong></span><span class="capacity-temporary">رزرو موقت<strong>${program?.capacity==null ? fa(temporary) : fa(temporary)}</strong></span><span>باقی‌مانده<strong>${e(remaining)}</strong></span></div>${program?.capacity!=null ? progress(active,program.capacity) : ''}`;
  return `<section class="participant-stats participant-stats-seven" aria-label="آمار ثبت‌نام‌های برنامه">${cards.map(([label,value,stat])=>`<article class="management-card${stat && new URLSearchParams(location.search).get('stat')===stat ? ' is-active' : ''}" data-stat-card="${stat||''}" tabindex="${stat ? 0 : -1}" ${stat ? 'role="button"' : ''}><span>${label}</span><strong>${e(value)}</strong></article>`).join('')}</section><section class="management-card capacity-summary"><div class="capacity-summary-heading"><h2>${groups.length ? 'ظرفیت گروهی' : program?.capacity==null ? 'ظرفیت نامحدود' : 'ظرفیت عمومی'}</h2><p class="editor-note">مبنای محاسبه، سرویس ظرفیت برنامه است و ثبت‌نام لغوشده در آن لحاظ نمی‌شود.</p></div>${capacityBody}</section>`;
}

export async function registrationPrograms() {
  const params=new URLSearchParams(location.search), data=await api('management/registrations/programs/?'+params);
  return {title:'برنامه‌ها و ثبت‌نام‌ها',html:`<div class="management-page-heading"><div><h1>مدیریت ثبت‌نام‌ها</h1><p>${fa(data.count)} برنامه در سامانه</p></div></div><form class="management-filters" id="program-filter"><div class="filter-search">${icon('search')}<input name="search" value="${e(params.get('search')||'')}" placeholder="جست‌وجوی عنوان برنامه…" aria-label="جست‌وجوی برنامه"></div><button type="submit" class="button button-small">جست‌وجو</button>${params.get('search') ? '<a class="filter-reset" href="/admin/registrations/">حذف جست‌وجو</a>' : ''}</form><div class="registration-program-grid" data-program-grid>${data.results.map(item=>{const p=item.program,s=item.stats;const remaining=p.capacity_mode==='segmented' ? Object.values(p.group_capacities||{}).filter(group=>group.enabled).map(group=>`${group.label}: ${fa(group.remaining)}`).join(' · ') : p.remaining_capacity==null ? 'نامحدود' : fa(p.remaining_capacity);return `<article class="management-card registration-program-card"><div class="registration-program-visual">${p.poster ? `<img src="${e(p.poster)}" alt="${e(p.title)}">` : icon('book')}<span class="status-badge state-${e(p.registration_state)}">${({open:'ثبت‌نام باز',full:'ظرفیت تکمیل',closed:'بسته',ended:'پایان‌یافته',past:'برگزارشده',informational:'اطلاع‌رسانی',not_started:'هنوز شروع نشده'})[p.registration_state] || p.registration_state}</span></div><div class="registration-program-body"><h2>${e(p.title)}</h2><p class="editor-note">${fa(s.total)} سابقه ثبت‌نام · ${fa(s.action_required)} مورد نیازمند اقدام</p><div class="program-card-metrics"><span>نهایی‌شده <strong>${fa(s.approved)}</strong></span><span>ظرفیت باقی‌مانده <strong>${remaining}</strong></span></div><a class="button button-wide" href="/admin/registrations/programs/${p.id}/">مدیریت ثبت‌نام‌ها <span aria-hidden="true">←</span></a></div></article>`}).join('') || '<div class="management-card management-empty"><h2>برنامه‌ای پیدا نشد</h2><p>برنامه‌ای با این جست‌وجو وجود ندارد.</p></div>'}</div>`,bind(root){root.querySelector('#program-filter')?.addEventListener('submit',event=>{event.preventDefault();const q=new URLSearchParams();const value=new FormData(event.target).get('search')?.toString().trim();if(value)q.set('search',value);go('/admin/registrations/'+(q.size?'?'+q:''));});}};
}

export async function registrationsList(programId=null) {
  const params=new URLSearchParams(location.search);
  if(programId) {
    params.set('program',programId);
    const canonical=location.pathname+'?'+params;
    if(location.pathname+location.search!==canonical) history.replaceState({},'',canonical);
  }
  const [data,programs]=await Promise.all([api('registrations/?'+params),allPrograms()]);
  const program=programs.find(item=>String(item.id)===params.get('program'));
  return {
    title:'شرکت‌کنندگان برنامه',
    html:`<div data-participant-heading>${participantHeading(data,program)}</div>`+
      `<div data-participant-stats>${participantStats(data,program)}</div>`+
      filterBar({placeholder:'کد پیگیری یا اطلاعات هویتی تعریف‌شده در فرم…',filters:[
        ...(program ? [] : [{name:'program',label:'همه برنامه‌ها',options:programs.map(item=>[item.id,item.title])}]),
        {name:'registration_group',label:'همه گروه‌ها',options:[['women','خانم‌ها'],['men','آقایان']]},
      ]})+`<p data-participant-live class="participant-search-notice" role="status" aria-live="polite" hidden></p><div data-participant-results>${participantResults(data,program)}</div>`,
    bind(root) {
      const filters=root.querySelector('#management-filter');
      root.querySelectorAll('[data-stat-card]').forEach(card=>{
        const stat=card.dataset.statCard;
        const apply=()=>{const query=new URLSearchParams(location.search); if(stat) query.set('stat',stat); else query.delete('stat'); query.delete('review_state'); query.delete('payment_state'); query.delete('page'); go(location.pathname+(query.size?'?'+query:''));};
        card.addEventListener('click',apply); card.addEventListener('keydown',event=>{if(event.key==='Enter'||event.key===' '){event.preventDefault();apply();}});
      });
      const reviewFilter=filters?.elements.review_state;
      if(reviewFilter && !reviewFilter.querySelector('option[value="awaiting_initial_approval"]')) {
        reviewFilter.insertBefore(new Option('در انتظار تأیید اولیه','awaiting_initial_approval'), reviewFilter.options[1] || null);
      }
      filters?.querySelector('[type=submit]')?.insertAdjacentHTML('beforebegin',`<div class="participant-date-range"><div class="form-field"><label for="participants-from">از تاریخ ثبت‌نام</label><input type="text" data-persian-picker="date" readonly inputmode="none" placeholder="۱۴۰۵/۰۱/۱۵" id="participants-from" name="date_from" dir="ltr" value="${e(toPersianDate(params.get('date_from')))}"></div><div class="form-field"><label for="participants-to">تا تاریخ ثبت‌نام</label><input type="text" data-persian-picker="date" readonly inputmode="none" placeholder="۱۴۰۵/۰۱/۱۵" id="participants-to" name="date_to" dir="ltr" value="${e(toPersianDate(params.get('date_to')))}"></div><p class="field-help">تاریخ شمسی؛ بازه بر اساس ساعت ایران محاسبه می‌شود.</p></div>`);
      filters?.querySelector('[type=submit]')?.insertAdjacentHTML('beforebegin',`<select name="payment_method" aria-label="روش پرداخت"><option value="">روش پرداخت</option><option value="bale">بله</option><option value="card">کارت‌به‌کارت</option><option value="unpaid">پرداخت نشده</option></select>`);
      if(filters?.elements.payment_method) filters.elements.payment_method.value=params.get('payment_method') || '';
      filters?.querySelector('[type=submit]')?.insertAdjacentHTML('beforebegin',`<select name="page_size" aria-label="تعداد نمایش"><option value="10">۱۰ ردیف</option><option value="20">۲۰ ردیف</option><option value="50">۵۰ ردیف</option><option value="100">۱۰۰ ردیف</option></select>`);
      if(filters?.elements.page_size) { filters.elements.page_size.value=params.get('page_size') || '20'; filters.elements.page_size.addEventListener('change',()=>{const query=new URLSearchParams(location.search); query.set('page_size',filters.elements.page_size.value); query.delete('page'); go(location.pathname+'?'+query);}); }
      const dateRange=filters?.querySelector('.participant-date-range');
      if(dateRange && !dateRange.closest('details')) { const details=document.createElement('details'); details.className='participant-more-filters'; details.open=Boolean(params.get('date_from')||params.get('date_to')); details.innerHTML='<summary>فیلترهای بیشتر</summary>'; dateRange.replaceWith(details); details.append(dateRange); }
      const reset=filters?.querySelector('.filter-reset');
      if(reset && program) reset.href=location.pathname+'?program='+program.id;
      const from=filters?.elements.date_from,to=filters?.elements.date_to;
      filters?.addEventListener('submit',event=>{
        if(from.value && to.value && fromPersianDate(from.value) && fromPersianDate(to.value) && fromPersianDate(from.value)>fromPersianDate(to.value)){event.preventDefault();event.stopImmediatePropagation();to.setCustomValidity('پایان بازه نباید قبل از شروع آن باشد.');to.reportValidity();}
      });
      filters?.addEventListener('input',()=>{from?.setCustomValidity('');to?.setCustomValidity('');});
      return bindParticipantSearch(root,(next,query)=>{
        const selected=programs.find(item=>String(item.id)===query.get('program'));
        root.querySelector('[data-participant-heading]').innerHTML=participantHeading(next,selected);
        root.querySelector('[data-participant-stats]').innerHTML=participantStats(next,selected);
        root.querySelector('[data-participant-results]').innerHTML=participantResults(next,selected);
      if(reset) reset.href=selected ? location.pathname+'?program='+selected.id : '/admin/registrations/';
      });
    }
  };
}

export async function adminRegistrationCreate(programId) {
  const programs = await allPrograms();
  const program = programs.find(item => String(item.id) === String(programId));
  if (!program) throw new Error('برنامه پیدا نشد.');
  const statePanel = `<section class="management-card admin-registration-options"><h2>وضعیت ثبت‌نام</h2><div class="form-field"><label for="manager-state">وضعیت نهایی</label><select id="manager-state" name="manager_state"><option value="initial">در انتظار بررسی اولیه</option><option value="awaiting_payment">در انتظار پرداخت</option>${Number(program.price)>0 ? '<option value="paid">پرداخت دریافت شده</option>' : ''}<option value="exempt">معاف از پرداخت</option></select></div><div class="form-field" data-manager-exemption hidden><label for="exemption-reason">دلیل معافیت</label><textarea id="exemption-reason" name="exemption_reason" rows="3" maxlength="2000"></textarea></div><div data-manager-payment hidden><div class="form-grid"><div class="form-field"><label for="payment-amount">مبلغ واقعی دریافت‌شده</label><input id="payment-amount" name="payment_amount" type="number" min="1" step="1" value="${e(program.price)}"></div><div class="form-field"><label for="payment-reference">شماره پیگیری بانکی</label><input id="payment-reference" name="payment_reference" maxlength="100"></div><div class="form-field"><label for="payment-paid-at">تاریخ و زمان پرداخت</label><input id="payment-paid-at" name="payment_paid_at" type="datetime-local"></div><div class="form-field full"><label for="payment-receipt">تصویر رسید (اختیاری)</label><input id="payment-receipt" name="payment_receipt" type="file" accept="image/*,.pdf"></div><div class="form-field full"><label for="payment-note">توضیحات مدیر</label><textarea id="payment-note" name="payment_note" rows="3" maxlength="2000"></textarea></div></div></div></section>`;
  return {title:'ثبت‌نام جدید مدیر',html:pageTitle('ثبت‌نام جدید مدیر',program.title,`<a class="button button-outline" href="/admin/registrations/programs/${program.id}/">بازگشت</a>`)+`<div class="management-card"><div class="notice">این فرم فقط برای مدیران مجاز است و بدون OTP ثبت می‌شود. اعتبارسنجی ظرفیت، سن، گروه و فیلدهای فرم همچنان سمت سرور انجام می‌شود.</div>${statePanel}<div class="admin-registration-form">${formHTML(program)}</div></div>`,bind(root){
    const form=root.querySelector('#registration-form'), state=root.querySelector('#manager-state'), exemption=root.querySelector('[data-manager-exemption]'), payment=root.querySelector('[data-manager-payment]');
    const update=()=>{const value=state.value; exemption.hidden=value!=='exempt'; payment.hidden=value!=='paid';}; state.addEventListener('change',update); update();
    const cleanup=bindForm(form,program,{onSubmit:async payload=>{payload.set('manager_state',state.value); if(state.value==='exempt') payload.set('exemption_reason',root.querySelector('#exemption-reason').value); if(state.value==='paid'){for(const name of ['payment_amount','payment_reference','payment_paid_at','payment_note']){const field=root.querySelector(`[name="${name}"]`);if(field?.value)payload.set(name,field.value);} const file=root.querySelector('#payment-receipt')?.files[0];if(file)payload.set('payment_receipt',file);} const result=await api('registrations/admin-create/',{method:'POST',data:payload}); toast('ثبت‌نام مدیر با موفقیت ایجاد شد.'); go(`/admin/registrations/${result.id}/`,true);}});
    return ()=>{cleanup?.();state.removeEventListener('change',update);};
  }};
}

function answerValue(field, registration) {
  const value = registration.answers[field.key];
  if (field.kind === 'date' && value) {
    const raw=String(value).trim(), normalized=normalizeDigits(raw);
    const isJalali=/^(13|14)\d{2}[/-]\d{1,2}[/-]\d{1,2}$/.test(normalized);
    const display=isJalali ? (fromPersianDate(normalized) ? normalized : '') : toPersianDate(normalized);
    if (!display) return 'تاریخ نامعتبر';
    return e(display.replace(/\d/g,d=>'۰۱۲۳۴۵۶۷۸۹'[Number(d)]));
  }
  if (field.kind === 'date') return value ? e(toPersianDate(String(value)) || String(value)) : 'ثبت نشده';
  if (field.kind === "file") {
    const attachment = registration.attachments.findLast(
      (item) => item.field_key === field.key,
    );
    return attachment
      ? `<button type="button" class="button button-outline button-small" data-download="${e(attachment.download_url)}" data-filename="${e(attachment.original_name)}">${icon("file")}دریافت ${e(attachment.original_name)}</button>`
      : "—";
  }
  if (typeof value === "boolean") return value ? "بله" : "خیر";
  if (Array.isArray(value)) return e(value.join("، "));
  return value === undefined ? "—" : e(value);
}
export async function registrationDetails(id) {
  const registration = await api(`registrations/${id}/`);
  const identity=registration.participant_identity || {};
  const displayName=identity.name || 'اطلاعات ثبت‌نام';
  const params=new URLSearchParams(location.search),candidate=params.get('return') || '';
  const back=/^\/admin\/registrations\/(?:programs\/\d+\/)?\?(?!.*[\r\n])/.test(candidate) ? candidate : `/admin/registrations/programs/${registration.program}/`;
  const hasApproved = registration.payments.some(
    (payment) => payment.status === "approved",
  );
  return {
    title: "جزئیات ثبت‌نام",
    html:
      pageTitle(
        "جزئیات ثبت‌نام",
        registration.program_title,
        `<a class="button button-outline" href="${e(back)}">بازگشت به ثبت‌نام‌ها</a>`,
      ) +
      `<div class="management-editor-grid"><div>${decisionHTML(registration)}<section class="management-card"><div class="detail-name"><span class="person-avatar">${e(displayName.slice(0,1))}</span><div><h2>${e(displayName)}</h2><p>ثبت‌شده در ${date(registration.created_at)}</p></div></div><div class="summary-list"><div><span>کد پیگیری</span><strong dir="ltr">${e(registration.tracking_code)}</strong></div>${!registration.sms_tracking_available ? '<div class="notice">پیگیری پیامکی در دسترس نیست</div>' : ""}<div><span>برنامه</span><strong><a href="/admin/programs/${registration.program}/edit/">${e(registration.program_title)}</a></strong></div><div><span>گروه ثبت‌نام</span><strong>${({women:"خانم‌ها",men:"آقایان"})[registration.registration_group] || "—"}</strong></div>${identity.mobile!==undefined ? `<div><span>موبایل</span><strong dir="ltr">${e(identity.mobile || '—')}</strong></div>` : ''}${identity.national_id!==undefined ? `<div><span>کد ملی</span><strong dir="ltr">${e(identity.national_id || '—')}</strong></div>` : ''}<div><span>وضعیت پرداخت</span><strong>${paymentStateBadge(registration.payment_state)}</strong></div><div><span>مبلغ هنگام ثبت‌نام</span><strong>${money(registration.amount)}</strong></div><div><span>وضعیت</span><strong>${badge(reviewStatus(registration))}</strong></div></div></section><section class="management-card"><h2 class="editor-heading">پاسخ‌های فرم اختصاصی</h2>${registration.form_snapshot.length ? `<div class="snapshot-content">${registration.form_snapshot.map(field=>DISPLAY_KINDS.has(field.kind) ? contentBlock(field) : `<dl class="answer-list"><div><dt>${e(field.label)}</dt><dd>${answerValue(field,registration)}</dd></div></dl>`).join("")}</div>` : '<p class="editor-note">این ثبت‌نام فیلد اختصاصی ندارد.</p>'}</section><section class="management-card table-card"><div class="card-heading" style="padding:20px 20px 0"><h2>سوابق پرداخت</h2></div>${table(["ثبت‌نام‌کننده", "مبلغ", "روش", "وضعیت", "تاریخ", "عملیات"], paymentRows(registration.payments.map(payment=>({...payment,full_name:identity.name || registration.tracking_code}))), "سوابق پرداخت ثبت‌نام")}</section></div><aside class="editor-sidebar"><section class="management-card"><h2>وضعیت ثبت‌نام</h2>${badge(registration.status)}<p class="editor-note">ثبت‌نام پولی پس از تأیید رسید، قطعی می‌شود. ساختار فرم و مبلغ هنگام ثبت‌نام در سوابق نگهداری شده‌اند.</p>${hasApproved ? '<div class="notice notice-warning">این ثبت‌نام پرداخت تأییدشده دارد؛ رد یا لغو، نیاز به رسیدگی جداگانه بازپرداخت دارد.</div>' : ""}<a class="button button-outline button-wide spaced" href="/admin/programs/${registration.program}/form/">مشاهدهٔ فرم برنامه</a></section></aside></div>`,
    bind(root) {
      const layout=root.querySelector('.management-editor-grid');
      layout?.classList.add('registration-detail-layout');
      const main=layout?.firstElementChild, sidebar=layout?.querySelector(':scope > .editor-sidebar');
      if(layout && main && sidebar && !root.querySelector('.registration-detail-header')) {
        const header=document.createElement('section');
        header.className='registration-detail-header management-card';
        header.innerHTML=`<div class="registration-detail-header-copy"><span class="small-label">جزئیات ثبت‌نام</span><h1>${e(displayName)}</h1><p>${e(registration.program_title)}</p></div><div class="registration-detail-header-meta"><div><span>کد پیگیری</span><strong dir="ltr">${e(registration.tracking_code)}</strong></div><div>${badge(reviewStatus(registration))}</div></div>`;
        layout.parentElement?.insertBefore(header,layout);
        const statusCard=sidebar.querySelector('.management-card');
        if(statusCard) { statusCard.classList.add('registration-status-card'); main.prepend(statusCard); }
        const decisionCard=main.querySelector('#registration-decision')?.closest('.management-card');
        if(decisionCard) { decisionCard.classList.add('registration-decision-card'); sidebar.prepend(decisionCard); }
      }
      bindDecision(root,registration);
      const historyText={initial_approved:'تأیید اولیه ثبت‌نام',approved:'تأیید نهایی ثبت‌نام',correct:'درخواست اصلاح اطلاعات',correct_information:'اصلاح اطلاعات',correct_receipt:'اصلاح رسید',receipt_received:'دریافت رسید پرداخت',rejected:'رد ثبت‌نام',cancelled:'لغو ثبت‌نام',created:'ثبت درخواست',payment_reminder:'یادآوری پایان مهلت پرداخت',payment_expired:'اطلاع‌رسانی انقضای مهلت پرداخت',initial_expired:'انقضای مهلت بررسی'};
      root.querySelectorAll('details > summary').forEach(summary=>{ for(const [raw,label] of Object.entries(historyText)){ if(summary.textContent.includes(raw)) summary.textContent=summary.textContent.replace(raw,label); } });
      root.querySelectorAll('.summary-list > div').forEach(row=>{
        if(row.querySelector('span')?.textContent.includes('وضعیت پرداخت')) {
          const value=row.querySelector('strong');
          if(value) value.innerHTML=paymentStateBadge(registration.payment_presentation || registration.payment_state)+paymentMethod(registration);
        }
      });
      root.querySelectorAll('.registration-detail-layout .table-card tbody tr').forEach((row,index)=>{
        const payment=registration.payments[index];
        if(payment && row.cells[2]) row.cells[2].textContent=payment.method==='bale' ? 'بله' : payment.method==='card' ? 'کارت‌به‌کارت' : 'پرداخت آنلاین';
      });
      root.querySelectorAll('.snapshot-content .form-rules').forEach(section=>{
        if(section.closest('details')) return;
        const details=document.createElement('details'); details.className='snapshot-rules';
        const heading=section.querySelector('h3'); const summary=document.createElement('summary'); summary.textContent=`${heading?.textContent || 'قوانین'} — مشاهده متن قوانین`;
        [...section.children].filter(node=>node!==heading).forEach(node=>details.append(node));
        details.prepend(summary); section.replaceWith(details);
      });
      root.querySelectorAll('.snapshot-content [data-download]').forEach(button=>{ const name=button.dataset.filename || ''; const view=button.cloneNode(false); view.removeAttribute('data-download'); view.dataset.imagePreview=button.dataset.download; view.textContent='مشاهده تصویر'; button.textContent='دریافت فایل'; if(name) button.title=name; button.insertAdjacentElement('beforebegin',view); });
      bindImageViewer(root, download);
      if(registration.status==='confirmed' || registration.review_state==='approved') root.querySelector('#registration-decision button[value="approve"]')?.remove();
      const deadline=registration.review_state==='awaiting_receipt' ? registration.payment_deadline : null;
      if(deadline || ['expired_initial','expired_payment'].includes(registration.review_state)) {
        const card=document.createElement('section'); card.className='management-card deadline-card';
        const expired=['expired_initial','expired_payment'].includes(registration.review_state);
        card.innerHTML=expired
          ? `<h2>وضعیت انقضا</h2><p class="notice notice-warning">${registration.review_state==='expired_initial' ? 'مهلت تأیید اولیه مدیر به پایان رسیده است.' : 'مهلت ارسال رسید پرداخت به پایان رسیده است.'}</p><p class="editor-note">مهلت قبلی: ${registration.payment_deadline ? date(registration.payment_deadline) : '—'}<br>ظرفیت این ثبت‌نام آزاد شده است؛ ظرفیت فعلی برنامه در فهرست برنامه نمایش داده می‌شود.</p><div class="editor-actions"><button class="button" type="button" data-revive>احیا و تمدید مهلت</button><button class="button button-outline" type="button" data-manual-payment>ثبت پرداخت دستی</button></div>`
          : `<h2>مهلت ارسال رسید</h2><p class="deadline-remaining" data-deadline="${e(deadline)}"></p><p class="editor-note">پایان مهلت: ${date(deadline)}</p>`;
        root.querySelector('.management-editor-grid > :first-child')?.prepend(card);
        card.querySelector('[data-revive]')?.addEventListener('click', async (event) => {
          const reason = window.prompt('دلیل احیا را وارد کنید:');
          if (!reason) return;
          const hours = Number(window.prompt('مهلت جدید به ساعت:', '24'));
          if (!Number.isFinite(hours) || hours <= 0) return toast('مهلت واردشده معتبر نیست.');
          event.currentTarget.disabled = true;
          try { await api(`registrations/${id}/revive/`, {method:'POST', data:{hours, reason}}); toast('ثبت‌نام احیا شد.'); go(location.pathname, true); }
          catch (error) { toast(error.message); event.currentTarget.disabled = false; }
        });
        card.querySelector('[data-manual-payment]')?.addEventListener('click', async (event) => {
          const note = window.prompt('توضیح پرداخت دستی:');
          if (note === null) return;
          if (!window.confirm('پرداخت دستی ثبت و ثبت‌نام نهایی شود؟')) return;
          event.currentTarget.disabled = true;
          try { await api(`registrations/${id}/manual-payment/`, {method:'POST', data:{amount:registration.amount, method:'card', note}}); toast('پرداخت دستی ثبت شد.'); go(location.pathname, true); }
          catch (error) { toast(error.message); event.currentTarget.disabled = false; }
        });
        if(!expired) {
          const target=new Date(deadline).getTime(), output=card.querySelector('.deadline-remaining');
          const update=()=>{ const remaining=Math.max(0,target-Date.now()); const total=Math.floor(remaining/1000); output.textContent=remaining ? `زمان باقی‌مانده: ${fa(Math.floor(total/86400))} روز و ${fa(Math.floor(total%86400/3600))} ساعت و ${fa(Math.floor(total%3600/60))} دقیقه` : 'مهلت به پایان رسیده است؛ وضعیت را تازه‌سازی کنید.'; };
          update(); const timer=setInterval(update,1000); root.addEventListener('management:destroy',()=>clearInterval(timer),{once:true});
        }
      }
      if(registration.status==='awaiting_payment' && Number(registration.amount)>0 && !registration.payments.some(payment=>payment.status==='approved')) {
        const manual=document.createElement('section'); manual.className='management-card manual-payment-card';
        manual.innerHTML=`<h2>ثبت پرداخت دستی و تأیید نهایی</h2><p class="editor-note">مدیر می‌تواند دریافت وجه را بدون انتظار برای ارسال رسید توسط کاربر ثبت کند. این عملیات پرداخت کارت‌به‌کارت دستی ایجاد می‌کند و استعلام بله یا درگاه انجام نمی‌دهد.</p><form data-manual-payment-form><div class="form-grid"><div class="form-field"><label>مبلغ واقعی دریافت‌شده</label><input name="amount" type="number" min="1" step="1" value="${e(registration.amount)}" required></div><div class="form-field"><label>تاریخ پرداخت</label><input name="paid_at" type="datetime-local"></div><div class="form-field"><label>شماره پیگیری بانکی</label><input name="reference" maxlength="100"></div><div class="form-field full"><label>تصویر رسید (اختیاری)</label><input name="receipt" type="file" accept="image/*,.pdf"></div><div class="form-field full"><label>توضیحات مدیر</label><textarea name="note" rows="3" maxlength="2000"></textarea></div></div><div class="form-error" data-manual-error hidden role="alert"></div><button class="button" type="submit">ثبت پرداخت دستی و تأیید نهایی</button></form></section>`;
        root.querySelector('.management-editor-grid > :first-child')?.prepend(manual);
        manual.querySelector('form').addEventListener('submit',async event=>{
          event.preventDefault(); const form=event.currentTarget, button=form.querySelector('button[type=submit]');
          if(!await confirmAction('تأیید پرداخت دستی',`ثبت مبلغ ${money(registration.amount)} و نهایی‌کردن ثبت‌نام ${registration.full_name || registration.tracking_code}؟`,{label:'ثبت و نهایی‌سازی'})) return;
          button.disabled=true; form.setAttribute('aria-busy','true');
          try { const data=new FormData(form); await api(`registrations/${id}/manual-payment/`,{method:'POST',data}); toast('پرداخت دستی ثبت و ثبت‌نام نهایی شد.'); go(location.pathname,true); }
          catch(error) { const target=form.querySelector('[data-manual-error]'); target.hidden=false; target.textContent=error.message; button.disabled=false; form.removeAttribute('aria-busy'); }
        });
      }
      bindDownloads(root, download);
      root
        .querySelector("#cancel-registration")
        ?.addEventListener("click", async (event) => {
          const button = event.currentTarget;
          if (
            !(await confirmAction(
              "لغو ثبت‌نام",
              `ثبت‌نام «${registration.full_name}» در «${registration.program_title}» لغو و ظرفیت آن آزاد می‌شود.`,
              { label: "لغو ثبت‌نام", danger: true },
            ))
          )
            return;
          button.disabled = true;
          try {
            await api(`registrations/${id}/cancel/`, { method: "POST" });
            toast("ثبت‌نام لغو شد.");
            go(location.pathname, true);
          } catch (error) {
            toast(error.message);
            button.disabled = false;
          }
        });
    },
  };
}

export async function paymentsList() {
  const data = await api("payments/?" + new URLSearchParams(location.search));
  return {
    title: "پرداخت‌ها و رسیدها",
    html:
      pageTitle(
        "پرداخت‌ها و رسیدها",
        `${fa(data.count)} پرداخت مطابق فیلترهای فعلی`,
      ) +
      filterBar({
        placeholder: "نام ثبت‌نام‌کننده یا شماره پیگیری…",
        filters: [
          {
            name: "status",
            label: "همهٔ وضعیت‌ها",
            options: [
              ["pending", "در انتظار بررسی"],
              ["approved", "تأییدشده"],
              ["rejected", "ردشده"],
            ],
          },
          {
            name: "method",
            label: "همهٔ روش‌ها",
            options: [
              ["card", "کارت‌به‌کارت"],
              ["bale", "پرداخت بله"],
              ["online", "آنلاین"],
            ],
          },
        ],
      }) +
      `<section class="management-card table-card">${table(["ثبت‌نام‌کننده", "مبلغ", "روش", "وضعیت", "تاریخ", "عملیات"], paymentRows(data.results), "پرداخت‌ها و رسیدها")}</section>${pager(data)}`,
    bind: bindFilters,
  };
}

export async function paymentDetails(id) {
  const payment = await api(`payments/${id}/`);
  const canReview = payment.status === "pending" && payment.method === "card" && Boolean(payment.receipt_url);
  const paymentStatus = payment.status === "rejected" && payment.method === "bale" && payment.error_code === "replaced_by_card"
    ? '<span class="status-badge state-cancelled">لغوشده</span>' : badge(payment.status);
  return {
    title: "بررسی پرداخت",
    html:
      pageTitle(
        canReview ? "بررسی رسید پرداخت" : "جزئیات پرداخت",
        payment.full_name,
        '<a class="button button-outline" href="/admin/payments/">بازگشت به پرداخت‌ها</a>',
      ) +
      `<div class="management-editor-grid"><div><section class="management-card"><div class="card-heading"><div><h2>رسید پرداخت</h2><p>${e(payment.full_name)} · ${e(payment.program_title)}</p></div>${badge(payment.status)}</div>${payment.receipt_url ? `<div class="receipt-preview" id="receipt-preview"><p><span class="spinner"></span> در حال دریافت رسید…</p></div><button class="button button-outline button-small" type="button" data-download="${e(payment.receipt_url)}" data-filename="receipt">${icon("file")}دریافت اصل رسید</button>` : '<div class="receipt-preview"><p>برای این پرداخت، رسید بارگذاری‌شده‌ای وجود ندارد.</p></div>'}</section>${payment.reviewed_at ? `<section class="management-card"><h2>نتیجهٔ بررسی</h2><div class="summary-list"><div><span>وضعیت</span><strong>${badge(payment.status)}</strong></div><div><span>زمان بررسی</span><strong>${date(payment.reviewed_at)}</strong></div></div><p class="editor-note" style="white-space:pre-wrap">${e(payment.review_note || "توضیحی ثبت نشده است.")}</p></section>` : ""}</div><aside class="editor-sidebar"><section class="management-card"><h2>اطلاعات پرداخت</h2><div class="receipt-amount">${money(payment.amount)}</div><div class="summary-list"><div><span>روش پرداخت</span><strong>${payment.method === "card" ? "کارت‌به‌کارت" : "آنلاین"}</strong></div><div><span>ثبت‌نام‌کننده</span><strong>${e(payment.full_name)}</strong></div><div><span>برنامه</span><strong>${e(payment.program_title)}</strong></div><div><span>پیگیری بانکی</span><strong dir="ltr">${e(payment.reference || "—")}</strong></div><div><span>زمان ارسال</span><strong>${date(payment.created_at)}</strong></div>${payment.paid_at ? `<div><span>زمان واریز اعلام‌شده</span><strong>${date(payment.paid_at)}</strong></div>` : ""}</div><a href="/admin/registrations/${payment.registration}/" class="table-link spaced" style="display:block">مشاهدهٔ ثبت‌نام ←</a></section>${canReview ? `<section class="management-card"><h2>ثبت نتیجهٔ بررسی</h2><form id="payment-review"><div class="form-field"><label for="review-note">توضیح ثبت‌نام‌کننده پس از احراز مالکیت (برای رد رسید الزامی)</label><textarea id="review-note" name="note" rows="4" maxlength="2000" placeholder="توضیح برای ثبت‌نام‌کننده…"></textarea></div><p class="editor-note">تأیید رسید، ثبت‌نام را قطعی می‌کند. رد رسید، درخواست اصلاح رسید است و رد نهایی ثبت‌نام نیست؛ برای رد نهایی یا یادداشت داخلی، صفحه ثبت‌نام را باز کنید.</p><div class="form-error" data-error role="alert" hidden></div><div class="review-actions"><button class="button" type="submit" data-approve="true">تأیید رسید</button><button class="button button-danger" type="submit" data-approve="false">رد رسید</button></div></form></section>` : payment.method === "online" ? '<div class="notice">پرداخت آنلاین فقط از طریق استعلام درگاه تأیید می‌شود.</div>' : ""}</aside></div>`,
    async bind(root) {
      bindDownloads(root, download);
      const receiptDownload=root.querySelector('[data-download]');
      if(receiptDownload) { const view=receiptDownload.cloneNode(false); view.removeAttribute('data-download'); view.dataset.imagePreview=receiptDownload.dataset.download; view.textContent='مشاهده تصویر'; receiptDownload.textContent='دریافت اصل رسید'; receiptDownload.insertAdjacentElement('beforebegin',view); bindImageViewer(root, download); }
      const form = root.querySelector("#payment-review");
      form?.addEventListener("submit", async (event) => {
        event.preventDefault();
        const approve = event.submitter?.dataset.approve === "true";
        const accepted = await confirmAction(
          approve ? "تأیید رسید و ثبت‌نام" : "رد رسید",
          `${approve ? "پرداخت تأیید و ثبت‌نام قطعی می‌شود" : "رسید رد می‌شود و امکان ارسال مجدد به کاربر داده می‌شود"}. ${payment.full_name} — ${fa(Number(payment.amount))} تومان`,
          { label: approve ? "تأیید پرداخت" : "رد رسید", danger: !approve },
        );
        if (!accepted) return;
        const buttons = [...form.querySelectorAll("button")];
        buttons.forEach((button) => (button.disabled = true));
        try {
          await api(`payments/${id}/review/`, {
            method: "POST",
            data: { approve, note: form.elements.note.value.trim() },
          });
          toast(approve ? "پرداخت تأیید و ثبت‌نام قطعی شد." : "رسید رد شد.");
          go(location.pathname, true);
        } catch (error) {
          showError(form, error);
        } finally {
          buttons.forEach((button) => (button.disabled = false));
        }
      });
      if (payment.receipt_url) {
        let preview;
        try {
          preview = await privatePreview(payment.receipt_url);
          const area = root.querySelector("#receipt-preview");
          if (!area?.isConnected) {
            preview.cleanup();
            return;
          }
          area.innerHTML = preview.mime.startsWith("image/")
            ? `<img src="${e(preview.src)}" alt="رسید پرداخت ${e(payment.full_name)}">`
            : "<p>برای مشاهدهٔ فایل PDF، از دکمهٔ دریافت اصل رسید استفاده کنید.</p>";
          return preview.cleanup;
        } catch (error) {
          const area = root.querySelector("#receipt-preview");
          if (area) area.innerHTML = `<p>${e(error.message)}</p>`;
        }
      }
    },
  };
}

export async function paymentSettings() {
  const settings = await api("payment-settings/");
  return {
    title: "تنظیمات پرداخت",
    html:
      pageTitle(
        "تنظیمات پرداخت",
        "اطلاعات کارت مقصد و روش‌های دریافت وجه را مدیریت کنید.",
      ) +
      `<div class="settings-layout"><form id="payment-settings"><section class="management-card"><div class="card-heading"><h2>کارت‌به‌کارت</h2><span class="soft-pill">روش پرداخت دستی</span></div><label class="switch-row"><span><strong>دریافت رسید کارت‌به‌کارت فعال باشد</strong><small>با فعال‌بودن، مشخصات کارت مقصد برای ثبت‌نام‌های پولی نمایش داده می‌شود.</small></span><input id="card-enabled" name="card_enabled" type="checkbox" ${settings.card_enabled ? "checked" : ""}></label><div class="form-grid spaced"><div class="form-field"><label for="card-number">شماره کارت مقصد</label><input id="card-number" name="card_number" inputmode="numeric" dir="ltr" maxlength="24" value="${e(settings.card_number)}" placeholder="شماره کارت ۱۶ رقمی"></div><div class="form-field"><label for="card-holder">نام صاحب کارت</label><input id="card-holder" name="card_holder" maxlength="150" value="${e(settings.card_holder)}"></div><div class="form-field full"><label for="bank-name">نام بانک</label><input id="bank-name" name="bank_name" maxlength="100" value="${e(settings.bank_name)}"></div><div class="form-field full"><label for="payment-instructions">راهنمای واریز برای کاربران</label><textarea id="payment-instructions" name="instructions" rows="5" placeholder="توضیحات لازم برای واریز و ارسال رسید…">${e(settings.instructions)}</textarea></div></div><div class="form-error" data-error role="alert" hidden></div><div class="settings-save"><button type="submit" class="button">ذخیرهٔ تنظیمات پرداخت</button></div></section></form><section class="management-card"><div class="card-heading"><h2>درگاه آنلاین</h2><span class="status-badge ${settings.online_enabled ? "status-approved" : "state-draft"}">${settings.online_enabled ? "فعال" : "فعلاً غیرفعال"}</span></div><p class="editor-note">${settings.online_enabled ? "درگاه آنلاین برای پرداخت برنامه‌های پولی فعال است." : "پس از دریافت و اتصال درگاه، امکان پرداخت آنلاین فعال خواهد شد. در حال حاضر می‌توانید از کارت‌به‌کارت استفاده کنید."}</p></section></div>`,
    bind(root) {
      const form = root.querySelector("#payment-settings");
      form.insertAdjacentHTML("afterend", `<section class="management-card bale-settings"><div class="card-heading"><h2>پرداخت در بله</h2><span class="soft-pill">تنظیمات مرکزی</span></div><label class="switch-row"><span><strong>پرداخت بله فعال باشد</strong><small>توکن‌ها فقط از Environment Variables سرور خوانده می‌شوند و در پنل نمایش داده نمی‌شوند.</small></span><input id="bale-enabled" type="checkbox" ${settings.bale_enabled ? "checked" : ""}></label><label class="switch-row"><span><strong>حالت آزمایشی</strong><small>برای توسعه از توکن آزمایشی رسمی بله استفاده کنید.</small></span><input id="bale-test-mode" type="checkbox" ${settings.bale_test_mode ? "checked" : ""}></label><div class="form-field"><label for="bale-username">نام کاربری بازوی واحد</label><input id="bale-username" dir="ltr" value="${e(settings.bale_username || "")}" maxlength="100"></div></section>`);
      form.addEventListener("submit", async (event) => {
        event.preventDefault();
        busy(form, true);
        try {
          const data = Object.fromEntries(new FormData(form));
          data.card_enabled = root.querySelector("#card-enabled").checked;
          data.bale_enabled = root.querySelector("#bale-enabled").checked;
          data.bale_test_mode = root.querySelector("#bale-test-mode").checked;
          data.bale_username = root.querySelector("#bale-username").value.trim();
          data.card_number = normalizeDigits(data.card_number).replace(
            /[\s-]/g,
            "",
          );
          if (
            data.card_enabled &&
            (!/^\d{16}$/.test(data.card_number) || !data.card_holder.trim())
          )
            throw new Error(
              "برای فعال‌کردن، شماره کارت ۱۶ رقمی و نام صاحب کارت را وارد کنید.",
            );
          await api("payment-settings/", { method: "PUT", data });
          toast("تنظیمات پرداخت ذخیره شد.");
        } catch (error) {
          showError(form, error);
        } finally {
          busy(form, false);
        }
      });
    },
  };
}
