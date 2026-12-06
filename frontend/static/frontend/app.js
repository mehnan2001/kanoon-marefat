import {
  api,
  token,
  setAuth,
  currentUser,
  storage,
  clearTracking,
} from "./api.js";
import { e, empty, wireImages, toast } from "./ui.js";
import { navigate } from "./router.js";
import {
  programs,
  programDetail,
  news,
  articleDetail,
  gallery,
} from "./pages/catalog.js";
import { authPage } from "./pages/auth.js";
import { home } from './pages/home.js';
import {
  registerPage,
  trackPage,
  registrationDetail,
  accountPage,
} from "./pages/registrations.js";

const main = document.querySelector("#main");
let renderNumber = 0;
let cleanup;
function updateAuthNav() {
  const user = currentUser(),
    target = document.querySelector("#auth-nav");
  target.innerHTML = token()
    ? `<div class="inline-actions">${user?.is_staff ? '<a class="button button-gold button-small" href="/admin/">پنل مدیریت</a>' : ''}<a class="button button-outline button-small" href="/account/">${e(user?.first_name || user?.username || "حساب من")}</a><button class="icon-button" id="logout-button" aria-label="خروج از حساب" title="خروج از حساب">↪</button></div>`
    : '<a href="/login/" class="button button-small">ورود / عضویت <span aria-hidden="true">↗</span></a>';
  target
    .querySelector("#logout-button")
    ?.addEventListener("click", async (event) => {
      event.target.disabled = true;
      try {
        await api("auth/logout/", { method: "POST" });
        clearTracking();
        setAuth(null);
        toast("از حساب خارج شدی.");
        navigate("/");
      } catch (error) {
        toast(error.message);
        event.target.disabled = false;
      }
    });
}
function updateNav() {
  document.querySelectorAll("[data-nav]").forEach((link) => {
    const section = link.dataset.nav,
      kind = new URLSearchParams(location.search).get("kind");
    const active =
      (section === "home" && location.pathname === "/") ||
      (section === "news" && location.pathname.startsWith("/news/")) ||
      (section === "gallery" && location.pathname === "/gallery/") ||
      (section === "programs" && location.pathname === "/programs/" && !kind) ||
      (section === "class" &&
        location.pathname.startsWith("/programs/") &&
        kind === "class") ||
      (section === "camp" &&
        location.pathname.startsWith("/programs/") &&
        kind === "camp");
    link.classList.toggle("active", active);
    if (active) link.setAttribute("aria-current", "page");
    else link.removeAttribute("aria-current");
  });
}
async function render() {
  cleanup?.();
  cleanup = null;
  const sequence = ++renderNumber;
  updateNav();
  document.querySelector("#main-nav").classList.remove("open");
  document.querySelector("#menu-toggle").setAttribute("aria-expanded", "false");
  main.setAttribute("aria-busy", "true");
  main.innerHTML =
    '<div class="container loading-state" role="status"><span class="spinner"></span> در حال دریافت اطلاعات…</div>';
  window.scrollTo(0, 0);
  try {
    const path = location.pathname;
    let result, match;
    if (path === "/") result = await home();
    else if (path === "/programs/") result = await programs();
    else if ((match = path.match(/^\/programs\/(\d+)\/register\/$/)))
      result = await registerPage(match[1]);
    else if ((match = path.match(/^\/programs\/(\d+)\/$/)))
      result = await programDetail(match[1]);
    else if (path === "/news/") result = await news();
    else if (path === "/gallery/") result = await gallery();
    else if ((match = path.match(/^\/news\/(\d+)\/$/)))
      result = await articleDetail(match[1]);
    else if (path === "/login/" || path === "/signup/")
      result = authPage(path === "/signup/");
    else if (path === "/track/") result = trackPage();
    else if (path === "/account/") result = await accountPage();
    else if ((match = path.match(/^\/registrations\/([0-9a-f-]{36})\/$/)))
      result = await registrationDetail(match[1]);
    else
      result = {
        title: "صفحه پیدا نشد",
        html: `<div class="container section">${empty("این مسیر به جایی نمی‌رسد.", "ممکن است نشانی صفحه تغییر کرده باشد.", '<a class="button" href="/">بازگشت به خانه</a>')}</div>`,
      };
    if (sequence !== renderNumber) return;
    main.innerHTML = result.html;
    document.title = `${result.title} | کانون معرفت`;
    wireImages(main);
    cleanup = result.bind?.(main);
  } catch (error) {
    if (sequence !== renderNumber) return;
    const missing = error.status === 404;
    main.innerHTML = `<div class="container section">${empty(missing ? "این صفحه پیدا نشد." : "دریافت اطلاعات انجام نشد", missing ? "ممکن است برنامه یا خبر هنوز منتشر نشده باشد." : error.message, `<div class="inline-actions" style="justify-content:center"><a class="button" href="/">بازگشت به خانه</a>${!missing ? '<button class="button button-outline" id="retry">تلاش دوباره</button>' : ""}</div>`)}</div>`;
    main.querySelector("#retry")?.addEventListener("click", render);
    document.title = "مشاهدهٔ صفحه | کانون معرفت";
  } finally {
    if (sequence === renderNumber) {
      main.removeAttribute("aria-busy");
      main.focus({ preventScroll: true });
      if (location.hash) {
        document
          .getElementById(location.hash.slice(1))
          ?.scrollIntoView({ block: "start", behavior: "instant" });
      }
    }
  }
}
document.addEventListener("click", (event) => {
  const anchor = event.target.closest("a[href]");
  if (
    !anchor ||
    event.defaultPrevented ||
    event.button !== 0 ||
    event.metaKey ||
    event.ctrlKey ||
    event.shiftKey ||
    event.altKey ||
    anchor.target ||
    anchor.download
  )
    return;
  const url = new URL(anchor.href);
  if (
    url.origin !== location.origin ||
    /^\/(admin|api|api-auth)(\/|$)/.test(url.pathname) ||
    anchor.getAttribute("href").startsWith("#")
  )
    return;
  event.preventDefault();
  navigate(url.pathname + url.search + url.hash);
});
document.querySelector("#menu-toggle").addEventListener("click", (event) => {
  const open = document.querySelector("#main-nav").classList.toggle("open");
  event.currentTarget.setAttribute("aria-expanded", String(open));
});
document.addEventListener("keydown", (event) => {
  if (event.key === "Escape") {
    document.querySelector("#main-nav").classList.remove("open");
    document
      .querySelector("#menu-toggle")
      .setAttribute("aria-expanded", "false");
  }
});
window.addEventListener("popstate", render);
window.addEventListener("routechange", render);
window.addEventListener("authchange", updateAuthNav);
updateAuthNav();
render();
window.addEventListener('authsync',()=>{if(location.pathname==='/account/')render();});
