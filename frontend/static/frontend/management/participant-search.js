import { api } from '../api.js';
import { go } from './shared.js';
import { fromPersianDate } from '../persian-date.js';

// Keep the filter controls (and IME/focus) mounted; only replace result regions.
export function bindParticipantSearch(root,onResults) {
  const form=root.querySelector('#management-filter'),input=form.elements.search;
  const results=root.querySelector('[data-participant-results]'),notice=root.querySelector('[data-participant-live]');
  let timer,controller,version=0,disposed=false,composing=false,typingEntry=false;
  input.maxLength=200;
  function loading(active) {
    results.setAttribute('aria-busy',String(active));
    notice.hidden=!active;notice.classList.remove('participant-search-error');
    notice.textContent=active ? 'در حال جست‌وجو…' : '';
  }
  function cancel() {clearTimeout(timer);controller?.abort();return ++version;}
  function parameters() {
    const query=new URLSearchParams(location.search);query.delete('page');
    for(const [name,value] of new FormData(form)) {
      let trimmed=value.trim();if(trimmed && ['date_from','date_to'].includes(name))trimmed=fromPersianDate(trimmed);if(trimmed)query.set(name,trimmed);else query.delete(name);
    }
    return query;
  }
  function valid() {
    const from=form.elements.date_from,to=form.elements.date_to;
    for(const input of [from,to]) {if(!input)continue;input.setCustomValidity(input.value && !fromPersianDate(input.value) ? 'تاریخ شمسی معتبر مانند ۱۴۰۵/۰۱/۱۵ وارد کنید.' : '');}
    if(!form.reportValidity())return false;
    if(from?.value && to?.value && fromPersianDate(from.value)>fromPersianDate(to.value)) {
      to.setCustomValidity('پایان بازه نباید قبل از شروع آن باشد.');to.reportValidity();return false;
    }
    return form.reportValidity();
  }
  function writeURL(query,typing) {
    const url=location.pathname+(query.size ? '?'+query : '');
    if(url!==location.pathname+location.search) {
      history[typing && typingEntry ? 'replaceState' : 'pushState']({},'',url);
      typingEntry=typing;
    }
  }
  async function fetchResults(query,ticket) {
    if(disposed || ticket!==version) return;
    controller=new AbortController();
    try {
      const data=await api('registrations/?'+query,{signal:controller.signal});
      if(disposed || ticket!==version || !root.isConnected) return;
      onResults(data,query);
      notice.textContent=data.count ? `${data.count.toLocaleString('fa-IR')} ثبت‌نام پیدا شد.` : 'هیچ ثبت‌نامی با این جست‌وجو و فیلترها پیدا نشد.';
    } catch(error) {
      if(disposed || ticket!==version || error.name==='AbortError') return;
      if([401,403].includes(error.status)) {results.innerHTML='';go(location.pathname+location.search,true);return;}
      results.innerHTML='';notice.classList.add('participant-search-error');notice.textContent=error.message;
    } finally {
      if(!disposed && ticket===version) {results.setAttribute('aria-busy','false');notice.hidden=false;}
    }
  }
  function update(typing=false,query=null) {
    const ticket=cancel();
    if(!valid()){loading(false);return;}
    query=query || parameters();writeURL(query,typing);loading(true);
    if(typing) timer=setTimeout(()=>fetchResults(query,ticket),300);
    else fetchResults(query,ticket);
  }
  function onInput(event) {if(!composing && !event.isComposing) update(true);}
  function startComposition() {composing=true;cancel();loading(false);}
  function endComposition() {composing=false;update(true);}
  function submit(event) {event.preventDefault();update();}
  function paginate(event) {
    const link=event.target.closest('.management-pagination a');
    if(!link || event.button!==0 || event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
    event.preventDefault();
    if(results.getAttribute('aria-busy')==='true') return;
    const query=new URLSearchParams(location.search);
    query.set('page',new URL(link.href).searchParams.get('page') || '1');
    typingEntry=false;update(false,query);
  }
  input.addEventListener('input',onInput);
  input.addEventListener('compositionstart',startComposition);
  input.addEventListener('compositionend',endComposition);
  form.addEventListener('submit',submit);results.addEventListener('click',paginate);
  return ()=>{
    disposed=true;cancel();input.removeEventListener('input',onInput);
    input.removeEventListener('compositionstart',startComposition);input.removeEventListener('compositionend',endComposition);
    form.removeEventListener('submit',submit);results.removeEventListener('click',paginate);
  };
}
