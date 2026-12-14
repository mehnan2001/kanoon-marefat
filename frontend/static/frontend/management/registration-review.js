import { api, e, date, toast, go } from './shared.js';
import { showError, busy, bindCopy } from '../ui.js';

const reasons=[['invalid_receipt','رسید پرداخت نامعتبر'],['wrong_information','اطلاعات فردی اشتباه'],['wrong_group','انتخاب گروه نامناسب'],['ineligible','عدم احراز شرایط برنامه'],['other','سایر موارد']];
const historyLabels={initial_approved:'تأیید اولیه ثبت‌نام',approved:'تأیید نهایی ثبت‌نام',correct:'درخواست اصلاح اطلاعات',correct_information:'اصلاح اطلاعات',correct_receipt:'اصلاح رسید',receipt_received:'دریافت رسید پرداخت',rejected:'رد ثبت‌نام',cancelled:'لغو ثبت‌نام',created:'ثبت درخواست'};
const historyLabel=value=>historyLabels[value] || 'رویداد ثبت‌شده';
export function decisionHTML(registration) {
  return `<section class="management-card"><h2>تصمیم مدیر درباره ثبت‌نام</h2><p class="editor-note">در پیگیری عمومی فقط عنوان استاندارد دلیل نمایش داده می‌شود؛ شرح تصمیم پس از تأیید مالکیت و یادداشت داخلی فقط برای مدیر قابل مشاهده است.</p><p class="editor-note">وضعیت پرداخت مستقل است؛ رد ثبت‌نام پرداخت تأییدشده را بازپرداخت نمی‌کند و نیازمند رسیدگی مالی جداگانه است.</p><form id="registration-decision"><div class="form-field"><label for="decision-reason">دلیل اصلاح، رد یا لغو</label><select id="decision-reason" name="reason"><option value="">انتخاب دلیل</option>${reasons.map(([key,label])=>`<option value="${key}">${label}</option>`).join('')}</select></div><div class="form-field"><label for="decision-public">توضیح خصوصی برای ثبت‌نام‌کننده (پس از تأیید مالکیت)</label><textarea id="decision-public" name="public_message" maxlength="2000"></textarea></div><div class="form-field"><label for="decision-internal">یادداشت داخلی مدیر (خصوصی)</label><textarea id="decision-internal" name="internal_note" maxlength="2000"></textarea></div><fieldset><legend>بخش‌های قابل اصلاح</legend>${[['receipt','رسید پرداخت'],['answers','پاسخ‌های فرم'],['group','گروه ثبت‌نام']].map(([key,label])=>`<label class="builder-checkbox"><input type="checkbox" name="scopes" value="${key}">${label}</label>`).join('')}</fieldset><div class="form-error" data-error role="alert" hidden></div><div class="editor-actions spaced">${registration.status!=='cancelled' ? '<button type="submit" class="button" value="approve">تأیید ثبت‌نام</button><button type="submit" class="button button-outline" value="correct">درخواست اصلاح</button><button type="submit" class="button button-danger" value="reject">رد نهایی</button><button type="submit" class="button button-outline" value="cancel">لغو با دلیل</button>' : '<p>ثبت‌نام بسته شده است؛ سوابق حفظ می‌شوند.</p>'}</div></form></section>${notificationHTML(registration)}<section class="management-card"><h2>سابقه بررسی و اصلاحات</h2>${registration.review_history?.map(item=>`<details><summary>${date(item.at)} — ${e(item.action)}</summary><p>${e(item.public_message || '')}</p><p>یادداشت داخلی: ${e(item.internal_note || '—')}</p>${item.before ? `<pre style="white-space:pre-wrap;overflow-wrap:anywhere">${e(JSON.stringify({before:item.before,after:item.after},null,2))}</pre>` : ''}</details>`).join('') || '<p class="editor-note">سابقه جدیدی ثبت نشده است.</p>'}</section>`;
}
export function bindDecision(root,registration) {
  const form=root.querySelector('#registration-decision');
  if(form && registration.review_state==='awaiting_initial_approval') {
    form.querySelector('fieldset')?.remove();
    form.querySelector('button[value="correct"]')?.remove();
    form.querySelector('button[value="cancel"]')?.remove();
    const reject=form.querySelector('button[value="reject"]');
    if(reject) reject.textContent='رد ثبت‌نام';
  }
  if(form && registration.review_state==='needs_correction' && (registration.correction_scopes || []).join(',')==='receipt') {
    form.querySelectorAll('[name="scopes"]').forEach(node=>{if(node.value!=='receipt') node.closest('label')?.remove();});
    const correct=form.querySelector('button[value="correct"]');
    if(correct) correct.textContent='درخواست اصلاح رسید';
  }
  if(form && registration.initial_approved_at && ['awaiting_review','needs_correction'].includes(registration.review_state)) {
    form.querySelectorAll('[name="scopes"]').forEach(node=>{if(node.value!=='receipt') node.closest('label')?.remove();});
    form.querySelector('button[value="reject"]')?.remove();
    form.querySelector('button[value="cancel"]')?.remove();
    if(registration.review_state==='needs_correction') form.querySelector('button[value="approve"]')?.remove();
    if(registration.review_state==='awaiting_review') {
      const reject=document.createElement('button'); reject.type='submit'; reject.className='button button-danger'; reject.value='reject'; reject.textContent='رد رسید';
      form.querySelector('.editor-actions')?.append(reject);
    }
    const correct=form.querySelector('button[value="correct"]');
    if(correct) correct.textContent='درخواست اصلاح رسید';
  }
  if(form && registration.review_state==='awaiting_receipt') {
    form.querySelector('button[value="approve"]')?.remove();
  }
  if(form && registration.initial_approved_at && registration.review_state==='awaiting_receipt') {
    form.querySelectorAll('button[type="submit"]').forEach(button=>button.remove());
    form.querySelector('.editor-actions')?.replaceChildren('تا دریافت رسید، اقدام مدیریتی در این بخش فعال نیست.');
  }
  if(form && registration.review_state==='awaiting_initial_approval') {
    const approve=form.querySelector('button[value="approve"]');
    if(approve) approve.textContent='تأیید اولیه و شروع مهلت پرداخت';
  }
  form?.addEventListener('submit',async event=>{
    event.preventDefault(); const action=event.submitter.value;
    if(action==='reject' && registration.initial_approved_at && registration.review_state==='awaiting_review') {
      const payment=registration.payments?.find(item=>item.status==='pending');
      if(!payment) { showError(form,new Error('رسید در انتظار بررسی پیدا نشد.')); return; }
      busy(form,true);
      try { await api(`payments/${payment.id}/review/`,{method:'POST',data:{approve:false,note:form.elements.public_message.value || ''}}); toast('رسید رد شد و برای اصلاح آماده است.'); go(location.pathname,true); }
      catch(error) { showError(form,error); } finally { busy(form,false); }
      return;
    }
    busy(form,true);
    try {
      if(action!=='approve' && !form.elements.reason.value) throw new Error('برای این اقدام دلیل مشخص انتخاب کنید.');
      const data=Object.fromEntries(new FormData(form)); data.action=action; data.scopes=[...form.querySelectorAll('[name=scopes]:checked')].map(node=>node.value);
      await api(`registrations/${registration.id}/decision/`,{method:'POST',data});
      toast('تصمیم مدیر ثبت شد.'); go(location.pathname,true);
    } catch(error) { showError(form,error); } finally { busy(form,false); }
  });
}

function notificationHTML(registration) {
 const labels={pending:'در انتظار ارسال',sending:'در حال ارسال',sent:'ارسال‌شده',failed:'ارسال ناموفق',skipped:'ارسال نشد؛ شماره معتبر موجود نیست'};
 const events={paid_created:'درخواست پرداخت هزینه ثبت‌نام',payment_reminder:'یادآوری پایان مهلت پرداخت',payment_expired:'اطلاع‌رسانی انقضای مهلت پرداخت',free_confirmed:'تأیید خودکار',receipt_received:'دریافت رسید',approved:'تأیید مدیر',correct_receipt:'اصلاح رسید',correct_information:'اصلاح اطلاعات یا گروه',rejected:'رد نهایی',cancelled:'لغو',initial_expired:'انقضای مهلت بررسی'};
 return `<section class="management-card"><h2>اطلاع‌رسانی به ثبت‌نام‌کننده</h2><p class="editor-note">نتیجه ارسال مستقل از نتیجه ثبت‌نام است. پیام‌ها شامل پاسخ‌ها یا یادداشت داخلی نیستند.</p>${registration.notifications?.length ? registration.notifications.map(item=>`<p><strong>${e(events[item.kind] || 'اعلان ثبت‌نام')}</strong> · ${e(labels[item.status] || item.status)} · تلاش: ${item.attempts}</p>`).join('') : '<p class="editor-note">اعلانی برای این سابقه ثبت نشده است.</p>'}</section>`;
}
