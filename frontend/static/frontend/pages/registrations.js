import { otpTrackPage } from '../tracking-page.js';
import { reviewStatus, reviewNotice, correctionHTML, bindCorrection } from '../registration-review.js';
import { api, storage, token, download, currentUser } from "../api.js";
import {
  e,
  fa,
  icon,
  money,
  date,
  pageHeading,
  empty,
  pagination,
  statusBadge,
  busy,
  normalizeDigits,
  bindCopy,
  toast,
} from "../ui.js";
import { navigate } from "../router.js";
import { programSummary, registrationAvailability } from "./catalog.js";
import { loginRequired } from "./auth.js";
import { toPersianDate, fromPersianDate } from "../persian-date.js";

import { formHTML, bindForm, DISPLAY_KINDS, contentBlock } from "../form-renderer.js";
import { showFormError as showError, clearFieldErrors } from "../form-feedback.js";

let registrationAssets;
function ensureRegistrationAssets() {
  if (registrationAssets) return registrationAssets;
  const addStyle = href => new Promise(resolve => {
    if (document.querySelector(`link[data-registration-style="${href}"]`)) return resolve();
    const link = document.createElement('link');
    link.rel = 'stylesheet'; link.href = href; link.dataset.registrationStyle = href;
    link.onload = link.onerror = resolve; document.head.append(link);
  });
  registrationAssets = Promise.all([
    addStyle('/static/frontend/form-renderer.css'),
    addStyle('/static/frontend/persian-picker.css'),
    import('../persian-picker.js'),
  ]);
  return registrationAssets;
}

export async function registerPage(id) {
  const program = await api(`programs/${id}/`),
    closed = registrationAvailability(program);
  if (closed)
    return {
      title: "ثبت‌نام برنامه",
      html:
        pageHeading("ثبت‌نام برنامه", "", [
          ["برنامه‌ها", "/programs/"],
          [program.title, `/programs/${program.id}/`],
          ["ثبت‌نام"],
        ]) +
        `<div class="container page-content">${empty("ثبت‌نام در دسترس نیست", closed, `<a class="button button-outline" href="/programs/${program.id}/">بازگشت به برنامه</a>`)}</div>`,
    };
  if (program.login_required && !token())
    return loginRequired(`/programs/${program.id}/register/`);
  const user = currentUser();
  const attemptName=`registration-attempt:${id}`;
  const params=new URLSearchParams(location.search);
  let attempt;
  try {attempt=JSON.parse(storage.get(attemptName));} catch {}
  if(params.get('new')==='1' || !attempt || attempt.completed) {
    attempt={key:crypto.randomUUID(),completed:false};storage.set(attemptName,JSON.stringify(attempt));
  }
  if(params.has('new')) {params.delete('new');history.replaceState({},'',location.pathname+(params.size ? '?'+params : ''));}
  return {
    title: `ثبت‌نام ${program.title}`,
    html:
      pageHeading("ثبت‌نام در برنامه مسجدالمهدی (عج)", program.title, [
        ["برنامه‌ها", "/programs/"],
        [program.title, `/programs/${program.id}/`],
        ["ثبت‌نام"],
      ]) +
      `<div class="container page-content detail-grid registration-layout"><section class="panel registration-form-panel"><div class="registration-form-heading"><h2>فرم ثبت‌نام</h2><span class="price">${money(program.price)}</span></div><p class="hint">تکمیل فیلدهای ستاره‌دار الزامی است. لطفاً اطلاعات را با دقت وارد کنید.</p>${!token() ? '<div class="notice">می‌توانید بدون ایجاد حساب کاربری ثبت‌نام کنید. پس از ثبت اطلاعات، کد پیگیری خود را نگه دارید.</div>' : ""}${formHTML(program, { user })}</section>${programSummary(program, { action: false })}</div>`,
    bind(root) {
      ensureRegistrationAssets();
      return bindForm(root.querySelector("#registration-form"),program,{
        async onSubmit(data) {
          data.set('submission_key',attempt.key);
          const result=await api("registrations/",{method:"POST",data});
          attempt.completed=true;storage.set(attemptName,JSON.stringify(attempt));
          storage.remove('otp:challenge');
          storage.set('otp:pending',JSON.stringify({tracking_code:result.tracking_code,mobile:result.phone,created:true,amount:result.amount,program:program.id}));
          storage.set(`program-registration:${program.id}`,result.id);
          navigate('/track/');
        }
      });
    },
  };
}

export function trackPage() { return otpTrackPage(); }

function answerDisplay(field, value, registration) {
  if (field.kind === "file") {
    const attachment = registration.attachments.findLast(
      (item) => item.field_key === field.key,
    );
    return attachment
      ? `<button type="button" class="button button-outline button-small" data-download="${e(attachment.download_url)}" data-filename="${e(attachment.original_name)}">${icon("file")} دریافت ${e(attachment.original_name)}</button>`
      : "—";
  }
  if (field.kind === "acceptance") return value === true ? "قوانین پذیرفته شد" : "پذیرفته نشده";
  if (field.kind === "date") {
    const raw = String(value ?? "").trim();
    const jalali = raw.match(/^[۰-۹٠-٩0-9]{4}[/-][۰-۹٠-٩0-9]{1,2}[/-][۰-۹٠-٩0-9]{1,2}$/);
    if (jalali) {
      const iso = fromPersianDate(raw);
      return iso ? e(toPersianDate(iso)) : "—";
    }
    const iso = raw.match(/^\d{4}-\d{2}-\d{2}$/) ? raw : null;
    return iso ? e(toPersianDate(iso)) : "—";
  }
  if (typeof value === "boolean") return value ? "بله" : "خیر";
  if (Array.isArray(value)) return e(value.join("، "));
  return value === undefined ? "—" : e(value);
}
function receiptForm(registration, settings) {
  if (!settings)
    return '<div class="notice notice-warning">اطلاعات پرداخت در دسترس نیست. برای تلاش مجدد، صفحه را تازه کن.</div>';
  let html = "";
  if (settings.card_enabled) {
    html += `<div class="payment-card"><span class="small-label">شماره کارت مقصد</span><div class="bank-card-number">${e(settings.card_number.replace(/(\d{4})(?=\d)/g, "$1 "))}</div><div class="card-holder"><span>${e(settings.card_holder)}</span><span>${e(settings.bank_name)}</span></div><button type="button" class="text-link spaced" data-copy="${e(settings.card_number)}" style="border:0;background:none;padding:0">کپی شماره کارت</button></div>${settings.instructions ? `<div class="notice" style="white-space:pre-wrap">${e(settings.instructions)}</div>` : ""}<p class="hint">پس از واریز مبلغ ثبت‌نام، تصویر یا فایل رسید خود را ارسال کنید. ثبت‌نام شما پس از بررسی و تأیید رسید نهایی خواهد شد.</p><form id="receipt-form" class="spaced"><div class="form-grid"><div class="form-field full"><label for="receipt">تصویر یا فایل رسید پرداخت <span class="required">*</span></label><input id="receipt" name="receipt" type="file" required accept=".png,.jpg,.jpeg,.webp,.pdf"><span class="field-help">تصویر یا PDF، حداکثر ۵ مگابایت</span></div><div class="form-field full"><label for="reference">شماره پیگیری بانکی <span class="muted">(اختیاری)</span></label><input id="reference" name="reference" dir="ltr" maxlength="100" placeholder="شماره پیگیری درج‌شده روی رسید"></div></div><div class="form-error" data-error role="alert" hidden></div><button type="submit" class="button button-wide spaced">ارسال رسید پرداخت <span aria-hidden="true">←</span></button></form>`;
  }
  if (!settings.card_enabled && !settings.online_enabled)
    html +=
      '<div class="notice notice-warning">روش پرداخت این برنامه هنوز فعال نشده است. اطلاعات ثبت‌نامت ذخیره شده؛ بعداً با همین کد پیگیری به این صفحه برگرد.</div>';
  html += '<a class="text-link payment-back-link" href="/track/">بازگشت به انتخاب روش پرداخت</a>';
  return html;
}
export async function registrationDetail(id) {
  let registration;
  try {
    registration = await api(`registrations/${id}/`);
  } catch (error) {
    if ([401, 403].includes(error.status))
      return {
        title: "پیگیری ثبت‌نام",
        html:
          pageHeading("اطلاعات ثبت‌نام", "این صفحه خصوصی است.", [["ثبت‌نام"]]) +
          `<div class="container page-content">${empty("برای مشاهده جزئیات خصوصی، تأیید مالکیت لازم است", "وضعیت عمومی با کد پیگیری در دسترس است؛ جزئیات و اقدامات خصوصی نیازمند احراز مالکیت هستند.", '<div class="inline-actions" style="justify-content:center"><a href="/track/" class="button">مشاهده وضعیت با کد پیگیری</a></div>')}</div>`,
      };
    throw error;
  }
  const created = storage.get(`created:${id}`);
  storage.remove(`created:${id}`);
  const payments = registration.payments || [],
    pending = payments.find((p) => p.status === "pending");
  const pendingCard = payments.find((p) => p.status === "pending" && p.method === "card");
  const settings =
    registration.status === "awaiting_payment"
      ? await api("payment-settings/").catch(() => null)
      : null;
  const progress = registration.status === "cancelled" ? "" : `<ol class="registration-progress" aria-label="مراحل ثبت‌نام"><li class="done"><span>۱</span>ثبت اطلاعات</li><li class="${reviewStatus(registration) === "confirmed" ? "done" : "current"}"><span>۲</span>${Number(registration.amount) > 0 ? "پرداخت و بررسی" : "بررسی ثبت‌نام"}</li><li class="${reviewStatus(registration) === "confirmed" ? "done" : ""}"><span>۳</span>تأیید نهایی</li></ol>`;
  let state=reviewStatus(registration);
  const financialEvidence=payments.some(p=>p.status==='approved' ||
    (p.status==='pending' && (p.method==='online' || (p.method==='card' && p.receipt_url) ||
      (p.method==='bale' && (p.external_transaction_id || ['awaiting_bale_inquiry','inquiry_failed_or_mismatch'].includes(p.error_code))))));
  if(state==='awaiting_receipt' && registration.payment_deadline && new Date(registration.payment_deadline).getTime() <= Date.now() && !financialEvidence) state='expired_payment';
  const tokenPanel=`<section class="panel tracking-reference"><h2>کد پیگیری ثبت‌نام</h2><strong class="tracking-code" dir="ltr">${e(registration.tracking_code)}</strong><button class="button button-outline button-small" type="button" data-copy="${e(registration.tracking_code)}">کپی کد پیگیری</button><p class="hint">کد پیگیری را نزد خود نگه دارید.</p><a href="/track/" class="text-link">بازگشت به پیگیری ثبت‌نام</a><div class="register-another"><p>${state==='awaiting_receipt' ? 'ابتدا پرداخت این شرکت‌کننده را تکمیل کنید و کد پیگیری او را نگه دارید.' : 'برای شرکت‌کننده بعدی یک فرم تازه باز کنید.'}</p><a class="button button-outline" href="/programs/${registration.program}/register/?new=1">ثبت‌نام فرد دیگر در همین برنامه</a></div></section>`;

  const outcomes={confirmed:['ثبت‌نام شما نهایی شد!','از همراهی شما خوشحالیم. مشتاق دیدارتان هستیم.'],awaiting_receipt:['یک قدم تا تکمیل ثبت‌نام','برای نهایی شدن ثبت‌نام، روش پرداخت خود را انتخاب کنید.'],awaiting_review:[pending?.method==='card' && registration.review_history?.at(-1)?.action==='receipt_submitted' ? 'رسید پرداخت دریافت شد' : 'در حال بررسی پرداخت','رسید پرداخت شما دریافت شد و در انتظار بررسی مسئول ثبت‌نام است.'],needs_correction:['لطفاً ثبت‌نام خود را تکمیل کنید','برای ادامه ثبت‌نام، توضیحات اعلام‌شده را مشاهده و موارد لازم را اصلاح کنید.'],rejected:['درخواست ثبت‌نام تأیید نشد','برای اطلاع از علت، توضیحات مسئول ثبت‌نام را مشاهده کنید.'],cancelled:['ثبت‌نام شما لغو شد','این ثبت‌نام دیگر فعال نیست.']};
  outcomes.awaiting_initial_approval=['در انتظار بررسی ثبت‌نام','درخواست شما ثبت شده است. نتیجه بررسی از طریق پیامک و صفحه پیگیری اعلام خواهد شد.'];
  outcomes.expired_initial=['مهلت بررسی به پایان رسید','بررسی اولیه ثبت‌نام در مهلت تعیین‌شده انجام نشد و ظرفیت آن آزاد شد.'];
  outcomes.expired_payment=['مهلت پرداخت به پایان رسید','مهلت پرداخت به پایان رسیده است؛ آزادسازی ظرفیت پس از پردازش سامانه انجام می‌شود.'];
  const [headline,description]=outcomes[state] || outcomes.awaiting_review;
  const outcome=`<section class="outcome-card outcome-${e(state)}" role="status"><div class="outcome-symbol">${icon(state==='confirmed' ? 'check' : 'clock')}</div><div><span class="small-label">${e(registration.program_title)}</span><h2>${e(headline)}</h2><p>${e(description)}</p></div></section>`;
  const paymentAction=state==='awaiting_receipt' && Number(registration.amount)>0 ? `<section class="panel payment-action"><div class="payment-action-heading"><div><span class="small-label">مرحله پرداخت</span><h2>پرداخت کارت‌به‌کارت</h2></div><strong class="price">${money(registration.amount)}</strong></div>${receiptForm(registration,settings)}</section>` : '';

  return {
    title: "وضعیت ثبت‌نام",
    html:
      pageHeading("مسیر ثبت‌نام شما", registration.program_title, [
        ["برنامه‌ها", "/programs/"],
        ["وضعیت ثبت‌نام"],
      ]) +
      `<div class="container page-content registration-status-page">${progress}${created ? `<div class="notice notice-success">${registration.status === "confirmed" ? "ثبت‌نام شما نهایی شد. خوشحالیم که همراه شما هستیم." : "اطلاعات ثبت‌نام شما ثبت شد. برای نهایی شدن، مرحله پرداخت را تکمیل کنید."}</div>` : ""}<div class="detail-grid"><div>${outcome}${paymentAction}${reviewNotice(registration)}${correctionHTML(registration)}<section class="panel"><div class="section-heading" style="margin-bottom:10px"><h2>خلاصه ثبت‌نام</h2>${statusBadge(reviewStatus(registration))}</div><div class="summary-list"><div><span>برنامه</span><strong>${e(registration.program_title)}</strong></div>${registration.registration_group ? `<div><span>گروه ثبت‌نام</span><strong>${({women:"خانم‌ها",men:"آقایان"})[registration.registration_group] || "—"}</strong></div>` : ""}${registration.full_name ? `<div><span>ثبت‌نام‌کننده</span><strong>${e(registration.full_name)}</strong></div>` : ""}${registration.phone ? `<div><span>شماره تماس</span><strong dir="ltr">${e(registration.phone)}</strong></div>` : ""}${registration.email ? `<div><span>ایمیل</span><strong dir="ltr">${e(registration.email)}</strong></div>` : ""}<div><span>تاریخ ثبت‌نام</span><strong>${date(registration.created_at)}</strong></div><div><span>مبلغ ثبت‌نام</span><strong>${money(registration.amount)}</strong></div></div><button type="button" class="button button-outline button-small spaced" id="refresh-status">بررسی دوباره وضعیت</button></section>${registration.form_snapshot.length ? `<section class="panel"><h2>پاسخ‌های ثبت‌شده</h2><div class="snapshot-content">${registration.form_snapshot.map((field) => DISPLAY_KINDS.has(field.kind) ? contentBlock(field) : `<dl class="answer-list"><div><dt>${e(field.label)}</dt><dd>${answerDisplay(field, registration.answers[field.key], registration)}</dd></div></dl>`).join("")}</div></section>` : ""}${payments.length ? `<section class="panel"><h2>سوابق پرداخت</h2>${payments.map((payment) => `<div class="payment-attempt"><div><span>${payment.method === "card" ? "کارت‌به‌کارت" : payment.method === "bale" ? "پرداخت در بله" : "پرداخت آنلاین"}</span>${statusBadge(payment.status)}</div><p>${date(payment.created_at)} · ${money(payment.amount)}</p>${payment.review_note ? `<p>توضیح بررسی: ${e(payment.review_note)}</p>` : ""}${payment.reference ? `<p>پیگیری بانکی: ${e(payment.reference)}</p>` : ""}${payment.receipt_url ? `<button type="button" class="button button-outline button-small spaced" data-download="${e(payment.receipt_url)}" data-filename="receipt">دریافت رسید</button>` : ""}${payment.method === "online" && payment.status === "pending" ? `<button type="button" class="button button-outline button-small spaced" data-verify="${payment.id}">استعلام پرداخت آنلاین</button>` : ""}</div>`).join("")}</section>` : ""}</div><aside class="detail-sidebar">${tokenPanel}</aside></div></div>`,
    bind(root) {
      const correctionCleanup=bindCorrection(root,registration);
      const deadline=state==='awaiting_receipt' ? registration.payment_deadline : null;
      if(deadline){
        const node=document.createElement('p'); node.className='notice tracking-deadline'; node.setAttribute('role','status');
        const outcomeNode=root.querySelector('.outcome-card'); outcomeNode?.append(node);
        const target=new Date(deadline).getTime();
        const update=()=>{const left=Math.max(0,Math.ceil((target-Date.now())/1000));node.textContent=left ? `زمان باقی‌مانده: ${fa(Math.floor(left/86400))} روز، ${fa(Math.floor(left%86400/3600))} ساعت، ${fa(Math.floor(left%3600/60))} دقیقه و ${fa(left%60)} ثانیه` : 'مهلت به پایان رسیده است؛ وضعیت را دوباره بررسی کنید.';};
        update(); const timer=setInterval(update,1000); root.addEventListener('registration:destroy',()=>clearInterval(timer),{once:true});
      }
      const requestedAction=storage.get(`otp:action:${id}`);
      storage.remove(`otp:action:${id}`);
      if(requestedAction) requestAnimationFrame(()=>{
        if(!root.isConnected) return;
        const target=requestedAction==='receipt' ? root.querySelector('#correction-receipt, #receipt')
          : requestedAction==='group' ? root.querySelector('#correction-form #registration-group')
          : requestedAction==='answers' ? root.querySelector('#correction-form [name^="answer_"]') : null;
        target?.scrollIntoView({block:'center',behavior:'smooth'});target?.focus({preventScroll:true});
      });
      bindCopy(root);
      root
        .querySelector("#refresh-status")
        .addEventListener("click", () =>
          navigate(location.pathname, { replace: true }),
        );
      root.querySelectorAll("[data-download]").forEach((button) =>
        button.addEventListener("click", async () => {
          button.disabled = true;
          try {
            await download(
              button.dataset.download,
              button.dataset.filename,
            );
          } catch (error) {
            toast(error.message);
          } finally {
            button.disabled = false;
          }
        }),
      );
      root.querySelectorAll("[data-verify]").forEach((button) =>
        button.addEventListener("click", async () => {
          button.disabled = true;
          try {
            await api(`payments/${button.dataset.verify}/online-verify/`, {
              method: "POST",
            });
            navigate(location.pathname, { replace: true });
          } catch (error) {
            toast(error.message);
          } finally {
            button.disabled = false;
          }
        }),
      );
      const receipt = root.querySelector("#receipt-form");
      if (receipt)
        receipt.addEventListener("submit", async (event) => {
          event.preventDefault();
          busy(receipt, true);
          try {
            const data = new FormData(receipt);
            const file = data.get("receipt");
            if (file.size > 5 * 1024 * 1024)
              throw new Error("حجم رسید باید حداکثر ۵ مگابایت باشد.");
            data.set("registration", id);
            data.set("reference", normalizeDigits(data.get("reference")));
            await api("payments/card-receipts/", {
              method: "POST",
              data,
            });
            toast("رسید پرداخت شما دریافت شد.");
            navigate(location.pathname, { replace: true });
          } catch (error) {
            showError(receipt, error);
          } finally {
            busy(receipt, false);
          }
        });
      const online = root.querySelector("#online-form");
      if (online)
        online.addEventListener("submit", async (event) => {
          event.preventDefault();
          busy(online, true);
          try {
            const result = await api("payments/online-start/", {
              method: "POST",
              data: { registration: id },
            });
            const redirect = new URL(result.redirect_url);
            if (redirect.protocol !== "https:")
              throw new Error("آدرس درگاه معتبر نیست.");
            location.assign(redirect.href);
          } catch (error) {
            showError(online, error);
            busy(online, false);
          }
        });
      const baleForm = root.querySelector("#bale-form");
      if (baleForm)
        baleForm.addEventListener("submit", async (event) => {
          event.preventDefault(); busy(baleForm, true);
          try {
            const result = await api("payments/bale-start/", { method: "POST", data: { registration: id } });
            const redirect = new URL(result.redirect_url);
            if (redirect.protocol !== "https:") throw new Error("لینک بله معتبر نیست.");
            location.assign(redirect.href);
          } catch (error) { showError(baleForm, error); busy(baleForm, false); }
        });
      return correctionCleanup;
    },
  };
}

export async function accountPage() {
  if (!token()) return loginRequired();
  const params = new URLSearchParams(location.search);
  params.set("mine", "1");
  const data = await api("registrations/?" + params);
  return {
    bind(root) {
      root.querySelectorAll('[data-owner-track]').forEach(link=>link.addEventListener('click',event=>{
        event.preventDefault();storage.set('otp:pending',JSON.stringify({tracking_code:link.dataset.ownerTrack}));navigate('/track/');
      }));
    },
    title: "ثبت‌نام‌های من",
    html:
      pageHeading(
        "ثبت‌نام‌های من",
        "ثبت‌نام‌های شما در برنامه‌های مسجدالمهدی (عج).",
        [["حساب کاربری"]],
      ) +
      `<section class="container page-content">${data.results.length ? `<div class="account-list">${data.results.map((registration) => `<article class="registration-row"><div><h3>${e(registration.program_title)}</h3><p>${registration.full_name ? e(registration.full_name)+" · " : ""}${date(registration.created_at)}</p></div><div class="row-actions">${statusBadge(reviewStatus(registration))}<a class="button button-outline button-small" href="/track/" data-owner-track="${e(registration.tracking_code)}">جزئیات و پرداخت <span>←</span></a></div></article>`).join("")}</div>` : empty("هنوز در برنامه‌ای ثبت‌نام نکرده‌اید", "برنامه‌های مسجدالمهدی (عج) را ببینید و در صورت تمایل در آن‌ها ثبت‌نام کنید.", '<a class="button" href="/programs/">مشاهده برنامه‌ها</a>')}${pagination(data)}</section>`,
  };
}
