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
export function programSummary(program, { action = true, registration = null } = {}) {
  if(program.registration_enabled===false) return `<aside class="detail-sidebar"><div class="panel program-summary"><h3>${e(program.title)}</h3><span class="soft-pill">اطلاع‌رسانی</span>${scheduleFacts(program)}</div></aside>`;
  const closed = registrationAvailability(program);
  return `<aside class="detail-sidebar"><div class="panel program-summary"><h3 class="summary-program-title">${e(program.title)}</h3><span class="registration-pill registration-${e(registrationAppearance(program).state)}">${registrationLabel(program)}</span><span class="small-label summary-price-label">هزینهٔ شرکت در برنامه</span><div class="price spaced">${money(program.price)}</div>${scheduleFacts(program)}${program.capacity_mode==="segmented" ? `<div class="notice">${e(capacityText(program))}</div>` : ""}<dl class="facts"><div><dt>نوع برنامه</dt><dd>${kindLabel(program)}</dd></div>${program.number_of_sessions ? `<div><dt>تعداد جلسات</dt><dd>${fa(program.number_of_sessions)} جلسه</dd></div>` : ""}${program.age_group ? `<div><dt>گروه سنی</dt><dd>${e(program.age_group)}</dd></div>` : ""}${program.capacity_mode!=="segmented" && program.capacity ? `<div><dt>ظرفیت کل</dt><dd>${fa(program.capacity)} نفر</dd></div>` : ""}${program.registration_ends_at ? `<div><dt>پایان ثبت‌نام</dt><dd>${date(program.registration_ends_at)}</dd></div>` : ""}<div><dt>حساب کاربری</dt><dd>${program.login_required ? "ورود لازم است" : "امکان ثبت‌نام مهمان"}</dd></div></dl>${registration ? `<div class="notice notice-success"><strong>شما در این برنامه ثبت‌نام کرده‌اید.</strong><a class="button button-wide button-outline" href="/registrations/${registration.id}/">مشاهده وضعیت ثبت‌نام ←</a></div>` : closed ? `<div class="notice notice-warning">${e(closed)}</div>` : action ? `<a class="button button-wide" href="/programs/${program.id}/register/">ثبت‌نام در ${kindLabel(program)} <span>←</span></a>` : ""}<p class="hint">${Number(program.price) > 0 ? "ثبت‌نام پس از پرداخت و تأیید آن قطعی می‌شود." : "شرکت در این برنامه رایگان است."}</p></div><div class="notice">کد پیگیری ثبت‌نام را نگه دار؛ با آن می‌توانی وضعیت ثبت‌نامت را ببینی.</div></aside>`;
}
export async function programDetail(id) {
  const program = await api(`programs/${id}/`);
  const registration = null; // Accounts and browsers may register multiple participants.
  return {
    title: program.title,
    html:
      pageHeading(
        program.title,
        `${kindLabel(program)} کانون فرهنگی مذهبی معرفت`,
        [["برنامه‌ها", "/programs/"], [program.title]],
      ) +
      `<div class="container page-content detail-grid program-detail"><div class="program-detail-main">${programVisual(program, true)}<section class="panel program-description"><div class="detail-status-line"><span class="section-kicker">${e(program.category || kindLabel(program))}</span><span class="registration-pill registration-${e(registrationAppearance(program).state)}">${registrationLabel(program)}</span></div><h2>دربارهٔ این ${kindLabel(program)}</h2><div class="detail-description">${e(program.description)}</div></section>${program.registration_enabled!==false && program.fields.length ? `<section class="panel"><h2>پیش از ثبت‌نام</h2><p class="muted">اطلاعات و راهنمای تعریف‌شده برای این فرم:</p><div class="card-meta">${program.fields.map((field) => `<span>${icon(field.kind === "file" ? "file" : "check")}${e(field.label)}${field.required ? " (ضروری)" : ""}</span>`).join("")}</div></section>` : ""}</div>${programSummary(program, { registration })}</div>`,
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
