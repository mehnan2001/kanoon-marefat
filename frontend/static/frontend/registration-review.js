import { api, storage } from './api.js';
import { e, date } from './ui.js';
import { navigate } from './router.js';
import { formHTML, bindForm } from './form-renderer.js';
import { toPersianDate } from './persian-date.js';
import { initialize as initializePersianPickers } from './persian-picker.js';

export function reviewStatus(registration) {
  if(['expired_initial','expired_payment'].includes(registration.review_state)) return registration.review_state;
  if(registration.status==='cancelled') return registration.review_state==='rejected' ? 'rejected' : 'cancelled';
  if(['needs_correction','awaiting_initial_approval','awaiting_receipt','awaiting_review'].includes(registration.review_state)) return registration.review_state;
  if(registration.status==='confirmed') return 'confirmed';
  return registration.payments?.some(payment=>payment.status==='pending') ? 'awaiting_review' : 'awaiting_receipt';
}
export function reviewNotice(registration) {
  return `${registration.public_message ? `<section class="panel"><h2>نتیجه بررسی مدیر</h2><p style="white-space:pre-wrap">${e(registration.public_message)}</p></section>` : ''}${registration.review_history?.length ? `<details class="panel"><summary>سوابق وضعیت ثبت‌نام</summary>${registration.review_history.filter(item=>item.public_message).map(item=>`<p>${date(item.at)} — ${e(item.public_message)}</p>`).join('')}</details>` : ''}`;
}
export function correctionHTML(registration) {
  if(registration.review_state!=='needs_correction') return '';
  const scopes=registration.correction_scopes || [];
  return `<section class="panel"><h2>اصلاح ثبت‌نام</h2><p>فقط بخش‌های مشخص‌شده توسط مدیر قابل اصلاح‌اند: ${scopes.map(key=>({receipt:'رسید پرداخت',answers:'پاسخ‌های فرم',group:'گروه ثبت‌نام'})[key]).join('، ')}</p><div id="correction-form-host"></div></section>`;
}
export function bindCorrection(root,registration) {
  const host=root.querySelector('#correction-form-host'); if(!host) return;
  const program=registration.correction_form;
  const scopes=registration.correction_scopes;
  if(scopes.length===1 && scopes[0]==='receipt') host.closest('.panel')?.querySelector('h2')?.replaceChildren('اصلاح رسید پرداخت');
  host.innerHTML=formHTML(program);
  const form=host.querySelector('form');
  form.id='correction-form';
  initializePersianPickers(form);
  form.querySelectorAll('input,select,textarea').forEach(node=>{
    if(node.name==='registration_group') node.value=registration.registration_group;
    else if(['full_name','phone','email'].includes(node.name)) node.value=registration[node.name] || '';
    else if(node.name.startsWith('answer_')) {
      const key=node.name.slice(7),value=registration.answers[key];
      if(node.type==='file') return;
      if(node.type==='checkbox') node.checked=Array.isArray(value) ? value.includes(node.value) : value===true;
      else node.value=value==null ? '' : (program.fields.find(field=>field.key===key)?.kind==='date' ? toPersianDate(String(value)) || String(value) : String(value));
    }
  });
  if(scopes.includes('receipt')) form.querySelector('.form-grid').insertAdjacentHTML('beforeend','<div class="form-field full"><label for="correction-receipt">رسید اصلاح‌شده *</label><input id="correction-receipt" type="file" name="receipt" accept=".jpg,.jpeg,.png,.webp,.pdf" required></div>');
  form.querySelectorAll('[type=submit]').forEach(button=>button.textContent='ارسال اصلاحات برای بررسی مدیر');
  return bindForm(form,program,{async onSubmit(data){
    data.delete('program'); data.delete('form_revision');
    if(!scopes.includes('answers')) data.delete('answers');
    if(scopes.includes('receipt')) {
      const file=form.elements.receipt.files[0];
      if(!file) { const error=new Error('رسید اصلاح‌شده را انتخاب کنید.'); error.data={receipt:error.message}; throw error; }
      data.set('receipt',file);
    }
    const result=await api(`registrations/${registration.id}/correction/`,{method:'POST',data});
    if(result.otp_tracking_required && result.phone!==registration.phone) {
      storage.set('otp:pending',JSON.stringify({tracking_code:result.tracking_code,mobile:result.phone}));
      storage.remove('otp:challenge'); navigate('/track/'); return;
    }
    navigate(location.pathname,{replace:true});
  }});
}
