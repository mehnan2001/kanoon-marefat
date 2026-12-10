import { api } from "../api.js";
import {
  e,
  fa,
  icon,
  money,
  date,
  newsCard,
  programVisual,
  pageHeading,
  breadcrumb,
  empty,
  pagination,
  rich,
  mediaURL,
} from "../ui.js";
import { myRegistration } from "../my-registration.js";
import { galleryFigure, bindGallery } from "../gallery.js";
import { scheduleFacts, kindLabel, registrationLabel, registrationAppearance, capacityText } from "../program-presentation.js";

export { programs } from './program-catalog.js';

export function registrationAvailability(program) {
  if(program.registration_enabled===false) return "این برنامه اطلاع‌رسانی است و ثبت‌نام ندارد.";
  if (program.registration_state === "past" || (["camp","event"].includes(program.kind) && program.starts_at && new Date(program.starts_at) <= new Date())) return "زمان برگزاری این برنامه گذشته و ثبت‌نام آن پایان یافته است.";
  if (program.registration_state === "full") return "ظرفیت این برنامه تکمیل شده است.";
  if (program.status !== "published" || !program.registration_open)
    return "ثبت‌نام این برنامه در حال حاضر بسته است.";
  if (
    program.registration_starts_at &&
    new Date(program.registration_starts_at) > new Date()
  )
    return "ثبت‌نام این برنامه هنوز شروع نشده است.";
  if (
    program.registration_ends_at &&
    new Date(program.registration_ends_at) <= new Date()
  )
    return "مهلت ثبت‌نام این برنامه به پایان رسیده است.";
  return "";
}
function documentFields(program) {
  return (program.fields || []).filter((field) => field.kind === "file");
}
export function programSummary(program, { action = true, registration = null } = {}) {
  if(program.registration_enabled===false) return `<aside class="detail-sidebar"><div class="panel program-summary"><div class="summary-heading"><span class="section-kicker">وضعیت برنامه</span><h2>${e(program.title)}</h2><span class="soft-pill">اطلاع‌رسانی</span></div>${scheduleFacts(program)}</div></aside>`;
  const closed = registrationAvailability(program);
  const appearance=registrationAppearance(program);
  const facts=`<dl class="facts detail-facts"><div><dt>${icon('book')}نوع برنامه</dt><dd>${kindLabel(program)}</dd></div>${program.number_of_sessions ? `<div><dt>${icon('clock')}تعداد جلسات</dt><dd>${fa(program.number_of_sessions)} جلسه</dd></div>` : ''}${program.age_group ? `<div><dt>${icon('users')}گروه سنی</dt><dd>${e(program.age_group)}</dd></div>` : ''}${program.capacity_mode!=="segmented" && program.capacity ? `<div><dt>${icon('users')}ظرفیت کل</dt><dd>${fa(program.capacity)} نفر</dd></div>` : ''}${program.registration_ends_at ? `<div><dt>${icon('clock')}پایان ثبت‌نام</dt><dd>${date(program.registration_ends_at)}</dd></div>` : ''}<div><dt>${icon('shield')}حساب کاربری</dt><dd>${program.login_required ? 'ورود لازم است' : 'ثبت‌نام مهمان آزاد است'}</dd></div></dl>`;
  const callToAction=registration ? `<div class="notice notice-success"><strong>شما در این برنامه ثبت‌نام کرده‌اید.</strong><a class="button button-wide button-outline" href="/registrations/${registration.id}/">مشاهده وضعیت ثبت‌نام ←</a></div>` : closed ? `<div class="notice notice-warning"><strong>${e(appearance.label)}</strong><span>${e(closed)}</span></div>` : action ? `<a class="button button-wide summary-cta" href="/programs/${program.id}/register/">ثبت‌نام در ${kindLabel(program)} <span>←</span></a>` : '';
  return `<aside class="detail-sidebar"><div class="panel program-summary"><div class="summary-heading"><span class="section-kicker">ثبت‌نام برنامه</span><h2 class="summary-program-title">${e(program.title)}</h2><span class="registration-pill registration-${e(appearance.state)}">${registrationLabel(program)}</span></div><div class="summary-price"><span>هزینه شرکت</span><strong>${money(program.price)}</strong></div>${scheduleFacts(program)}${program.capacity_mode==='segmented' ? `<div class="notice capacity-note">${e(capacityText(program))}</div>` : ''}${facts}${callToAction}<p class="hint">${Number(program.price)>0 ? 'ثبت‌نام پس از پرداخت و تأیید آن قطعی می‌شود.' : 'شرکت در این برنامه رایگان است.'}</p></div><a class="tracking-prompt" href="/track/">${icon('search')}پیگیری ثبت‌نام قبلی <span>←</span></a></aside>`;
}

function registrationSteps(program) {
  const steps=program.registration_enabled===false ? [['info','مشاهده اطلاعات','جزئیات برنامه را بررسی کنید.']] : Number(program.price)===0 ? [['check','ثبت درخواست','فرم ثبت‌نام را تکمیل کنید.'],['check','تأیید نهایی','ثبت‌نام رایگان پس از ثبت درخواست نهایی می‌شود.']] : program.requires_initial_approval ? [['check','ثبت درخواست','اطلاعات ثبت‌نام را ارسال کنید.'],['clock','بررسی اولیه','درخواست شما توسط مسئول مسجد بررسی می‌شود.'],['file','پرداخت و ارسال رسید','پس از تأیید اولیه، تا ۲۴ ساعت برای پرداخت و ارسال رسید فرصت دارید.'],['check','تأیید نهایی','رسید پرداخت بررسی و نتیجه اعلام می‌شود.']] : [['check','ثبت درخواست','فرم ثبت‌نام را تکمیل کنید.'],['file','پرداخت و ارسال رسید','هزینه را پرداخت و رسید را ارسال کنید.'],['check','تأیید نهایی','پس از بررسی رسید، نتیجه اعلام می‌شود.']];
  return `<section class="panel program-steps"><div class="section-heading"><span class="section-kicker">مسیر همراهی</span><h2>مراحل ثبت‌نام</h2></div><ol>${steps.map(([symbol,title,text],index)=>`<li><span class="step-number">${index+1}</span><div><h3>${icon(symbol)}${title}</h3><p>${text}</p></div></li>`).join('')}</ol></section>`;
}
export async function programDetail(id) {
  const program = await api(`programs/${id}/`);
  // The detail page only advertises documents explicitly defined as uploads.
  program.fields = documentFields(program);
  const registration = null; // Accounts and browsers may register multiple participants.
  return {
    title: program.title,
    html:
      pageHeading(
        program.title,
        `${kindLabel(program)} کانون فرهنگی مذهبی معرفت`,
        [["برنامه‌ها", "/programs/"], [program.title]],
      ) +
      `<div class="container page-content detail-grid program-detail"><div class="program-detail-main"><div class="program-detail-hero">${programVisual(program, true)}</div><section class="panel program-description"><div class="detail-status-line"><span class="section-kicker">${e(program.category || kindLabel(program))}</span><span class="registration-pill registration-${e(registrationAppearance(program).state)}">${registrationLabel(program)}</span></div><h1>${e(program.title)}</h1><p class="detail-lead">${e(program.category || kindLabel(program))} مسجدالمهدی</p><div class="detail-description">${rich(program.description_html ?? program.description)}</div></section>${program.registration_enabled!==false && program.fields.length ? `<section class="panel pre-registration"><div class="section-heading"><span class="section-kicker">آماده‌سازی</span><h2>پیش از ثبت‌نام</h2></div><p class="muted">مواردی که برای تکمیل فرم این برنامه نیاز دارید:</p><ul class="requirements-list">${program.fields.map((field) => `<li>${icon(field.kind === 'file' ? 'file' : 'check')}<span>${e(field.label)}${field.required ? '<small>ضروری</small>' : '<small>اختیاری</small>'}</span></li>`).join('')}</ul></section>` : ''}${registrationSteps(program)}</div>${programSummary(program, { registration })}</div>`,
  };
}
export async function news() {
  const params = new URLSearchParams(location.search),
    data = await api("news/?" + params);
  return {
    title: "خبرهای کانون",
    html:
      pageHeading(
        "اخبار و اطلاعیه‌های کانون",
        "خبرها و اتفاق‌هایی که روایت مسیر کانون‌اند.",
        [["خبرهای کانون"]],
      ) +
      `<section class="container page-content news-list">${data.results.length ? `<div class="news-grid">${data.results.map(newsCard).join("")}</div>` : empty("اولین خبر، به‌زودی اینجاست", "پس از انتشار، خبرهای کانون را در این صفحه می‌بینی.")} ${pagination(data)}</section>`,
  };
}

export async function gallery() {
  const data = await api('gallery/?' + new URLSearchParams(location.search));
  return {
    title: 'گالری تصاویر',
    bind: bindGallery,
    html: pageHeading('گالری تصاویر کانون', 'تصاویر برنامه‌ها و لحظه‌های همراهی خانوادهٔ کانون معرفت', [['گالری تصاویر']]) +
      `<section class="container page-content"><div class="site-gallery gallery-page">${data.results.length ? data.results.map(galleryFigure).join('') : empty('هنوز تصویری در گالری منتشر نشده است.')}</div>${pagination(data)}</section>`,
  };
}
export async function articleDetail(id) {
  const article = await api(`news/${id}/`);
  return {
    title: article.title,
    html: `<div class="container page-heading">${breadcrumb([["خبرهای کانون", "/news/"], [article.title]])}</div><article class="container article"><header class="article-header"><span class="section-kicker" style="justify-content:center">از کانون معرفت</span><h1>${e(article.title)}</h1><div class="news-date"><time datetime="${e(article.published_at)}">${date(article.published_at)}</time></div></header>${article.cover ? `<img class="article-cover" src="${mediaURL(article.cover)}" alt="${e(article.title)}" data-fallback>` : ""}<div class="panel article-body">${rich(article.body)}</div>${article.images.length ? `<div class="article-gallery">${article.images.map((image) => `<figure><img src="${mediaURL(image.image)}" alt="${e(image.caption || article.title)}" loading="lazy" data-fallback>${image.caption ? `<figcaption>${e(image.caption)}</figcaption>` : ""}</figure>`).join("")}</div>` : ""}<a class="text-link spaced" href="/news/">بازگشت به خبرها <span>←</span></a></article>`,
  };
}
