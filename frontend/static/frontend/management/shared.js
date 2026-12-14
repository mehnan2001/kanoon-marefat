import { reviewStatus } from '../registration-review.js';
import { displayDateTime, parseDateTime } from '../persian-date.js';
import { api, token, sameOriginURL } from "../api.js";
import { e, fa, money, date, icon, statusBadge, toast } from "../ui.js";
export { api, e, fa, money, date, icon, statusBadge, toast };
export const go = (path, replace = false) => {
  history[replace ? "replaceState" : "pushState"]({}, "", path);
  window.dispatchEvent(new Event("managementroute"));
};
export const inputDate = displayDateTime;
export const isoDate = parseDateTime;
export function badge(status) {
  const labels = {
    awaiting_initial_approval: "در انتظار تأیید اولیه",
    awaiting_receipt: "در انتظار پرداخت",
    awaiting_review: "در انتظار بررسی رسید",
    needs_correction: "نیازمند اصلاح",
    expired_initial: "منقضی؛ بدون تأیید اولیه",
    expired_payment: "منقضی؛ بدون رسید",
    confirmed: "تأیید نهایی",
    cancelled: "لغوشده",
    rejected: "ردشده",
    draft: "پیش‌نویس",
    published: "منتشرشده",
    archived: "بایگانی",
  };
  return labels[status]
    ? `<span class="status-badge state-${e(status)}">${labels[status]}</span>`
    : statusBadge(status);
}
export function pageTitle(title, subtitle = "", actions = "") {
  return `<div class="management-page-heading"><div><h1>${e(title)}</h1>${subtitle ? `<p>${e(subtitle)}</p>` : ""}</div><div class="inline-actions">${actions}</div></div>`;
}
export const emptyRow = (columns, text = "موردی برای نمایش وجود ندارد.") =>
  `<tr><td colspan="${columns}" class="table-empty">${icon("file")}<p>${e(text)}</p></td></tr>`;
export const table = (headers, rows, caption = "فهرست اطلاعات") =>
  `<div class="management-table-wrap"><table class="management-table"><caption class="sr-only">${e(caption)}</caption><thead><tr>${headers.map((h) => `<th scope="col">${e(h)}</th>`).join("")}</tr></thead><tbody>${rows || emptyRow(headers.length)}</tbody></table></div>`;
export function pager(data) {
  if (!data.next && !data.previous) return "";
  const link = (value, label) => {
    const url = new URL(location.href);
    url.searchParams.set(
      "page",
      new URL(value, location.origin).searchParams.get("page") || "1",
    );
    return `<a href="${e(url.pathname + url.search)}" class="button button-outline button-small">${label}</a>`;
  };
  return `<div class="management-pagination">${data.previous ? link(data.previous, "صفحهٔ قبل") : ""}<span>${fa(data.count)} مورد</span>${data.next ? link(data.next, "صفحهٔ بعد") : ""}</div>`;
}
export function filterBar({ placeholder = "جستجو…", filters = [] } = {}) {
  const q = new URLSearchParams(location.search);
  return `<form class="management-filters" id="management-filter"><div class="filter-search">${icon("search")}<input name="search" value="${e(q.get("search") || "")}" placeholder="${e(placeholder)}" aria-label="جستجو"></div>${filters.map((filter) => `<select name="${e(filter.name)}" aria-label="${e(filter.label)}"><option value="">${e(filter.label)}</option>${filter.options.map(([value, label]) => `<option value="${e(value)}" ${q.get(filter.name) === String(value) ? "selected" : ""}>${e(label)}</option>`).join("")}</select>`).join("")}<button type="submit" class="button button-small">اعمال فیلتر</button>${q.size ? `<a href="${e(location.pathname)}" class="filter-reset">حذف فیلترها</a>` : ""}</form>`;
}
export function bindFilters(root) {
  root
    .querySelector("#management-filter")
    ?.addEventListener("submit", (event) => {
      event.preventDefault();
      const q = new URLSearchParams();
      for (const [key, value] of new FormData(event.target))
        if (value.trim()) q.set(key, value.trim());
      go(location.pathname + (q.size ? "?" + q : ""));
    });
}
export function confirmAction(
  title,
  message,
  { label = "تأیید", danger = false } = {},
) {
  return new Promise((resolve) => {
    const dialog = document.querySelector("#confirm-dialog");
    dialog.querySelector("#confirm-title").textContent = title;
    dialog.querySelector("#confirm-message").textContent = message;
    const button = dialog.querySelector("#confirm-submit");
    button.textContent = label;
    button.classList.toggle("button-danger", danger);
    dialog.returnValue = "";
    dialog.addEventListener(
      "close",
      () => resolve(dialog.returnValue === "confirm"),
      { once: true },
    );
    dialog.showModal();
  });
}
export async function allPrograms() {
  let url = "programs/",
    items = [];
  while (url) {
    const data = await api(url);
    items.push(...data.results);
    url = data.next;
  }
  return items;
}
export const paymentStateBadge=state=>{
  if(state && typeof state==='object') return `<span class="status-badge payment-state-${e(state.key)}">${e(state.label)}</span>`;
  const labels={free:'رایگان',awaiting_receipt:'در انتظار رسید',pending:'در انتظار بررسی رسید',approved:'پرداخت تأییدشده',rejected:'رسید ردشده'};
  return `<span class="status-badge payment-state-${e(state)}">${labels[state] || '—'}</span>`;
};
export const paymentMethod=r=>{
  const presentation=r?.payment_presentation;
  if(!presentation) return '';
  const labels={free:'رایگان',unpaid:'پرداخت‌نشده',bale:'بله',card:'کارت‌به‌کارت',online:'پرداخت آنلاین'};
  return `<small class="payment-method payment-method-${e(presentation.method)}">${e(labels[presentation.method] || presentation.method)}</small>`;
};
export function registrationRows(registrations,options=null) {
  if(!options) return registrations.map(r=>`<tr><td><a class="table-title" href="/admin/registrations/${r.id}/">${e(r.participant_identity?.name || r.tracking_code)}</a>${r.participant_identity?.mobile ? `<small dir="ltr">${e(r.participant_identity.mobile)}</small>` : ''}</td><td>${e(r.program_title)}</td><td>${badge(reviewStatus(r))}</td><td>${date(r.created_at)}</td><td><a class="table-link" href="/admin/registrations/${r.id}/">جزئیات ←</a></td></tr>`).join('');
  const {identityFields=[],showProgram=true}=options;
  const labels={name:'نام شرکت‌کننده',mobile:'موبایل',national_id:'کد ملی'};
  return registrations.map(r=>{
    const identity=r.participant_identity || {};
    const back=location.pathname+location.search;
    const detail=`/admin/registrations/${r.id}/?return=${encodeURIComponent(back)}`;
    return `<tr><td data-label="کد پیگیری"><a class="table-title participant-code" dir="ltr" href="${e(detail)}">${e(r.tracking_code)}</a>${showProgram ? `<small>${e(r.program_title)}</small>` : ''}</td>${identityFields.map(key=>`<td data-label="${labels[key]}" ${key!=='name' ? 'dir="ltr"' : ''}>${e(identity[key] || '—')}</td>`).join('')}<td data-label="تاریخ ثبت‌نام">${date(r.created_at)}</td><td data-label="گروه">${({women:'خانم‌ها',men:'آقایان'})[r.registration_group] || '—'}</td><td data-label="وضعیت ثبت‌نام">${badge(reviewStatus(r))}</td><td data-label="وضعیت پرداخت">${paymentStateBadge(r.payment_presentation || r.payment_state)}${paymentMethod(r)}</td><td data-label="عملیات"><a class="button button-small" href="${e(detail)}">مدیریت</a></td></tr>`;
  }).join('');
}
export function paymentRows(payments) {
  return payments
    .map(
      (p) =>
        `<tr><td><a href="/admin/payments/${p.id}/" class="table-title">${e(p.full_name)}</a><small>${e(p.program_title)}</small></td><td>${money(p.amount)}</td><td>${p.method === "card" ? "کارت‌به‌کارت" : p.method === "bale" ? "پرداخت بله" : "پرداخت آنلاین"}</td><td>${p.status === "rejected" && p.method === "bale" && p.error_code === "replaced_by_card" ? '<span class="status-badge state-cancelled">لغوشده</span>' : badge(p.status)}</td><td>${date(p.created_at)}</td><td><a class="table-link" href="/admin/payments/${p.id}/">${p.status === "pending" && p.method === "card" && p.receipt_url ? "بررسی رسید" : "مشاهده"} ←</a></td></tr>`,
    )
    .join("");
}
export async function privatePreview(url) {
  const headers = {};

  const response = await fetch(sameOriginURL(url), {
    headers,
    credentials: "same-origin",
  });
  if (!response.ok) throw new Error("دریافت تصویر رسید ممکن نشد.");
  const blob = await response.blob();
  const src = URL.createObjectURL(blob);
  return { src, mime: blob.type, cleanup: () => URL.revokeObjectURL(src) };
}
export function bindDownloads(root, download) {
  root.querySelectorAll("[data-download]").forEach((button) =>
    button.addEventListener("click", async () => {
      button.disabled = true;
      try {
        await download(
          button.dataset.download,
          button.dataset.filename || "attachment",
        );
      } catch (error) {
        toast(error.message);
      } finally {
        button.disabled = false;
      }
    }),
  );
}

export function bindImageViewer(root, download) {
  const targets=[...root.querySelectorAll('[data-image-preview]')];
  if(!targets.length) return;
  const dialog=document.createElement('dialog'); dialog.className='management-image-dialog'; dialog.setAttribute('aria-label','مشاهده تصویر');
  dialog.innerHTML='<div class="image-viewer-head"><strong data-image-title>مشاهده تصویر</strong><button type="button" class="image-viewer-close" aria-label="بستن">×</button></div><div class="image-viewer-stage"><p class="image-viewer-status" data-image-status>در حال دریافت تصویر…</p><img data-image-viewer alt=""></div><div class="image-viewer-toolbar"><button type="button" data-image-action="out">−</button><span data-image-zoom>100٪</span><button type="button" data-image-action="in">+</button><button type="button" data-image-action="reset">اندازه اولیه</button><button type="button" data-image-action="rotate-left">↶</button><button type="button" data-image-action="rotate-right">↷</button><button type="button" data-image-download>دریافت تصویر</button></div>';
  document.body.append(dialog);
  const image=dialog.querySelector('[data-image-viewer]'),status=dialog.querySelector('[data-image-status]'),zoomLabel=dialog.querySelector('[data-image-zoom]');
  let cleanup=null,scale=1,rotation=0,dragging=false,last=[0,0],offset=[0,0],active=null;
  const render=()=>{image.style.transform=`translate(${offset[0]}px,${offset[1]}px) scale(${scale}) rotate(${rotation}deg)`;zoomLabel.textContent=`${Math.round(scale*100)}٪`;};
  const close=()=>{dialog.close();document.body.classList.remove('image-viewer-open');cleanup?.();cleanup=null;image.removeAttribute('src');active=null;};
  const open=async button=>{active=button;scale=1;rotation=0;offset=[0,0];render();dialog.showModal();document.body.classList.add('image-viewer-open');status.hidden=false;image.hidden=true;status.textContent='در حال دریافت تصویر…';dialog.querySelector('[data-image-title]').textContent=button.dataset.imageTitle || button.dataset.filename || 'مشاهده تصویر';try{const preview=await privatePreview(button.dataset.imagePreview);if(active!==button){preview.cleanup();return;}if(!preview.mime.startsWith('image/')) throw new Error('این فایل تصویر قابل نمایش نیست.');cleanup=preview.cleanup;image.src=preview.src;image.alt=button.dataset.imageTitle || 'تصویر مدرک';image.hidden=false;status.hidden=true;render();}catch(error){status.hidden=false;status.textContent=error.message || 'نمایش تصویر ممکن نشد.';}};
  dialog.querySelector('.image-viewer-close').addEventListener('click',close); dialog.addEventListener('cancel',event=>{event.preventDefault();close();});
  dialog.querySelectorAll('[data-image-action]').forEach(button=>button.addEventListener('click',()=>{const action=button.dataset.imageAction;if(action==='in')scale=Math.min(4,scale+.25);if(action==='out')scale=Math.max(.5,scale-.25);if(action==='reset'){scale=1;rotation=0;offset=[0,0];}if(action==='rotate-left')rotation-=90;if(action==='rotate-right')rotation+=90;render();}));
  dialog.querySelector('[data-image-download]').addEventListener('click',()=>{if(active) download(active.dataset.imagePreview,active.dataset.filename || 'image');});
  image.addEventListener('pointerdown',event=>{if(scale<=1)return;dragging=true;last=[event.clientX,event.clientY];image.setPointerCapture(event.pointerId);});
  image.addEventListener('pointermove',event=>{if(!dragging)return;offset[0]+=event.clientX-last[0];offset[1]+=event.clientY-last[1];last=[event.clientX,event.clientY];render();});
  image.addEventListener('pointerup',()=>{dragging=false;});
  targets.forEach(button=>button.addEventListener('click',()=>open(button)));
  root.addEventListener('management:destroy',()=>{close();dialog.remove();},{once:true});
}
