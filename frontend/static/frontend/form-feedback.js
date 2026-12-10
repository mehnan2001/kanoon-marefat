import { errorMessage } from './api.js';
import { showError } from './ui.js';

export function clearFieldErrors(form) {
  form.querySelectorAll('[data-field-error]').forEach(node => node.remove());
  form.querySelectorAll('[aria-invalid]').forEach(control => {
    control.removeAttribute('aria-invalid');
    const descriptions=(control.getAttribute('aria-describedby') || '').split(' ').filter(id => id && !id.startsWith('error-'));
    if(descriptions.length) control.setAttribute('aria-describedby',descriptions.join(' '));
    else control.removeAttribute('aria-describedby');
  });
  const summary=form.querySelector('[data-error]');
  if(summary) { summary.hidden=true; summary.textContent=''; }
}

export function fieldError(form,name,message) {
  const controls=[...form.querySelectorAll(`[name="${CSS.escape(name)}"]`)];
  if(!controls.length) return false;
  const wrapper=controls[0].closest('.form-field,.rules-acceptance');
  if(!wrapper) return false;
  let error=wrapper.querySelector('[data-field-error]');
  if(!error) {
    error=document.createElement('span'); error.className='field-error'; error.dataset.fieldError=name;
    error.id='error-'+(controls[0].id || name); wrapper.append(error);
  }
  error.textContent=message;
  controls.forEach(control => { control.setAttribute('aria-invalid','true'); control.setAttribute('aria-describedby',[(control.getAttribute('aria-describedby') || ''),error.id].filter(Boolean).join(' ')); });
  return true;
}

export function clearFieldError(form,name) {
  const controls=[...form.querySelectorAll(`[name="${CSS.escape(name)}"]`)];
  controls.forEach(control=>{
    control.removeAttribute('aria-invalid');
    const descriptions=(control.getAttribute('aria-describedby') || '').split(' ').filter(id=>id && !id.startsWith('error-'));
    if(descriptions.length) control.setAttribute('aria-describedby',descriptions.join(' ')); else control.removeAttribute('aria-describedby');
  });
  const error=form.querySelector(`[data-field-error="${CSS.escape(name)}"]`);
  error?.remove();
}

export function showFormError(form,error) {
  const details=error.data;
  if(details && typeof details==='object' && !Array.isArray(details)) {
    for(const [name,value] of Object.entries(details)) {
      if(name==='answers' && value && typeof value==='object' && !Array.isArray(value)) {
        for(const [key,messages] of Object.entries(value)) fieldError(form,key,errorMessage(messages));
      } else fieldError(form,name,errorMessage(value));
    }
  }
  showError(form,error);
  form.querySelector('[aria-invalid="true"]')?.focus();
}
