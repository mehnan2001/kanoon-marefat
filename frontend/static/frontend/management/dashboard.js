import {
  api,
  e,
  fa,
  money,
  date,
  icon,
  pageTitle,
  table,
  registrationRows,
  paymentRows,
} from "./shared.js";

export async function dashboard(user) {
  const data = await api("management/overview/"),
    counts = data.counts;
  const max = Math.max(...data.registration_days.map((day) => day.count), 2);
  const weekday = (value) =>
    new Intl.DateTimeFormat("fa-IR", { weekday: "short" }).format(
      new Date(value + "T12:00:00"),
    );
  const stats = [
    [
      "news",
      "خبرها و اطلاعیه‌ها",
      counts.news,
      `${fa(counts.published_news)} خبر منتشرشده`,
      "/admin/news/",
    ],
    [
      "mosque",
      "کلاس‌ها و اردوها",
      counts.programs,
      `${fa(counts.open_programs)} برنامه با ثبت‌نام باز`,
      "/admin/programs/",
    ],
    [
      "users",
      "ثبت‌نام‌ها",
      counts.registrations,
      `${fa(counts.confirmed_registrations)} ثبت‌نام قطعی`,
      "/admin/registrations/",
    ],
    [
      "file",
      "رسیدهای منتظر بررسی",
      counts.pending_payments,
      "رسیدها را بررسی و نتیجه را ثبت کنید",
      "/admin/payments/?status=pending",
    ],
  ];
  return {
    title: "پیشخوان مدیریت",
    html:
      pageTitle(
        "پیشخوان مدیریت",
        "نمای کلی فعالیت‌های کانون فرهنگی مذهبی معرفت",
        `<a class="button button-small" href="/admin/news/new/">+ انتشار خبر جدید</a>`,
      ) +
      `
    <section class="dashboard-welcome"><div><span>در کنار مسجدالمهدی</span><h2>${e(user.first_name || user.username)} عزیز، خوش آمدید.</h2><p>خبرهای کانون، برنامه‌ها و همراهی اعضا را از اینجا مدیریت کنید.</p><div class="welcome-links"><a href="/admin/programs/new/">ایجاد برنامه ${icon("book")}</a><a href="/admin/payments/?status=pending">بررسی رسیدها ${icon("file")}</a></div></div><div class="welcome-symbol" aria-hidden="true">${icon("mosque")}</div></section>
    <section class="dashboard-stats" aria-label="آمار کانون">${stats.map(([symbol, label, value, hint, url]) => `<a href="${url}" class="stat-card"><div><span>${label}</span><span class="stat-icon">${icon(symbol)}</span></div><strong>${fa(value)}</strong><p>${hint}</p></a>`).join("")}</section>
    <div class="dashboard-middle"><section class="management-card"><div class="card-heading"><div><h2>روند ثبت‌نام‌ها</h2><p>تعداد ثبت‌نام‌های ثبت‌شده در ۷ روز اخیر</p></div><span class="soft-pill">۷ روز اخیر</span></div><div class="registration-chart" role="img" aria-label="نمودار ثبت‌نام هفت روز اخیر"><div class="chart-axis"><span>${fa(max)}</span><span>${fa(Math.round(max / 2))}</span><span>۰</span></div><div class="chart-bars">${data.registration_days.map((day) => `<div class="chart-column"><span>${fa(day.count)}</span><div style="height:${Math.max(3, Math.round((day.count / max) * 115))}px" title="${e(day.date)}: ${day.count}"></div><small>${weekday(day.date)}</small></div>`).join("")}</div></div></section><section class="management-card quick-access"><div class="card-heading"><h2>دسترسی سریع</h2></div><a href="/admin/news/new/">${icon("news")}<div><strong>خبر یا اطلاعیهٔ جدید</strong><small>ثبت متن، عکس و زمان انتشار</small></div><span>←</span></a><a href="/admin/programs/new/">${icon("camp")}<div><strong>ایجاد کلاس یا اردو</strong><small>تنظیم برنامه و ساخت فرم اختصاصی</small></div><span>←</span></a><a href="/admin/settings/">${icon("shield")}<div><strong>تنظیمات پرداخت</strong><small>کارت مقصد و راهنمای کارت‌به‌کارت</small></div><span>←</span></a></section></div>
    <div class="dashboard-section-heading"><h2>آخرین ثبت‌نام‌ها</h2><a href="/admin/registrations/">مشاهدهٔ همه ←</a></div><section class="management-card table-card">${table(["ثبت‌نام‌کننده", "برنامه", "وضعیت", "تاریخ", "عملیات"], registrationRows(data.recent_registrations), "آخرین ثبت‌نام‌ها")}</section>
    <div class="dashboard-section-heading"><h2>رسیدهای در انتظار بررسی <span class="count-tag">${fa(counts.pending_payments)}</span></h2><a href="/admin/payments/?status=pending">مشاهدهٔ همه ←</a></div><section class="management-card table-card">${table(["ثبت‌نام‌کننده", "مبلغ", "روش", "وضعیت", "تاریخ", "عملیات"], paymentRows(data.pending_payments), "رسیدهای در انتظار بررسی")}</section>
    <div class="dashboard-total">${icon("shield")} مجموع پرداخت‌های تأییدشده <strong>${fa(Number(counts.approved_amount))} <small>تومان</small></strong><span>مبالغ بر حسب تومان هستند.</span></div>`,
    bind() {
      const counter = document.querySelector("#pending-count");
      if (counter) {
        counter.textContent = fa(counts.pending_payments);
        counter.hidden = !counts.pending_payments;
      }
    },
  };
}
