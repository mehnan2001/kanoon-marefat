const ROOT = "/api/v1/";
export const storage = {
  get(key) {
    try {
      return sessionStorage.getItem(`marefat:${key}`);
    } catch {
      return null;
    }
  },
  set(key, value) {
    try {
      sessionStorage.setItem(`marefat:${key}`, value);
    } catch {
      /* Session persistence is optional. */
    }
  },
  remove(key) {
    try {
      sessionStorage.removeItem(`marefat:${key}`);
    } catch {
      /* No stored value. */
    }
  },
};
// Browser identity comes only from the server session; never persist credentials.
let user = null;
let authVersion = 0;
export const token = () => user ? 'session' : null; // Existing UI signed-in predicate.
const authChannel = typeof BroadcastChannel !== 'undefined' ? new BroadcastChannel('marefat-session') : null;
export function setAuth(data) {
  authVersion++;
  user = data?.user || null;
  storage.remove('auth');storage.remove('user');
  window.dispatchEvent(new Event('authchange'));
  authChannel?.postMessage('changed');
}
export function currentUser() { return user; }
let checking;
export function syncAuth() {
  if (checking) return checking;
  const version = authVersion;
  checking = (async()=> {
    const response = await fetch(ROOT+'auth/me/',{credentials:'same-origin',cache:'no-store',headers:{Accept:'application/json'}});
    if (!response.ok && ![401,403].includes(response.status)) return;
    const next = response.ok ? await response.json() : null;
    if(version!==authVersion) return;
    const changed = JSON.stringify(user)!==JSON.stringify(next);
    user=next;
    storage.remove('auth');storage.remove('user');
    window.dispatchEvent(new Event('authchange'));
    if(changed) window.dispatchEvent(new Event('authsync'));
  })().catch(()=>{}).finally(()=>{checking=null;});
  return checking;
}
authChannel?.addEventListener('message',()=>syncAuth());
window.addEventListener('focus',()=>syncAuth());
window.addEventListener('pageshow',()=>syncAuth());
document.addEventListener('visibilitychange',()=>{if(!document.hidden)syncAuth();});
// Authentication is ancillary to the public shell; do not block initial rendering on auth/me.
syncAuth();
export function clearTracking() {
  try {
    for (const key of Object.keys(sessionStorage))
      if (
        key.startsWith("marefat:otp:") ||
        key.startsWith("marefat:tracking:") ||
        key.startsWith("marefat:program-registration:") ||
        key.startsWith("marefat:registration-attempt:") ||
        key.startsWith("marefat:created:")
      )
        sessionStorage.removeItem(key);
  } catch {
    /* No persistent session available. */
  }
}
const labels = {
  username: "نام کاربری",
  password: "رمز عبور",
  email: "ایمیل",
  first_name: "نام",
  last_name: "نام خانوادگی",
  submission_key: "درخواست ثبت‌نام",
  prevent_duplicate_national_id: "کنترل کد ملی",
  phone: "شماره تماس",
  mobile: "شماره موبایل",
  phone_number: "شماره تماس",
  full_name: "نام و نام خانوادگی",
  program: "برنامه",
  starts_at: "تاریخ شروع برنامه",
  min_age: "حداقل سن",
  max_age: "حداکثر سن",
  women_min_age: "حداقل سن خانم‌ها",
  women_max_age: "حداکثر سن خانم‌ها",
  men_min_age: "حداقل سن آقایان",
  men_max_age: "حداکثر سن آقایان",
  system_role: "کاربرد سیستمی",
  registration_group: "گروه ثبت‌نام",
  reason: "دلیل",
  scopes: "بخش‌های قابل اصلاح",
  public_message: "توضیح قابل‌نمایش",
  internal_note: "یادداشت داخلی",
  ownership_verified: "احراز مالکیت",
  receipt: "رسید",
  reference: "شماره پیگیری",
  paid_at: "زمان پرداخت",
  answers: "پاسخ‌های فرم",
  non_field_errors: "",
  detail: "",
};
export function errorMessage(data) {
  if (typeof data === "string") return data;
  if (Array.isArray(data)) return data.map(errorMessage).join("\n");
  if (data && typeof data === "object")
    return Object.entries(data)
      .map(
        ([key, value]) =>
          `${labels[key] ?? key}${(labels[key] ?? key) ? ": " : ""}${errorMessage(value)}`,
      )
      .join("\n");
  return "درخواست انجام نشد. دوباره تلاش کنید.";
}
export class APIError extends Error {
  constructor(status, data, retryAfter = 0) {
    const displayData=data && typeof data==='object' && !Array.isArray(data)
      ? Object.fromEntries(Object.entries(data).filter(([key])=>key!=='code')) : data;
    super(
      data?.detail ? errorMessage(data.detail) : status === 429 && !data
        ? "تعداد درخواست‌ها زیاد است. کمی بعد دوباره تلاش کنید."
        : errorMessage(displayData),
    );
    this.status = status;
    this.data = data;
    this.retryAfter = Math.max(0,Number(retryAfter) || 0);
  }
}
export function sameOriginURL(value) {
  const url = new URL(value, location.origin);
  if (
    url.origin !== location.origin ||
    !["http:", "https:"].includes(url.protocol)
  )
    throw new Error("آدرس درخواست معتبر نیست.");
  return url;
}
export async function api(
  path,
  { method = "GET", data, signal } = {},
) {
  await syncAuth();
  const url = sameOriginURL(
    path.startsWith("/") || /^https?:/.test(path) ? path : ROOT + path,
  );
  const headers = { Accept: "application/json" };

  // Session auth (e.g. an administrator previewing the site) still requires CSRF.
  const csrf = document.cookie
    .split("; ")
    .find((value) => value.startsWith("csrftoken="));
  if (csrf) headers["X-CSRFToken"] = decodeURIComponent(csrf.slice(10));
  let body;
  if (data instanceof FormData) body = data;
  else if (data !== undefined) {
    headers["Content-Type"] = "application/json";
    body = JSON.stringify(data);
  }
  let response;
  try {
    response = await fetch(url, {
      method,
      headers,
      body,
      credentials: "same-origin",
      signal,
    });
  } catch (error) {
    if (error.name === "AbortError") throw error;
    throw new Error(
      "ارتباط با سرور برقرار نشد. اتصال را بررسی و دوباره تلاش کنید.",
    );
  }
  const result =
    response.status === 204
      ? null
      : await response
          .json()
          .catch(() => ({ detail: "سرور پاسخ قابل‌خواندن برنگرداند." }));
  if (!response.ok) {
    if ([401,403].includes(response.status)) await syncAuth();
    throw new APIError(response.status, result, response.headers.get("Retry-After"));
  }
  return result;
}
export async function download(url, filename) {
  const headers = {};

  const response = await fetch(sameOriginURL(url), {
    headers,
    credentials: "same-origin",
  });
  if (!response.ok)
    throw new Error(
      "دریافت فایل ممکن نشد. دسترسی یا وضعیت فایل را بررسی کنید.",
    );
  const disposition = response.headers.get("Content-Disposition") || "";
  const original =
    disposition.match(/filename\*=UTF-8''([^;]+)/i) ||
    disposition.match(/filename="([^"]+)"/i);
  if (original) {
    try {
      filename = decodeURIComponent(original[1]);
    } catch {
      /* Keep the fallback filename. */
    }
  }
  if (!/\.[a-z0-9]+$/i.test(filename))
    filename +=
      {
        "image/png": ".png",
        "image/jpeg": ".jpg",
        "image/webp": ".webp",
        "application/pdf": ".pdf",
      }[response.headers.get("Content-Type")?.split(";")[0]] || "";
  const blobURL = URL.createObjectURL(await response.blob());
  const anchor = document.createElement("a");
  anchor.href = blobURL;
  anchor.download = filename;
  document.body.append(anchor);
  anchor.click();
  anchor.remove();
  setTimeout(() => URL.revokeObjectURL(blobURL), 30000);
}
