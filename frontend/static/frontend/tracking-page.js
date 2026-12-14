import { api, storage } from './api.js';
import { e, fa, icon, money, busy, bindCopy, bindCopyAccessible } from './ui.js';
import { showFormError, clearFieldErrors, fieldError } from './form-feedback.js';
import { normalizeDigits } from './ui.js';
import { navigate } from './router.js';

export function otpTrackPage() {
  let pending={};
  try { pending=JSON.parse(storage.get('otp:pending')) || {}; } catch {}
  const labels={receipt:'ارسال یا اصلاح رسید',answers:'اصلاح اطلاعات',group:'اصلاح گروه',details:'مشاهده اطلاعات ثبت‌نام'};
  return {
    title:'پیگیری ثبت‌نام',
    html:`<div class="container tracking-page"><div class="track-layout tracking-workspace"><section class="panel tracking-main" aria-label="پیگیری ثبت‌نام">
        <section id="public-status-step">
          <div class="tracking-form-intro"><div class="tracking-entry-icon">${icon('search')}</div><h1>پیگیری ثبت‌نام</h1><p>کد پیگیری خود را وارد کنید تا وضعیت ثبت‌نام و اقدام بعدی را مشاهده کنید.</p></div>
          <form id="public-status-form">
            <div class="form-field"><label for="tracking-code">کد پیگیری ۱۰ رقمی</label><input id="tracking-code" name="tracking_code" dir="ltr" inputmode="numeric" maxlength="10" required autocomplete="off" aria-describedby="tracking-code-help" value="${e(pending.tracking_code || '')}" placeholder="مثلاً ۰۱۲۳۴۵۶۷۸۹"></div>
            <div class="form-error" data-error role="alert" hidden></div><button type="submit" class="button button-wide">مشاهده وضعیت ثبت‌نام</button>
            <p id="tracking-code-help" class="tracking-account-note">برای مشاهده وضعیت عمومی ثبت‌نام، نیازی به ورود به حساب کاربری ندارید.</p>
          </form>
          <div id="tracking-result" role="region" aria-label="وضعیت عمومی ثبت‌نام" aria-live="polite" hidden></div>
        </section>
        <section id="ownership-step" hidden>
          <span id="ownership-code" hidden></span>
          <div id="otp-request-step" class="ownership-view"><div class="tracking-entry-icon">${icon('shield')}</div><h1 id="ownership-title">تأیید شماره موبایل</h1><p>برای حفظ امنیت اطلاعات شما، یک کد تأیید به شماره موبایل ثبت‌شده ارسال می‌کنیم.</p><form id="otp-request-form">
            <div class="form-field"><label for="tracking-mobile">شماره موبایل ثبت‌شده</label><input id="tracking-mobile" name="mobile" type="tel" dir="ltr" inputmode="tel" autocomplete="tel" required placeholder="09xxxxxxxxx"></div>
            <div class="form-error" data-error role="alert" hidden></div><button type="submit" class="button button-wide">دریافت کد تأیید</button>
          </form></div>
          <div id="otp-verify-step" class="ownership-view" hidden><div class="tracking-entry-icon">${icon('shield')}</div><h1>کد تأیید را وارد کنید</h1><p id="otp-message" role="status"></p><p class="otp-destination" id="otp-destination" dir="ltr"></p><form id="otp-verify-form">
            <div class="form-field"><label for="otp-code">کد تأیید شش‌رقمی</label><input id="otp-code" name="otp" type="text" dir="ltr" inputmode="numeric" autocomplete="one-time-code" maxlength="6" required placeholder="— — — — — —"></div>
            <div class="form-error" data-error role="alert" hidden></div><button type="submit" class="button button-wide">تأیید و ادامه</button>
          </form><div class="otp-tools"><button type="button" id="otp-resend" class="text-link" disabled>ارسال مجدد کد</button><button type="button" id="otp-edit-mobile" class="text-link">اصلاح شماره موبایل</button></div><p class="hint">کد تا دو دقیقه معتبر است.</p></div>
          <p id="otp-countdown" class="otp-countdown" role="status"></p><button type="button" id="otp-back" class="text-link tracking-new-search">بازگشت به وضعیت ثبت‌نام</button>
        </section>

      </section></div></div>`,
    bind(root) {
      bindCopyAccessible(root);
      const statusForm=root.querySelector('#public-status-form'),request=root.querySelector('#otp-request-form'),verify=root.querySelector('#otp-verify-form');
      const editMobile=root.querySelector('#otp-edit-mobile');
      const result=root.querySelector('#tracking-result'),resend=root.querySelector('#otp-resend'),back=root.querySelector('#otp-back'),counter=root.querySelector('#otp-countdown');
      let summary=null,activeCode='',action='details',challenge=null,deadline=0,statusDeadline=0,sending=false,verifying=false,looking=false,disposed=false;
      function tick() {
        const seconds=Math.max(0,Math.ceil((deadline-Date.now())/1000));
        resend.disabled=sending || verifying || seconds>0;
        request.querySelector('[type=submit]').disabled=sending || verifying || seconds>0;
        back.disabled=sending || verifying;editMobile.disabled=sending || verifying;
        const minutes=Math.floor(seconds/60), remainder=seconds%60;
        counter.textContent=seconds ? `امکان ارسال کد تا ${fa(minutes)} دقیقه و ${fa(remainder)} ثانیه دیگر` : '';
      }
      function formatRemaining(seconds) {
        const parts=[]; const days=Math.floor(seconds/86400), hours=Math.floor(seconds%86400/3600), minutes=Math.floor(seconds%3600/60), secs=seconds%60;
        if(days) parts.push(`${fa(days)} روز`); if(hours) parts.push(`${fa(hours)} ساعت`); if(minutes) parts.push(`${fa(minutes)} دقیقه`); if(secs || !parts.length) parts.push(`${fa(secs)} ثانیه`);
        return `زمان باقی‌مانده: ${parts.join('، ')}`;
      }
      function formatDeadlineDate(value) {
        const parsed=new Date(value); if(!Number.isFinite(parsed.getTime())) return '';
        return new Intl.DateTimeFormat('fa-IR',{dateStyle:'full',timeStyle:'short',timeZone:'Asia/Tehran'}).format(parsed);
      }
      function updateRegistrationDeadlineClean(){
        const left=Math.max(0,Math.ceil((statusDeadline-Date.now())/1000));
        root.querySelectorAll('[data-registration-deadline]').forEach(node=>{node.textContent=left ? `${formatRemaining(left)} · پایان مهلت: ${formatDeadlineDate(summary?.deadline)}` : 'مهلت به پایان رسیده است؛ وضعیت را دوباره بررسی کنید.';});
        if(statusDeadline && left===0) root.querySelectorAll('[data-guest-bale],[data-tracking-action="receipt"]').forEach(node=>{node.disabled=true;node.setAttribute('aria-disabled','true');});
      }
      const interval=setInterval(()=>{tick();updateRegistrationDeadlineClean();},1000);
      async function showStatus(data) {
        summary=data;
        const states={
          awaiting_initial_approval:{title:'در انتظار تأیید اولیه مسئول مسجد',text:'درخواست شما ثبت شده و در انتظار بررسی اولیه مسئول مسجد است. نتیجه پس از بررسی اعلام خواهد شد.',symbol:'clock'},
          expired_initial:{title:'مهلت بررسی به پایان رسید',text:'بررسی اولیه ثبت‌نام در مهلت تعیین‌شده انجام نشد و ظرفیت آن آزاد شد.',symbol:'cancelled'},
          expired_payment:{title:'مهلت پرداخت به پایان رسید',text:'ثبت‌نام شما در مهلت تعیین‌شده تکمیل نشد و ظرفیت آن آزاد شد.',symbol:'cancelled'},
          approved:{title:'ثبت‌نام شما نهایی شد!',text:'از همراهی شما خوشحالیم. مشتاق دیدارتان هستیم.',symbol:'check'},
          awaiting_receipt:{title:'یک قدم تا تکمیل ثبت‌نام',text:'برای نهایی شدن ثبت‌نام، یکی از روش‌های پرداخت زیر را انتخاب کنید.',symbol:'file'},
          awaiting_review:{title:'رسید پرداخت دریافت شد',text:'رسید شما در انتظار بررسی است. فعلاً نیازی به اقدام دیگری نیست.',symbol:'clock'},
          needs_correction:{title:'لطفاً ثبت‌نام خود را تکمیل کنید',text:'برای ادامه ثبت‌نام، توضیحات اعلام‌شده را مشاهده و موارد لازم را اصلاح کنید.',symbol:'news'},
          rejected:{title:'درخواست ثبت‌نام تأیید نشد',text:'برای اطلاع از علت، توضیحات مسئول ثبت‌نام را مشاهده کنید.',symbol:'rejected'},
          cancelled:{title:'ثبت‌نام شما لغو شد',text:'این ثبت‌نام دیگر فعال نیست.',symbol:'cancelled'},
        };
        const state={...(states[data.state] || {title:data.status_label,text:data.message,symbol:'clock'})};
        const fresh=pending.created && pending.tracking_code===activeCode;
        if(fresh && data.state==='approved') state.title='ثبت‌نام شما نهایی شد!';
        if(data.state==='awaiting_receipt'){state.title='یک قدم تا تکمیل ثبت‌نام';state.text=data.message;}
        if(data.bale_pending_verification){state.title='در حال بررسی پرداخت';state.text='اطلاعات پرداخت شما دریافت شده است. لطفاً تا مشخص شدن نتیجه، دوباره پرداخت نکنید.';}
        statusDeadline=data.state==='awaiting_receipt' && data.deadline ? new Date(data.deadline).getTime() : 0;
        const actions=data.state==='awaiting_receipt' ? [] : ['awaiting_receipt','needs_correction'].includes(data.state)
          ? data.actions.filter(item=>['receipt','answers','group'].includes(item.key)) : [];
        const details=data.state==='approved' || (['rejected','cancelled'].includes(data.state) && data.details_require_otp);
        const symbol=['rejected','cancelled'].includes(state.symbol)
          ? `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" aria-hidden="true"><circle cx="12" cy="12" r="9"/><path d="${state.symbol==='rejected' ? 'm9 9 6 6m0-6-6 6' : 'm6 6 12 12'}"/></svg>` : icon(state.symbol);
        result.className=`tracking-outcome outcome-${e(data.state)}`;
        result.innerHTML=`<div class="outcome-symbol">${symbol}</div><h1 tabindex="-1">${e(state.title)}</h1><p class="tracking-program">${e(data.program_title)}</p><p class="tracking-description">${e(state.text)}</p>${data.reason ? `<div class="tracking-reason"><span>دلیل اعلام‌شده</span><strong>${e(data.reason)}</strong></div>` : ''}${actions.length || details ? `<div class="inline-actions">${actions.map(item=>`<button type="button" class="button" data-tracking-action="${e(item.key)}">${data.state==='awaiting_receipt' && item.key==='receipt' ? 'ارسال رسید پرداخت' : e(item.label)}<span aria-hidden="true">←</span></button>`).join('')}${details ? '<button type="button" class="button button-outline" data-tracking-action="details">مشاهده اطلاعات ثبت‌نام</button>' : ''}</div>` : ''}`;
        if(data.state==='awaiting_receipt' && Number(data.amount)>0){
          const settings=await api('payment-settings/').catch(()=>null);
          if(settings?.bale_configured || settings?.card_enabled){
            const bale=settings?.bale_configured ? `<article class="payment-method-card payment-method-bale"><div class="payment-method-icon">${icon('card')}</div><div class="payment-method-content"><span class="payment-method-badge">پیشنهادی</span><h2>پرداخت در بله</h2><p>هزینه ثبت‌نام را در پیام‌رسان بله پرداخت کنید. پس از تأیید پرداخت، ثبت‌نام شما به‌صورت خودکار نهایی می‌شود.</p><ul><li>نیازمند ورود به اپلیکیشن بله</li><li>بدون نیاز به ارسال رسید</li></ul><button type="button" class="button button-wide" data-guest-bale>پرداخت در بله <span aria-hidden="true">←</span></button></div></article>` : '';
            const card=settings?.card_enabled ? `<article class="payment-method-card payment-method-card-bank"><div class="payment-method-icon">${icon('card')}</div><div class="payment-method-content"><h2>کارت‌به‌کارت</h2><p>مبلغ ثبت‌نام را به شماره کارت زیر واریز کنید.</p><div class="creation-bank"><span>شماره کارت مقصد</span><strong dir="ltr">${e(settings.card_number.replace(/(\d{4})(?=\d)/g,'$1 '))}</strong><p>${e(settings.card_holder)} · ${e(settings.bank_name)}</p><button type="button" class="button button-outline button-small" data-copy="${e(settings.card_number)}">کپی شماره کارت</button></div>${settings.instructions ? `<p class="payment-method-instructions">${e(settings.instructions)}</p>` : ''}<p>پس از واریز، شماره موبایل خود را تأیید کرده و تصویر رسید را ارسال کنید. ثبت‌نام شما پس از بررسی رسید نهایی خواهد شد.</p><button type="button" class="button button-outline button-wide" data-tracking-action="receipt">ارسال رسید پرداخت <span aria-hidden="true">←</span></button></div></article>` : '';
            result.insertAdjacentHTML('beforeend',`${statusDeadline ? '<p class="tracking-deadline" data-registration-deadline></p>' : ''}<section class="payment-methods" aria-label="انتخاب روش پرداخت"><div class="payment-methods-heading"><span class="small-label">مبلغ قابل پرداخت</span><strong>${money(data.amount)}</strong></div><div class="payment-method-stack">${bale}${bale && card ? '<div class="payment-method-divider" aria-hidden="true"><span>یا</span></div>' : ''}${card}</div></section>`);
            const guestBale=result.querySelector('[data-guest-bale]');
            if(guestBale) guestBale.addEventListener('click',async()=>{guestBale.disabled=true;try{const response=await api('payments/bale-start/',{method:'POST',data:{guest_grant:data.bale_guest_grant}});const target=new URL(response.redirect_url);if(target.protocol!=='https:')throw new Error('لینک بله معتبر نیست.');location.assign(target.href);}catch(error){guestBale.disabled=false;showFormError(result,error);}});
          }
        }
        if(statusDeadline){updateRegistrationDeadlineClean();}
        const receiptAction=result.querySelector('[data-tracking-action="receipt"]');
        if(receiptAction){receiptAction.classList.add('button-wide');receiptAction.firstChild.textContent='ارسال رسید پرداخت ';}
        if(pending.created && pending.tracking_code===activeCode) {
          result.insertAdjacentHTML('beforeend',`<div class="tracking-reference"><span class="small-label">کد پیگیری ثبت‌نام</span><strong class="tracking-code" dir="ltr">${e(activeCode)}</strong><button class="button button-outline button-small" type="button" data-copy="${e(activeCode)}">کپی کد پیگیری</button><p class="hint">کد پیگیری را نزد خود نگه دارید؛ بازیابی آن امکان‌پذیر نیست</p></div>`);
          if(pending.program) result.insertAdjacentHTML('beforeend',`<div class="register-another"><p>${data.state==='awaiting_receipt' ? 'ابتدا پرداخت این شرکت‌کننده را تکمیل کنید و کد پیگیری او را نگه دارید.' : 'برای شرکت‌کننده بعدی، یک فرم مستقل باز می‌شود.'}</p><a class="button button-outline" href="/programs/${encodeURIComponent(pending.program)}/register/?new=1">ثبت‌نام فرد دیگر در همین برنامه</a></div>`);
          bindCopyAccessible(result);
        }
        result.insertAdjacentHTML('beforeend','<button type="button" class="text-link tracking-new-search" data-new-search>پیگیری ثبت‌نام دیگر</button>');
        bindCopyAccessible(result);
        statusForm.hidden=true;root.querySelector('.tracking-form-intro').hidden=true;
        result.hidden=false;
        result.querySelector("h1").focus({preventScroll:true});
      }
      async function showPaymentInfo(code) {
        const settings=await api('payment-settings/').catch(()=>null);
        if(disposed || activeCode!==code || summary?.state!=='awaiting_receipt' || !settings?.card_enabled) return;
        const actions=result.querySelector('.inline-actions');if(!actions) return;
          actions.insertAdjacentHTML('beforebegin',`<section class="creation-payment"><span class="registration-pill">در انتظار پرداخت</span><div class="price">${money(pending.amount)}</div><div class="creation-bank"><span>شماره کارت مقصد</span><strong dir="ltr">${e(settings.card_number.replace(/(\d{4})(?=\d)/g,'$1 '))}</strong><p>${e(settings.card_holder)} · ${e(settings.bank_name)}</p><button type="button" class="button button-outline button-small" data-copy="${e(settings.card_number)}">کپی شماره کارت</button></div>${settings.instructions ? `<p>${e(settings.instructions)}</p>` : ''}<p class="hint">پس از واریز، تصویر یا فایل رسید خود را ارسال کنید. ثبت‌نام شما پس از بررسی و تأیید رسید نهایی خواهد شد.</p></section>`);
        bindCopyAccessible(result.querySelector('.creation-payment'));
      }
      async function lookup() {
        if(looking) return;
        looking=true;statusForm.setAttribute("aria-busy","true");busy(statusForm,true);clearFieldErrors(statusForm);result.hidden=true;
        try {
          const code=normalizeDigits(statusForm.elements.tracking_code.value.trim());
          const data=await api('registrations/public-status/',{method:'POST',data:{tracking_code:code}});
          if(disposed || normalizeDigits(statusForm.elements.tracking_code.value.trim())!==code) return;
          activeCode=code;showStatus(data);
          // Payment method cards are rendered here for every valid public tracking lookup.

        } catch(error) { if(!disposed) showFormError(statusForm,error.status===404 ? new Error('ثبت‌نامی با این کد پیگیری پیدا نشد. لطفاً کد را دوباره بررسی کنید.') : error); }
        finally { looking=false;if(!disposed){busy(statusForm,false);statusForm.removeAttribute("aria-busy");} }
      }
      function showChallenge(data) {
        challenge={...data,tracking_code:activeCode,mobile:request.elements.mobile.value.trim(),action,
          resendAt:data.resendAt || Date.now()+data.resend_after*1000,expiresAt:data.expiresAt || Date.now()+data.expires_in*1000};
        deadline=challenge.resendAt; storage.set('otp:challenge',JSON.stringify(challenge));
        root.querySelector('#otp-request-step').hidden=true;root.querySelector('#otp-verify-step').hidden=false;
          root.querySelector('#otp-message').textContent='کد تأیید به شماره موبایل شما ارسال شد.';
        const digits=normalizeDigits(challenge.mobile).replace(/[^0-9]/g,'');
        root.querySelector('#otp-destination').textContent=digits.slice(0,4)+'•••••'+digits.slice(-2);tick();verify.elements.otp.focus();
      }
      function startAction(selected) {
        if(!labels[selected] || !summary) return;
        action=selected;challenge=null;deadline=0;
        root.querySelector('#public-status-step').hidden=true;root.querySelector('#ownership-step').hidden=false;
        root.querySelector('#otp-request-step').hidden=false;root.querySelector('#otp-verify-step').hidden=true;
        root.querySelector('#ownership-title').textContent=({receipt:'تأیید موبایل برای ارسال رسید',answers:'تأیید موبایل برای اصلاح اطلاعات',group:'تأیید موبایل برای اصلاح گروه',details:'تأیید موبایل برای مشاهده اطلاعات'})[selected];root.querySelector('#ownership-code').textContent=activeCode;
        request.elements.mobile.value=pending.tracking_code===activeCode ? pending.mobile || '' : '';
        clearFieldErrors(request);clearFieldErrors(verify);verify.elements.otp.value='';tick();
        try { const previous=JSON.parse(storage.get('otp:challenge'));if(previous?.expiresAt>Date.now() && previous.tracking_code===activeCode && previous.mobile===request.elements.mobile.value) showChallenge(previous); } catch {}
        if(!challenge) request.elements.mobile.focus();
      }
      async function send(isResend=false) {
        if(sending || verifying || Date.now()<deadline) return;
        sending=true;busy(request,true);tick();
        const form=isResend ? verify : request;
        clearFieldErrors(form);
        try {
          const mobile=normalizeDigits(request.elements.mobile.value.trim());
          request.elements.mobile.value=mobile;
          const data={tracking_code:activeCode,mobile};
          if(isResend) data.challenge_id=challenge.challenge_id;
          const response=await api(`registrations/${isResend ? 'otp-resend' : 'otp-request'}/`,{method:'POST',data});
          if(disposed) return;
          pending={tracking_code:activeCode,mobile,action};
          storage.set('otp:pending',JSON.stringify(pending));
          showChallenge(response);verify.elements.otp.value='';
        } catch(error) {
          if(!disposed) {
            if(error.status===429 && error.retryAfter) {
              deadline=Date.now()+error.retryAfter*1000;
              if(challenge){challenge.resendAt=deadline;storage.set('otp:challenge',JSON.stringify(challenge));}
            }
            if(!isResend && error.status===400) {
              if(error.data?.code==='otp_contact_mismatch') {
                error.data={mobile:'شماره موبایل ثبت‌شده هنگام ثبت‌نام را وارد کنید.'};
              } else if(error.data?.detail) {
                error.data={mobile:error.data.detail};
              }
            }
            showFormError(form,error);
            if(!isResend && form.querySelector('[data-field-error]')) form.querySelector('[data-error]').hidden=true;
          }
        } finally { sending=false;if(!disposed){busy(request,false);tick();} }
      }
      statusForm.addEventListener('submit',event=>{event.preventDefault();lookup();});
      statusForm.elements.tracking_code.addEventListener('input',()=>{summary=null;result.hidden=true;});
      result.addEventListener('click',event=>{
        if(event.target.closest('[data-new-search]')) {
          summary=null;result.hidden=true;statusForm.hidden=false;root.querySelector('.tracking-form-intro').hidden=false;
          statusForm.elements.tracking_code.value='';clearFieldErrors(statusForm);
          statusForm.elements.tracking_code.focus();return;
        }
        const button=event.target.closest('[data-tracking-action]');if(button)startAction(button.dataset.trackingAction);
      });
      request.addEventListener('submit',event=>{event.preventDefault();send();});
      resend.addEventListener('click',()=>send(true));
      editMobile.addEventListener('click',()=>{
        if(sending || verifying) return;
        challenge=null;storage.remove('otp:challenge');verify.elements.otp.value='';
        root.querySelector('#otp-verify-step').hidden=true;root.querySelector('#otp-request-step').hidden=false;
        clearFieldErrors(request);clearFieldErrors(verify);request.elements.mobile.focus();tick();
      });
      verify.elements.otp.addEventListener('input',()=>{verify.elements.otp.value=normalizeDigits(verify.elements.otp.value).replace(/[^0-9]/g,'').slice(0,6);});
      verify.elements.otp.addEventListener('paste',event=>{event.preventDefault();verify.elements.otp.value=normalizeDigits(event.clipboardData.getData('text')).replace(/[^0-9]/g,'').slice(0,6);});
      verify.addEventListener('submit',async event=>{
        event.preventDefault();if(verifying || sending || !challenge) return;
        verifying=true;busy(verify,true);tick();clearFieldErrors(verify);
        try {
          const data=await api('registrations/otp-verify/',{method:'POST',data:{challenge_id:challenge.challenge_id,otp:normalizeDigits(verify.elements.otp.value.trim())}});
          if(disposed) return;
          storage.remove('otp:pending');storage.remove('otp:challenge');
          storage.set(`otp:action:${data.registration}`,action);
          navigate(`/registrations/${data.registration}/`);
        } catch(error) {if(!disposed){showFormError(verify,error);verify.elements.otp.focus();}}
        finally {verifying=false;if(!disposed){busy(verify,false);tick();}}
      });
      back.onclick=()=>{if(sending || verifying)return;root.querySelector('#ownership-step').hidden=true;root.querySelector('#public-status-step').hidden=false;deadline=0;tick();(result.querySelector('[data-tracking-action]') || result.querySelector('h1'))?.focus();};
      if(pending.tracking_code) lookup();
      return ()=>{disposed=true;clearInterval(interval);};
    },
  };
}
