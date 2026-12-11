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
      pageHeading("ثبت‌نام در برنامهٔ کانون", program.title, [
        ["برنامه‌ها", "/programs/"],
        [program.title, `/programs/${program.id}/`],
        ["ثبت‌نام"],
      ]) +
      `<div class="container page-content detail-grid registration-layout"><section class="panel registration-form-panel"><div class="registration-form-heading"><h2>فرم ثبت‌نام</h2><span class="price">${money(program.price)}</span></div><p class="hint">فیلدهای ستاره‌دار ضروری‌اند. اطلاعات را با دقت وارد کن.</p>${!token() ? '<div class="notice">می‌توانی مهمان ثبت‌نام کنی؛ بعد از ثبت، کد پیگیری‌ات را نگه دار.</div>' : ""}${formHTML(program, { user })}</section>${programSummary(program, { action: false })}</div>`,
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
  if (typeof value === "boolean") return value ? "بله" : "خیر";
  if (Array.isArray(value)) return e(value.join("، "));
  return value === undefined ? "—" : e(value);
}
function receiptForm(registration, settings) {
  if (!settings)
    return '<div class="notice notice-warning">اطلاعات پرداخت در دسترس نیست. برای تلاش مجدد، صفحه را تازه کن.</div>';
  let html = "";
  if (settings.card_enabled) {
    html += `<div class="payment-card"><span class="small-label">واریز به کارت مقصد</span><div class="bank-card-number">${e(settings.card_number.replace(/(\d{4})(?=\d)/g, "$1 "))}</div><div class="card-holder"><span>${e(settings.card_holder)}</span><span>${e(settings.bank_name)}</span></div><button type="button" class="text-link spaced" data-copy="${e(settings.card_number)}" style="border:0;background:none;padding:0">کپی شماره کارت</button></div>${settings.instructions ? `<div class="notice" style="white-space:pre-wrap">${e(settings.instructions)}</div>` : ""}<p class="hint">پس از واریز دقیق مبلغ ${fa(Number(registration.amount))} تومان، رسید را ارسال کن. قطعی‌شدن ثبت‌نام به تأیید مدیر نیاز دارد.</p><form id="receipt-form" class="spaced"><div class="form-grid"><div class="form-field full"><label for="receipt">تصویر یا فایل رسید <span class="required">*</span></label><input id="receipt" name="receipt" type="file" required accept=".png,.jpg,.jpeg,.webp,.pdf"><span class="field-help">تصویر یا PDF، حداکثر ۵ مگابایت</span></div><div class="form-field full"><label for="reference">شماره پیگیری بانکی <span class="muted">(اختیاری)</span></label><input id="reference" name="reference" dir="ltr" maxlength="100" placeholder="شماره درج‌شده روی رسید"></div></div><div class="form-error" data-error role="alert" hidden></div><button type="submit" class="button button-wide spaced">ارسال رسید پرداخت <span aria-hidden="true">←</span></button></form>`;
  }
  if (settings.online_enabled)
    html +=
      '<form id="online-form" class="spaced"><div class="form-error" data-error role="alert" hidden></div><button class="button button-outline button-wide" type="submit">پرداخت از درگاه آنلاین</button></form>';
  if (settings.bale_configured)
    html += '<form id="bale-form" class="spaced"><div class="form-error" data-error role="alert" hidden></div><p class="hint">پرداخت در بله با تأیید خودکار انجام می‌شود و نیازی به بارگذاری رسید نیست.</p><button class="button button-outline button-wide" type="submit">پرداخت در بله</button></form>';
  if (!settings.card_enabled && !settings.online_enabled && !settings.bale_configured)
    html +=
      '<div class="notice notice-warning">روش پرداخت این برنامه هنوز فعال نشده است. اطلاعات ثبت‌نامت ذخیره شده؛ بعداً با همین کد پیگیری به این صفحه برگرد.</div>';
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
    registration.status === "awaiting_payment" && !pendingCard
      ? await api("payment-settings/").catch(() => null)
      : null;
  const progress = registration.status === "cancelled" ? "" : `<ol class="registration-progress" aria-label="مراحل ثبت‌نام"><li class="done"><span>۱</span>ثبت اطلاعات</li><li class="${reviewStatus(registration) === "confirmed" ? "done" : "current"}"><span>۲</span>${Number(registration.amount) > 0 ? "پرداخت و بررسی" : "بررسی ثبت‌نام"}</li><li class="${reviewStatus(registration) === "confirmed" ? "done" : ""}"><span>۳</span>تأیید نهایی</li></ol>`;
  const state=reviewStatus(registration);
  const tokenPanel=`<section class="panel tracking-reference"><h2>کد پیگیری ثبت‌نام</h2><strong class="tracking-code" dir="ltr">${e(registration.tracking_code)}</strong><button class="button button-outline button-small" type="button" data-copy="${e(registration.tracking_code)}">کپی کد پیگیری</button><p class="hint">کد پیگیری را نزد خود نگه دارید.</p><a href="/track/" class="text-link">بازگشت به پیگیری ثبت‌نام</a><div class="register-another"><p>${state==='awaiting_receipt' ? 'ابتدا رسید این شرکت‌کننده را ارسال کنید و کد پیگیری او را نگه دارید.' : 'برای شرکت‌کننده بعدی یک فرم تازه باز کنید.'}</p><a class="button button-outline" href="/programs/${registration.program}/register/?new=1">ثبت‌نام فرد دیگر در همین برنامه</a></div></section>`;

  const outcomes={confirmed:['ثبت‌نام شما با موفقیت تأیید شد','خوشحالیم که همراه کانون معرفت هستید. ثبت‌نام شما نهایی است.'],awaiting_receipt:['اطلاعات شما ثبت شد؛ یک مرحله دیگر باقی مانده است','برای ادامه ثبت‌نام، هزینه برنامه را پرداخت کنید و تصویر رسید را ارسال کنید.'],awaiting_review:[pending?.method==='card' && registration.review_history?.at(-1)?.action==='receipt_submitted' ? 'رسید پرداخت شما دریافت شد' : 'در انتظار بررسی مسئول کانون','درخواست شما در انتظار بررسی مسئول کانون است. نتیجه بررسی از طریق پیام اطلاع‌رسانی و صفحه پیگیری اعلام می‌شود. فعلاً اقدام دیگری لازم نیست.'],needs_correction:['ثبت‌نام شما نیازمند اصلاح است','توضیحات مسئول کانون را بخوانید و بخش‌های مشخص‌شده را اصلاح کنید.'],rejected:['درخواست ثبت‌نام شما رد شد','دلیل تصمیم در بخش نتیجه بررسی نمایش داده شده است.'],cancelled:['ثبت‌نام لغو شده است','سوابق درخواست شما حفظ شده است.']};
  outcomes.awaiting_initial_approval=['در انتظار تأیید اولیه مسئول مسجد','درخواست شما ثبت شده است. نتیجه پس از بررسی اولیه اعلام خواهد شد.'];
  outcomes.expired_initial=['مهلت تأیید اولیه پایان یافته است','مهلت تصمیم مسئول کانون تمام شد و ظرفیت آزاد شده است.'];
  outcomes.expired_payment=['مهلت پرداخت پایان یافته است','مهلت ارسال رسید تمام شد و ظرفیت آزاد شده است.'];
  const [headline,description]=outcomes[state] || outcomes.awaiting_review;
  const outcome=`<section class="outcome-card outcome-${e(state)}" role="status"><div class="outcome-symbol">${icon(state==='confirmed' ? 'check' : 'clock')}</div><div><span class="small-label">${e(registration.program_title)}</span><h2>${e(headline)}</h2><p>${e(description)}</p></div></section>`;
  const paymentAction=state==='awaiting_receipt' && Number(registration.amount)>0 ? `<section class="panel payment-action"><div class="payment-action-heading"><div><span class="small-label">مرحله بعدی شما</span><h2>پرداخت و ارسال رسید</h2></div><strong class="price">${money(registration.amount)}</strong></div>${receiptForm(registration,settings)}</section>` : '';

  return {
    title: "وضعیت ثبت‌نام",
    html:
      pageHeading("مسیر همراهی تو", registration.program_title, [
        ["برنامه‌ها", "/programs/"],
        ["وضعیت ثبت‌نام"],
      ]) +
      `<div class="container page-content registration-status-page">${progress}${created ? `<div class="notice notice-success">${registration.status === "confirmed" ? "ثبت‌نام با موفقیت قطعی شد. خوشحالیم که همراه مایی!" : "اطلاعاتت ثبت شد. برای قطعی‌کردن ثبت‌نام، مرحلهٔ پرداخت را کامل کن."}</div>` : ""}<div class="detail-grid"><div>${outcome}${paymentAction}${reviewNotice(registration)}${correctionHTML(registration)}<section class="panel"><div class="section-heading" style="margin-bottom:10px"><h2>خلاصهٔ ثبت‌نام</h2>${statusBadge(reviewStatus(registration))}</div><div class="summary-list"><div><span>برنامه</span><strong>${e(registration.program_title)}</strong></div>${registration.registration_group ? `<div><span>گروه ثبت‌نام</span><strong>${({women:"خانم‌ها",men:"آقایان"})[registration.registration_group] || "—"}</strong></div>` : ""}${registration.full_name ? `<div><span>ثبت‌نام‌کننده</span><strong>${e(registration.full_name)}</strong></div>` : ""}${registration.phone ? `<div><span>شماره تماس</span><strong dir="ltr">${e(registration.phone)}</strong></div>` : ""}${registration.email ? `<div><span>ایمیل</span><strong dir="ltr">${e(registration.email)}</strong></div>` : ""}<div><span>تاریخ ثبت‌نام</span><strong>${date(registration.created_at)}</strong></div><div><span>مبلغ ثبت‌نام</span><strong>${money(registration.amount)}</strong></div></div><button type="button" class="button button-outline button-small spaced" id="refresh-status">بررسی دوبارهٔ وضعیت</button></section>${registration.form_snapshot.length ? `<section class="panel"><h2>پاسخ‌های ثبت‌شده</h2><div class="snapshot-content">${registration.form_snapshot.map((field) => DISPLAY_KINDS.has(field.kind) ? contentBlock(field) : `<dl class="answer-list"><div><dt>${e(field.label)}</dt><dd>${answerDisplay(field, registration.answers[field.key], registration)}</dd></div></dl>`).join("")}</div></section>` : ""}${payments.length ? `<section class="panel"><h2>سوابق پرداخت</h2>${payments.map((payment) => `<div class="payment-attempt"><div><span>${payment.method === "card" ? "کارت‌به‌کارت" : "پرداخت آنلاین"}</span>${statusBadge(payment.status)}</div><p>${date(payment.created_at)} · ${money(payment.amount)}</p>${payment.review_note ? `<p>توضیح بررسی: ${e(payment.review_note)}</p>` : ""}${payment.reference ? `<p>پیگیری بانکی: ${e(payment.reference)}</p>` : ""}${payment.receipt_url ? `<button type="button" class="button button-outline button-small spaced" data-download="${e(payment.receipt_url)}" data-filename="receipt">دریافت رسید</button>` : ""}${payment.method === "online" && payment.status === "pending" ? `<button type="button" class="button button-outline button-small spaced" data-verify="${payment.id}">استعلام پرداخت آنلاین</button>` : ""}</div>`).join("")}</section>` : ""}</div><aside class="detail-sidebar">${tokenPanel}</aside></div></div>`,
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
        "ثبت‌نام‌های شما در برنامه‌های کانون فرهنگی مذهبی معرفت.",
        [["حساب کاربری"]],
      ) +
      `<section class="container page-content">${data.results.length ? `<div class="account-list">${data.results.map((registration) => `<article class="registration-row"><div><h3>${e(registration.program_title)}</h3><p>${registration.full_name ? e(registration.full_name)+" · " : ""}${date(registration.created_at)}</p></div><div class="row-actions">${statusBadge(reviewStatus(registration))}<a class="button button-outline button-small" href="/track/" data-owner-track="${e(registration.tracking_code)}">جزئیات و پرداخت <span>←</span></a></div></article>`).join("")}</div>` : empty("هنوز در برنامه‌ای ثبت‌نام نکرده‌اید", "برنامه‌های کانون را ببینید و در صورت تمایل در آن‌ها ثبت‌نام کنید.", '<a class="button" href="/programs/">دیدن برنامه‌ها</a>')}${pagination(data)}</section>`,
  };
}
