const paths = {
  mosque: 'M3 21V10m18 11V10M2 10h2m16 0h2M7 21V12h10v9M6 12c0-4 6-5 6-9 0 4 6 5 6 9M10 21v-5a2 2 0 0 1 4 0v5M1 21h22',
  book: "M12 5c-3-3-7-3-10-1v15c4-2 7-1 10 1m0-15c3-3 7-3 10-1v15c-4-2-7-1-10 1m0-15v15",
  camp: "m2 20 10-17 10 17ZM12 3v17m0-11-6 11m6-11 6 11M1 20h22",
  users:
    "M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2m20 0v-2a4 4 0 0 0-3-3.87M9 3a4 4 0 1 0 0 8 4 4 0 0 0 0-8m8 0a4 4 0 0 1 0 8",
  clock: "M12 8v5l3 2m6-3a9 9 0 1 1-18 0 9 9 0 0 1 18 0",
  search: "m21 21-5-5m2-6a8 8 0 1 1-16 0 8 8 0 0 1 16 0",
  news: "M4 3h16v18H4ZM8 7h8M8 11h8m-8 4h3m2 0h3m-8 3h8",
  sparkle: "m12 2 3 7 7 3-7 3-3 7-3-7-7-3 7-3Z",
  check: "m5 12 4 4L19 6",
  shield: "m12 2 9 4v6c0 6-9 10-9 10S3 18 3 12V6Zm-5 10 4 4 6-7",
  file: "M14 2H5v20h14V7Zm0 0v5h5M8 12h8m-8 4h8",
  card: "M3 6h18v12H3Zm0 4h18M7 15h4",
  copy: "M9 9h10v12H9Zm-4 6H3V3h12v2",
  leaf: "M20 3C8 2 2 8 5 16c7 7 17-1 15-13ZM4 21 16 8",
};
export const icon = (name) =>
  `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"> <path d="${paths[name] || paths.book}"/></svg>`;
export const e = (value) =>
  String(value ?? "").replace(
    /[&<>"']/g,
    (char) =>
      ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[
        char
      ],
  );
export const fa = (value) => new Intl.NumberFormat("fa-IR").format(value);
export const money = (value) =>
  Number(value) === 0 ? "رایگان" : `${fa(Number(value))} <small>تومان</small>`;
export function date(value) {
  if (!value) return "—";
  const parsed = new Date(value);
  return Number.isNaN(parsed.getTime())
    ? e(value)
    : new Intl.DateTimeFormat("fa-IR", {
        year: "numeric",
        month: "long",
        day: "numeric",
        timeZone: "Asia/Tehran",
      }).format(parsed);
}
export function mediaURL(value) {
  try {
    const url = new URL(value, location.origin);
    return ["http:", "https:"].includes(url.protocol) ? e(url.href) : "";
  } catch {
    return "";
  }
}
export const plain = (value) => {
  const doc = new DOMParser().parseFromString(value || "", "text/html");
  return doc.body.textContent || "";
};
export function rich(value) {
  const doc = new DOMParser().parseFromString(value || "", "text/html");
  const allowed = new Set([
    "P",
    "BR",
    "STRONG",
    "B",
    "EM",
    "I",
    "U",
    "S",
    "H2",
    "H3",
    "H4",
    "BLOCKQUOTE",
    "UL",
    "OL",
    "LI",
    "A",
    "IMG",
    "FIGURE",
    "FIGCAPTION",
    "HR",
    "PRE",
    "CODE",
    "SPAN",
  ]);
  for (const node of [...doc.body.querySelectorAll("*")]) {
    if (!allowed.has(node.tagName)) {
      node.remove();
      continue;
    }
    for (const attr of [...node.attributes]) {
      if (
        !["href", "src", "title", "alt", "width", "height", "dir"].includes(
          attr.name,
        )
      )
        node.removeAttribute(attr.name);
      else if (
        ["href", "src"].includes(attr.name) &&
        !/^(https?:|mailto:|\/[^/])/.test(attr.value)
      )
        node.removeAttribute(attr.name);
    }
    if (node.tagName === "A") node.setAttribute("rel", "noopener noreferrer");
  }
  return doc.body.innerHTML;
}
export function breadcrumb(items = []) {
  return `<div class="breadcrumb"><a href="/">خانه</a>${items.map(([label, url]) => `<span>/</span>${url ? `<a href="${e(url)}">${e(label)}</a>` : e(label)}`).join("")}</div>`;
}
export function pageHeading(title, description = "", crumbs = []) {
  return `<div class="container page-heading">${breadcrumb(crumbs)}<h1>${e(title)}</h1>${description ? `<p>${e(description)}</p>` : ""}</div>`;
}
export function empty(title, description = "", action = "") {
  return `<div class="empty-state">${icon("leaf")}<h2>${e(title)}</h2><p>${e(description)}</p>${action}</div>`;
}
export function programVisual(program, detail = false) {
  return `<div class="${detail ? "detail-cover" : "program-visual"} illustration-${program.kind}"><div class="program-illustration">${icon(program.kind === "camp" ? "camp" : "book")}</div>${program.poster ? `<img src="${mediaURL(program.poster)}" alt="${e(program.title)}" loading="lazy" data-fallback>` : ""}${!detail ? `<span class="program-badge">${program.kind === "camp" ? "اردوی کانون" : program.kind === "event" ? "رویداد کانون" : "کلاس کانون"}</span>` : ""}</div>`;
}
export function programCard(program) {
  const state = program.registration_state || (program.registration_open ? 'open' : 'closed');
  const label = ({open:'ثبت‌نام فعال', full:'ظرفیت تکمیل', closed:'ثبت‌نام بسته', ended:'مهلت ثبت‌نام پایان یافته', not_started:'ثبت‌نام به‌زودی'})[state];
  return `<article class="program-card"><a href="/programs/${program.id}/" aria-label="${e(program.title)}">${programVisual(program)}</a><div class="program-card-body"><p class="card-category">${e(program.category || (program.kind === "camp" ? "برنامه‌های کانون" : "فعالیت‌های کانون"))}</p><h3><a href="/programs/${program.id}/">${e(program.title)}</a></h3><div class="card-meta">${program.age_group ? `<span>${icon("users")}${e(program.age_group)}</span>` : ""}${program.number_of_sessions ? `<span>${icon("clock")}${fa(program.number_of_sessions)} جلسه</span>` : ""}<span class="${state === "open" ? "open-dot" : "closed-label"}">${label}</span></div>${program.starts_at ? `<p class="program-start">${icon("clock")}${date(program.starts_at)}</p>` : ""}<div class="card-bottom"><span class="price">${money(program.price)}</span><a class="card-action" href="/programs/${program.id}/">مشاهدهٔ برنامه <b>←</b></a></div></div></article>`;
}
export function newsCard(article) {
  return `<article class="news-card"><a class="news-visual" href="/news/${article.id}/" aria-label="${e(article.title)}">${icon("news")}${article.cover ? `<img src="${mediaURL(article.cover)}" alt="${e(article.title)}" loading="lazy" data-fallback>` : ""}</a><div class="news-date"><span>از کانون</span><span>·</span><time datetime="${e(article.published_at)}">${date(article.published_at)}</time></div><h3><a href="/news/${article.id}/">${e(article.title)}</a></h3><p>${e(plain(article.body).slice(0, 115))}${plain(article.body).length > 115 ? "…" : ""}</p><a class="text-link" href="/news/${article.id}/">ادامهٔ خبر <span>←</span></a></article>`;
}
export function pagination(data) {
  if (!data.previous && !data.next) return "";
  return `<div class="pagination">${data.previous ? `<a class="button button-outline button-small" href="${pageURL(data.previous)}">صفحهٔ قبل</a>` : ""}<span>${fa(data.count)} نتیجه</span>${data.next ? `<a class="button button-outline button-small" href="${pageURL(data.next)}">صفحهٔ بعد</a>` : ""}</div>`;
}
function pageURL(apiURL) {
  const destination = new URL(location.href);
  destination.searchParams.set(
    "page",
    new URL(apiURL, location.origin).searchParams.get("page") || "1",
  );
  return e(destination.pathname + destination.search);
}
export function statusBadge(value) {
  const labels = {
    confirmed: "ثبت‌نام قطعی",
    awaiting_payment: "در انتظار پرداخت",
    cancelled: "لغوشده",
    pending: "در انتظار بررسی",
    approved: "تأییدشده",
    awaiting_review:"در انتظار بررسی مدیر",
    needs_correction:"نیازمند اصلاح",
    awaiting_receipt:"در انتظار ارسال رسید",
    rejected: "ردشده",
  };
  return `<span class="status-badge status-${e(value)}">${e(labels[value] || value)}</span>`;
}
export function wireImages(root) {
  root.querySelectorAll("[data-fallback]").forEach((img) => {
    img.addEventListener(
      "error",
      () => {
        img.hidden = true;
      },
      { once: true },
    );
    if (img.complete && !img.naturalWidth) img.hidden = true;
  });
}
export function toast(message) {
  const element = document.querySelector("#toast");
  element.textContent = message;
  element.hidden = false;
  clearTimeout(window.toastTimer);
  window.toastTimer = setTimeout(() => {
    element.hidden = true;
  }, 4000);
}
export function showError(form, error) {
  const area = form.querySelector("[data-error]");
  area.textContent = error.message || "درخواست انجام نشد.";
  area.hidden = false;
  area.setAttribute("tabindex", "-1");
  area.focus();
}
export function busy(form, active) {
  const button = form.querySelector("[type=submit]");
  if (!button) return;
  if (active) {
    button.dataset.label = button.textContent;
    button.textContent = "در حال انجام…";
  } else button.textContent = button.dataset.label || button.textContent;
  button.disabled = active;
  form.setAttribute("aria-busy", String(active));
}
export const normalizeDigits = (value) =>
  String(value)
    .replace(/[۰-۹]/g, (c) => String(c.charCodeAt(0) - 1776))
    .replace(/[٠-٩]/g, (c) => String(c.charCodeAt(0) - 1632));
export function bindCopy(root) {
  root.querySelectorAll("[data-copy]").forEach((button) =>
    button.addEventListener("click", async () => {
      try {
        await navigator.clipboard.writeText(button.dataset.copy);
        toast("کپی شد.");
      } catch {
        toast("متن را انتخاب و کپی کنید.");
      }
    }),
  );
}

export function bindCopyAccessible(root) {
  root.querySelectorAll("[data-copy]").forEach((button) => {
    if (button.dataset.copyBound) return;
    button.dataset.copyBound = "1";
    const label = button.querySelector("[data-copy-label]");
    const original = label ? label.textContent : button.textContent;
    button.addEventListener("click", async (event) => {
      event.preventDefault();
      event.stopPropagation();
      const value = String(button.dataset.copy || "").replace(/\s+/g, "");
      try {
        try { if (navigator.clipboard?.writeText) await navigator.clipboard.writeText(value); else throw new Error("clipboard_unavailable"); }
        catch {
          const field = document.createElement("textarea");
          field.value = value; field.setAttribute("readonly", "");
          field.style.position = "fixed"; field.style.opacity = "0";
          document.body.appendChild(field); field.select();
          try { if (!document.execCommand("copy")) throw new Error("copy_failed"); }
          finally { field.remove(); }
        }
        if (label) label.textContent = "✓ کپی شد"; else button.textContent = "✓ کپی شد";
        window.setTimeout(() => { if (label) label.textContent = original; else button.textContent = original; }, 2000);
      } catch {
        toast("کپی شماره انجام نشد؛ متن را انتخاب و کپی کنید.");
      }
    });
  });
}
