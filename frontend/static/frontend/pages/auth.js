import { api, setAuth, token } from "../api.js";
import {
  e,
  pageHeading,
  empty,
  showError,
  busy,
  normalizeDigits,
  toast,
} from "../ui.js";
import { navigate } from "../router.js";
import { authForm, bindPasswordToggles } from "../auth-form.js";
import { clearFieldErrors, fieldError, showFormError } from "../form-feedback.js";

export function safeNext() {
  const value = new URLSearchParams(location.search).get("next") || "/account/";
  return /^\/(?!\/)(?:programs\/\d+\/register\/|account\/|registrations\/[0-9a-f-]+\/)$/.test(
    value,
  )
    ? value
    : "/account/";
}
export function authPage(signup = false) {
  const next = safeNext(),
    title = signup ? "به جمع کانون بپیوند" : "خوش برگشتی!";
  return {
    title,
    html: authForm(signup,next),
    bind(root) {
      const form = root.querySelector("#auth-form");
      bindPasswordToggles(root);
      form.addEventListener("submit", async (event) => {
        event.preventDefault();
        clearFieldErrors(form);
        const data = Object.fromEntries(new FormData(form));
        if (signup && data.password !== data.password_confirm) {
          fieldError(form,"password_confirm","رمز عبور و تکرار آن یکسان نیستند.");
          showFormError(form, new Error("رمز عبور و تکرار آن یکسان نیستند."));
          return;
        }
        delete data.password_confirm;
        busy(form, true);
        try {
          const result = await api(`auth/${signup ? "signup" : "login"}/`, {
            method: "POST",
            data,
          });
          setAuth(result);
          toast(signup ? "حسابت ساخته شد. خوش آمدی!" : "با موفقیت وارد شدی.");
          navigate(next);
        } catch (error) {
          showFormError(form, error);
        } finally {
          busy(form, false);
        }
      });
    },
  };
}
export function loginRequired(next = "/account/") {
  return {
    title: "ورود به حساب",
    html:
      pageHeading("حساب کاربری", "برای دیدن این بخش، وارد حساب شو.", [
        ["حساب کاربری"],
      ]) +
      `<div class="container page-content">${empty("ادامهٔ مسیر با حساب کاربری", "ورود به حساب، ثبت‌نام‌ها و پرداخت‌هایت را یک‌جا در دسترست می‌گذارد.", `<div class="inline-actions" style="justify-content:center"><a class="button" href="/login/?next=${encodeURIComponent(next)}">ورود به حساب</a><a class="button button-outline" href="/signup/?next=${encodeURIComponent(next)}">ساخت حساب</a></div>`)}</div>`,
  };
}
