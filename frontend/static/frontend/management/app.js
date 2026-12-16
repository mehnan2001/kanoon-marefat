import { api, setAuth, clearTracking, storage } from "../api.js";
import { e, icon, toast, showError, busy } from "../ui.js";
import { go } from "./shared.js";
import { dashboard } from "./dashboard.js";
import { headerEditor } from "./header-editor.js";
import { footerEditor } from "./footer-editor.js";
import { homepageVisibility } from "./homepage-visibility.js";
import {
  newsList,
  newsEditor,
  programsList,
  programEditor,
} from "./content.js";
import { formBuilder } from "./form-builder.js";
import {
  registrationsList,
  registrationPrograms,
  registrationDetails,
  adminRegistrationCreate,
  paymentsList,
  paymentDetails,
  paymentSettings,
} from "./records.js";

const root = document.querySelector("#management-root");
let user = null,
  version = 0,
  cleanup = null;
function sidebar(open) {
  root.querySelector('#management-sidebar')?.classList.toggle('open', open);
  root.querySelector('#management-menu')?.setAttribute('aria-expanded', String(open));
  const backdrop=root.querySelector('#management-backdrop');
  if(backdrop)backdrop.hidden=!open;
}
const navigation = [
  ["/admin/", "mosque", "پیشخوان"],
  ["/admin/news/", "news", "خبرها و اطلاعیه‌ها"],
  ["/admin/programs/", "book", "کلاس‌ها و اردوها"],
  ["/admin/registrations/", "users", "ثبت‌نام‌ها"],
  ["/admin/payments/", "file", "پرداخت‌ها و رسیدها"],
  ["/admin/settings/", "shield", "تنظیمات پرداخت"],
  ["/admin/appearance/", "mosque", "مدیریت ظاهر سایت"],
];
function shell() {
  root.innerHTML = `<div class="management-layout"><aside class="management-sidebar" id="management-sidebar"><a class="management-brand" href="/admin/"><img src="/static/frontend/brand.svg" width="45" height="45" alt=""><span>کانون معرفت<small>پنل مدیریت · مسجدالمهدی</small></span></a><div class="sidebar-caption">مدیریت کانون</div><nav class="management-navigation" aria-label="منوی مدیریت">${navigation.filter(([path]) => !path.startsWith("/admin/appearance/") || user.can_manage_appearance).map(([path, symbol, label]) => `<a href="${path}" data-section="${path}">${icon(symbol)}<span>${label}</span>${path === "/admin/payments/" ? '<b id="pending-count" hidden></b>' : ""}</a>`).join("")}</nav><div class="sidebar-bottom"><a href="/" target="_blank" rel="noopener">${icon("mosque")}مشاهدهٔ سایت کانون ↗</a><a href="/django-admin/" target="_blank" rel="noopener">${icon("shield")}مدیریت پیشرفته</a><div class="sidebar-user"><span class="user-avatar">${e((user.first_name || user.username).slice(0, 1))}</span><div><strong>${e(user.first_name || user.username)}</strong><small>مدیر کانون</small></div><button type="button" id="management-logout" aria-label="خروج از مدیریت" title="خروج">↪</button></div></div></aside><div class="management-workspace"><header class="management-topbar"><div><button class="management-menu" id="management-menu" aria-label="باز کردن منوی مدیریت" aria-controls="management-sidebar" aria-expanded="false">☰</button><span class="topbar-label">کانون فرهنگی مذهبی معرفت <span>/</span> مدیریت</span></div><div class="topbar-actions"><span class="management-date">${new Intl.DateTimeFormat("fa-IR", { weekday: "long", day: "numeric", month: "long" }).format(new Date())}</span><a href="/admin/payments/?status=pending" class="topbar-icon" title="رسیدهای منتظر بررسی" aria-label="رسیدهای منتظر بررسی">${icon("file")}</a><span class="topbar-avatar">${e((user.first_name || user.username).slice(0, 1))}</span></div></header><main id="management-main" class="management-main" tabindex="-1"></main><footer class="management-footer"><span>کانون فرهنگی مذهبی معرفت · وابسته به مسجدالمهدی</span><span>پنل مدیریت</span></footer></div></div>`;
  const backdrop=document.createElement('button');
  backdrop.id='management-backdrop';
  backdrop.className='management-backdrop';
  backdrop.setAttribute('aria-label','بستن منوی مدیریت');
  backdrop.hidden=true;
  root.querySelector('.management-layout').append(backdrop);
  backdrop.addEventListener('click',()=>sidebar(false));
  root.querySelector("#management-menu").addEventListener("click", () => sidebar(!root.querySelector('#management-sidebar').classList.contains('open')));
  root
    .querySelector("#management-logout")
    .addEventListener("click", async (event) => {
      const button = event.currentTarget;
      button.disabled = true;
      try {
        await api("auth/logout/", { method: "POST" });
        setAuth(null);
        clearTracking();
        user = null;
        go("/admin/login/", true);
      } catch (error) {
        toast(error.message);
        button.disabled = false;
      }
    });
}
function login(message = "") {
  document.title = "ورود به مدیریت | کانون معرفت";
  root.innerHTML = `<main id="management-main" tabindex="-1" class="management-login"><div class="login-brand-panel"><a href="/" class="management-brand"><img src="/static/frontend/brand.svg" width="55" height="55" alt=""><span>کانون معرفت<small>وابسته به مسجدالمهدی</small></span></a><div><span class="small-label">فرهنگ، ایمان و همدلی</span><h1>مدیریت همراهی‌ها،<br>در کنار مسجد.</h1><p>پنل مدیریت کانون فرهنگی مذهبی معرفت</p></div><span class="login-art-note">تصویر نمادین مسجد</span></div><section class="management-login-card"><span class="login-lock">${icon("shield")}</span><h2>ورود به پنل مدیریت</h2><p>با حساب مدیر کانون وارد شوید.</p>${message ? `<div class="notice notice-warning">${e(message)}</div>` : ""}<form id="management-login-form"><div class="form-field"><label for="manager-username">نام کاربری</label><input id="manager-username" name="username" required autocomplete="username" dir="ltr" maxlength="150"></div><div class="form-field spaced"><label for="manager-password">رمز عبور</label><input id="manager-password" name="password" type="password" required autocomplete="current-password" dir="ltr" maxlength="128"></div><div class="form-error" data-error role="alert" hidden></div><button class="button button-wide spaced" type="submit">ورود به مدیریت <span>←</span></button></form><a class="login-back" href="/">بازگشت به سایت کانون ←</a></section></main>`;
  const form = root.querySelector("#management-login-form");
  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    busy(form, true);
    try {
      const result = await api("auth/login/", {
        method: "POST",
        data: Object.fromEntries(new FormData(form)),
      });
      if (!result.user.is_staff)
        throw new Error(
          "این حساب دسترسی مدیریت ندارد. با حساب مدیر وارد شوید.",
        );
      setAuth(result);
      user = result.user;
      shell();
      const next = new URLSearchParams(location.search).get("next");
      go(
        next?.startsWith("/admin/") && !next.startsWith("/admin/login/")
          ? next
          : "/admin/",
        true,
      );
    } catch (error) {
      showError(form, error);
    } finally {
      busy(form, false);
    }
  });
}
async function render() {
  const ticket = ++version;
  cleanup?.();
  cleanup = null;
  window.tinymce?.remove();
  if (!user) {
    login();
    return;
  }
  if(location.pathname==='/admin/login/')history.replaceState({},'', '/admin/');
  if (!root.querySelector(".management-layout")) shell();
  const main = root.querySelector("#management-main");
  main.setAttribute("aria-busy", "true");
  main.innerHTML =
    '<div class="management-loading" role="status"><span class="spinner"></span> در حال دریافت اطلاعات…</div>';
  sidebar(false);
  window.scrollTo(0, 0);
  root.querySelectorAll("[data-section]").forEach((link) => {
    const path = link.dataset.section,
      active =
        path === "/admin/"
          ? location.pathname === path
          : location.pathname.startsWith(path);
    link.classList.toggle("active", active);
    if (active) link.setAttribute("aria-current", "page");
    else link.removeAttribute("aria-current");
  });
  try {
    let result, match;
    const path = location.pathname;
    if (path === "/admin/" || path === "/admin/login/")
      result = await dashboard(user);
    else if (path === "/admin/news/") result = await newsList();
    else if (path === "/admin/news/new/") result = await newsEditor();
    else if ((match = path.match(/^\/admin\/news\/(\d+)\/edit\/$/)))
      result = await newsEditor(match[1]);
    else if (path === "/admin/programs/") result = await programsList();
    else if (path === "/admin/programs/new/") result = await programEditor();
    else if ((match = path.match(/^\/admin\/programs\/(\d+)\/edit\/$/)))
      result = await programEditor(match[1]);
    else if ((match = path.match(/^\/admin\/programs\/(\d+)\/form\/$/)))
      result = await formBuilder(match[1]);
    else if (path === "/admin/registrations/")
      result = new URLSearchParams(location.search).has('program') ? await registrationsList() : await registrationPrograms();
    else if ((match = path.match(/^\/admin\/registrations\/programs\/(\d+)\/$/)))
      result = await registrationsList(match[1]);
    else if ((match = path.match(/^\/admin\/registrations\/programs\/(\d+)\/new\/$/)))
      result = await adminRegistrationCreate(match[1]);
    else if (
      (match = path.match(/^\/admin\/registrations\/([0-9a-f-]{36})\/$/))
    )
      result = await registrationDetails(match[1]);
    else if (path === "/admin/payments/") result = await paymentsList();
    else if ((match = path.match(/^\/admin\/payments\/(\d+)\/$/)))
      result = await paymentDetails(match[1]);
    else if (path === "/admin/settings/") result = await paymentSettings();
    else if (path === "/admin/appearance/" || path === "/admin/appearance/header/") result = await headerEditor(user);
    else if (path === "/admin/appearance/footer/") result = await footerEditor(user);
    else if (path === "/admin/appearance/homepage/") result = await homepageVisibility(user);
    else
      result = {
        title: "صفحه پیدا نشد",
        html: '<section class="management-card management-empty"><h1>صفحه پیدا نشد</h1><a class="button spaced" href="/admin/">بازگشت به پیشخوان</a></section>',
      };
    if (ticket !== version) return;
    const appearancePath = path.startsWith('/admin/appearance/');
    const tabs = [['/admin/appearance/header/', 'هدر'], ['/admin/appearance/footer/', 'فوتر'], ['/admin/appearance/homepage/', 'صفحه اصلی']];
    const activeTab = path === '/admin/appearance/' ? tabs[0][0] : path;
    main.innerHTML = (appearancePath && user.can_manage_appearance ? `<nav class="appearance-tabs" aria-label="بخش‌های مدیریت ظاهر سایت">${tabs.map(([href,label])=>`<a href="${href}" class="appearance-tab${href===activeTab?' active':''}"${href===activeTab?' aria-current="page"':''}>${label}</a>`).join('')}</nav>` : '') + result.html;
    document.title = result.title + " | مدیریت کانون معرفت";
    const resultCleanup = await result.bind?.(main);
    if (ticket === version) cleanup = resultCleanup;
    else if (typeof resultCleanup === "function") resultCleanup();
  } catch (error) {
    if (ticket !== version) return;
    if (error.status === 401) {
      user = null;
      login("برای ادامه دوباره وارد حساب شوید.");
      return;
    }
    if (error.status === 403) {
      user = null;
      login("به این بخش دسترسی ندارید.");
      return;
    }
    main.innerHTML = `<section class="management-card management-empty"><h2>دریافت اطلاعات انجام نشد</h2><p>${e(error.message)}</p><button class="button" id="management-retry">تلاش دوباره</button></section>`;
    main.querySelector("#management-retry").addEventListener("click", render);
  } finally {
    if (ticket === version && main.isConnected) {
      main.removeAttribute("aria-busy");
      main.dataset.ready = "true";
      main.focus({ preventScroll: true });
    }
  }
}
document.addEventListener("click", (event) => {
  const link = event.target.closest("a[href]");
  if (
    !link ||
    event.defaultPrevented ||
    event.button !== 0 ||
    event.metaKey ||
    event.ctrlKey ||
    event.shiftKey ||
    event.altKey ||
    link.target ||
    link.download
  )
    return;
  const url = new URL(link.href);
  if (url.origin === location.origin && url.pathname.startsWith("/admin/")) {
    event.preventDefault();
    go(url.pathname + url.search);
  }
});
window.addEventListener("managementroute", render);
window.addEventListener("popstate", render);
document.addEventListener("keydown", (event) => {
  if (event.key === "Escape") {
    sidebar(false);
  }
});
try {
  const me = await api("auth/me/");
  if (me.is_staff) {
    user = me;
    storage.set("user", JSON.stringify(me));
    shell();
    render();
  } else login("این حساب دسترسی مدیریت ندارد.");
} catch {
  login();
}

window.addEventListener('authsync',()=>location.reload());
