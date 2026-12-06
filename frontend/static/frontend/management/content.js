import { mediaURL, plain, showError, normalizeDigits } from "../ui.js";
import {
  api,
  e,
  fa,
  icon,
  date,
  money,
  badge,
  pageTitle,
  table,
  pager,
  filterBar,
  bindFilters,
  go,
  confirmAction,
  toast,
  inputDate,
  isoDate,
} from "./shared.js";
import { initializeNewsEditor, newsEditorValue } from "./editor.js";

const contentStatuses = [
  ["draft", "پیش‌نویس"],
  ["published", "منتشرشده"],
];
function thumbnail(url, symbol = "news") {
  return url
    ? `<img class="table-thumb" src="${mediaURL(url)}" alt="" loading="lazy">`
    : `<span class="table-thumb-fallback">${icon(symbol)}</span>`;
}
function option(value, label, selected) {
  return `<option value="${e(value)}" ${value === selected ? "selected" : ""}>${e(label)}</option>`;
}
function bindDelete(root, resource, title) {
  root.querySelectorAll("[data-delete]").forEach((button) =>
    button.addEventListener("click", async () => {
      const id = button.dataset.delete;
      if (
        !(await confirmAction(
          `حذف ${title}`,
          `«${button.dataset.title}» حذف می‌شود. این عملیات قابل برگشت نیست.`,
          { label: `حذف ${title}`, danger: true },
        ))
      )
        return;
      button.disabled = true;
      try {
        await api(`${resource}/${id}/`, { method: "DELETE" });
        toast(`${title} حذف شد.`);
        go(location.pathname + location.search, true);
      } catch (error) {
        toast(error.message);
        button.disabled = false;
      }
    }),
  );
}
function setSaving(form, saving) {
  form.querySelectorAll('[type="submit"]').forEach((button) => {
    button.disabled = saving;
  });
  form.setAttribute("aria-busy", String(saving));
}
function filePayload(data, fileName, file, clear) {
  if (file && file.size) {
    if (file.size > 5 * 1024 * 1024)
      throw new Error("حجم تصویر باید حداکثر ۵ مگابایت باشد.");
    const formData = new FormData();
    Object.entries(data).forEach(([key, value]) =>
      formData.set(key, value === null ? "" : String(value)),
    );
    formData.set(fileName, file);
    return formData;
  }
  return clear ? { ...data, [fileName]: null } : data;
}
function bindFilePreview(root, inputId, containerId, existing) {
  const input = root.querySelector("#" + inputId),
    container = root.querySelector("#" + containerId);
  let objectURL;
  input.addEventListener("change", () => {
    if (objectURL) URL.revokeObjectURL(objectURL);
    const file = input.files[0];
    if (file && file.type.startsWith("image/")) {
      objectURL = URL.createObjectURL(file);
      container.innerHTML = `<img src="${e(objectURL)}" alt="پیش‌نمایش تصویر انتخاب‌شده">`;
    } else
      container.innerHTML = existing
        ? `<img src="${mediaURL(existing)}" alt="تصویر فعلی">`
        : icon("file");
  });
  return () => {
    if (objectURL) URL.revokeObjectURL(objectURL);
  };
}

export async function newsList() {
  const data = await api("news/?" + new URLSearchParams(location.search));
  return {
    title: "خبرها و اطلاعیه‌ها",
    html:
      pageTitle(
        "خبرها و اطلاعیه‌ها",
        `${fa(data.count)} خبر و اطلاعیه در کانون`,
        `<a class="button" href="/admin/news/new/">+ خبر جدید</a>`,
      ) +
      filterBar({
        placeholder: "جستجو در عنوان و متن خبر…",
        filters: [
          { name: "status", label: "همهٔ وضعیت‌ها", options: contentStatuses },
        ],
      }) +
      `<section class="management-card table-card">${table(["عنوان خبر", "وضعیت", "زمان انتشار", "آخرین ویرایش", "عملیات"], data.results.map((article) => `<tr><td><a href="/admin/news/${article.id}/edit/" class="table-title">${thumbnail(article.cover)}${e(article.title)}</a></td><td>${badge(article.status)}</td><td>${date(article.published_at)}</td><td>${date(article.updated_at)}</td><td><div class="row-actions"><a class="table-link" href="/admin/news/${article.id}/edit/">ویرایش</a><a class="table-link" href="/news/${article.id}/" target="_blank" rel="noopener">نمایش ↗</a><button type="button" class="link-button link-danger" data-delete="${article.id}" data-title="${e(article.title)}">حذف</button></div></td></tr>`).join(""), "خبرها و اطلاعیه‌ها")}</section>${pager(data)}`,
    bind(root) {
      bindFilters(root);
      bindDelete(root, "news", "خبر");
    },
  };
}

export async function newsEditor(id) {
  const article = id
    ? await api(`news/${id}/`)
    : {
        title: "",
        body: "",
        cover: null,
        status: "draft",
        published_at: new Date().toISOString(),
        images: [],
      };
  let savedId = id,
    photos = article.images.map((photo) => ({ ...photo, removed: false }));
  const objectURLs = [];
  return {
    title: id ? "ویرایش خبر" : "خبر جدید",
    html:
      pageTitle(
        id ? "ویرایش خبر و اطلاعیه" : "ثبت خبر و اطلاعیهٔ جدید",
        "متن، تصاویر و وضعیت انتشار خبر را تنظیم کنید.",
        '<a class="button button-outline" href="/admin/news/">بازگشت به خبرها</a>',
      ) +
      `<form id="news-editor"><div class="management-editor-grid"><div><section class="management-card"><h2 class="editor-heading">محتوای خبر</h2><div class="form-field"><label for="news-title">عنوان خبر <span class="required">*</span></label><input id="news-title" name="title" required maxlength="250" value="${e(article.title)}" placeholder="عنوان خبر یا اطلاعیه را وارد کنید"></div><div class="form-field spaced"><label for="news-body">متن خبر <span class="required">*</span></label><textarea id="news-body" name="body" rows="14">${e(article.body)}</textarea><span class="field-help">می‌توانید تصویر را در میان پاراگراف‌ها قرار دهید.</span></div></section><section class="management-card"><h2 class="editor-heading">تصاویر بیشتر خبر</h2><p class="field-help">تصاویر گالری در پایین خبر نمایش داده می‌شوند.</p><div id="news-gallery" class="gallery-grid"></div><div class="form-field gallery-add"><label for="gallery-files">افزودن تصاویر گالری</label><input id="gallery-files" type="file" multiple accept=".jpg,.jpeg,.png,.webp"><span class="field-help">حداکثر ۵ مگابایت برای هر تصویر</span></div></section></div><aside class="editor-sidebar"><section class="management-card"><h2>انتشار خبر</h2><div class="form-field"><label for="news-status">وضعیت</label><select id="news-status" name="status">${contentStatuses.map(([value, label]) => option(value, label, article.status)).join("")}</select></div><div class="form-field"><label for="news-published">زمان انتشار</label><input id="news-published" name="published_at" type="text" data-persian-picker="datetime" readonly placeholder="۱۴۰۵/۰۱/۱۵ ۱۴:۳۰" inputmode="text" required dir="ltr" value="${inputDate(article.published_at)}"><span class="field-help">تاریخ و ساعت ایران را از تقویم انتخاب کنید.</span></div><div class="editor-actions"><button type="submit" class="button">ذخیرهٔ خبر</button>${id ? `<a href="/news/${id}/" class="button button-outline" target="_blank" rel="noopener">مشاهده در سایت ↗</a>` : ""}</div><p class="editor-note">خبر پیش‌نویس یا خبر با زمان انتشار آینده، برای بازدیدکنندگان عمومی نمایش داده نمی‌شود.</p><div class="form-error" data-error role="alert" hidden></div></section><section class="management-card"><h2>تصویر اصلی</h2><div class="upload-preview" id="cover-preview">${article.cover ? `<img src="${mediaURL(article.cover)}" alt="تصویر اصلی فعلی">` : icon("news")}</div><div class="form-field"><label for="news-cover">انتخاب تصویر اصلی</label><input id="news-cover" type="file" accept=".jpg,.jpeg,.png,.webp"></div>${article.cover ? '<label class="builder-checkbox"><input type="checkbox" id="remove-cover"> حذف تصویر اصلی فعلی</label>' : ""}</section></aside></div></form>`,
    async bind(root) {
      const form = root.querySelector("#news-editor"),
        gallery = root.querySelector("#news-gallery");
      const previewCleanup = bindFilePreview(
        root,
        "news-cover",
        "cover-preview",
        article.cover,
      );
      const paint = () => {
        gallery.innerHTML = photos
          .map((photo, index) =>
            photo.removed
              ? ""
              : `<div class="gallery-item"><img src="${photo.preview ? e(photo.preview) : mediaURL(photo.image)}" alt="تصویر گالری"><input aria-label="توضیح تصویر ${index + 1}" data-photo-caption="${index}" maxlength="250" value="${e(photo.caption || "")}" placeholder="توضیح تصویر"><button type="button" data-photo-remove="${index}" class="link-button link-danger">حذف تصویر</button></div>`,
          )
          .join("");
      };
      paint();
      gallery.addEventListener("input", (event) => {
        if (event.target.dataset.photoCaption !== undefined)
          photos[Number(event.target.dataset.photoCaption)].caption =
            event.target.value;
      });
      gallery.addEventListener("click", (event) => {
        const button = event.target.closest("[data-photo-remove]");
        if (button) {
          photos[Number(button.dataset.photoRemove)].removed = true;
          paint();
        }
      });
      root
        .querySelector("#gallery-files")
        .addEventListener("change", (event) => {
          for (const file of event.target.files) {
            const preview = URL.createObjectURL(file);
            objectURLs.push(preview);
            photos.push({ file, preview, caption: "", removed: false });
          }
          event.target.value = "";
          paint();
        });
      form.addEventListener("submit", async (event) => {
        event.preventDefault();
        setSaving(form, true);
        try {
          const body = await newsEditorValue(root.querySelector("#news-body"));
          if (!plain(body).trim() && !/<img\b/i.test(body))
            throw new Error("متن خبر را وارد کنید.");
          const payload = filePayload(
            {
              title: form.elements.title.value.trim(),
              body,
              status: form.elements.status.value,
              published_at: isoDate(form.elements.published_at.value),
            },
            "cover",
            root.querySelector("#news-cover").files[0],
            root.querySelector("#remove-cover")?.checked,
          );
          const result = await api(savedId ? `news/${savedId}/` : "news/", {
            method: savedId ? "PATCH" : "POST",
            data: payload,
          });
          savedId = result.id;
          history.replaceState({}, "", `/admin/news/${savedId}/edit/`);
          for (let index = 0; index < photos.length; index++) {
            const photo = photos[index];
            if (photo.removed) {
              if (photo.id) {
                await api(`news-images/${photo.id}/`, { method: "DELETE" });
                photo.id = null;
              }
              continue;
            }
            if (photo.id)
              await api(`news-images/${photo.id}/`, {
                method: "PATCH",
                data: { caption: photo.caption, position: index },
              });
            else {
              if (photo.file.size > 5 * 1024 * 1024)
                throw new Error(
                  "خبر ذخیره شد؛ حجم یکی از تصاویر گالری بیشتر از ۵ مگابایت است. تصویر را حذف یا جایگزین کنید.",
                );
              const data = new FormData();
              data.set("article", savedId);
              data.set("image", photo.file);
              data.set("caption", photo.caption);
              data.set("position", index);
              const uploaded = await api("news-images/", {
                method: "POST",
                data,
              });
              photo.id = uploaded.id;
            }
          }
          toast("خبر و تصاویر ذخیره شدند.");
          go("/admin/news/");
        } catch (error) {
          showError(form, error);
        } finally {
          setSaving(form, false);
        }
      });
      try {
        await initializeNewsEditor(root.querySelector("#news-body"));
      } catch {
        toast("ویرایشگر بارگذاری نشد؛ می‌توانید متن را در کادر وارد کنید.");
      }
      return () => {
        previewCleanup();
        objectURLs.forEach((url) => URL.revokeObjectURL(url));
      };
    },
  };
}

export async function programsList() {
  const data = await api("programs/?" + new URLSearchParams(location.search));
  return {
    title: "کلاس‌ها و اردوها",
    html:
      pageTitle(
        "کلاس‌ها و اردوها",
        `${fa(data.count)} برنامه در کانون`,
        `<a class="button" href="/admin/programs/new/">+ برنامهٔ جدید</a>`,
      ) +
      filterBar({
        placeholder: "جستجوی عنوان یا توضیحات برنامه…",
        filters: [
          {
            name: "kind",
            label: "همهٔ برنامه‌ها",
            options: [
              ["class", "کلاس"],
              ["camp", "اردو"],
              ["event", "رویداد"],
            ],
          },
          {
            name: "status",
            label: "همهٔ وضعیت‌ها",
            options: [...contentStatuses, ["archived", "بایگانی"]],
          },
        ],
      }) +
      `<section class="management-card table-card">${table(["عنوان برنامه", "نوع", "وضعیت", "ثبت‌نام", "مبلغ", "عملیات"], data.results.map((program) => `<tr><td><a class="table-title" href="/admin/programs/${program.id}/edit/">${thumbnail(program.poster, "book")}${e(program.title)}</a></td><td>${program.kind === "camp" ? "اردو" : "کلاس"}</td><td>${badge(program.status)}</td><td><span class="soft-pill">${program.registration_enabled===false ? "اطلاع‌رسانی" : program.registration_open ? "فعال" : "غیرفعال"}</span></td><td>${money(program.price)}</td><td><div class="row-actions"><a class="table-link" href="/admin/programs/${program.id}/edit/">ویرایش</a><a class="table-link" href="/admin/programs/${program.id}/form/">فرم‌ساز</a><a class="table-link" href="/admin/registrations/?program=${program.id}">شرکت‌کنندگان</a><button type="button" class="link-button link-danger" data-delete="${program.id}" data-title="${e(program.title)}">حذف</button></div></td></tr>`).join(""), "کلاس‌ها و اردوها")}</section>${pager(data)}`,
    bind(root) {
      bindFilters(root);
      bindDelete(root, "programs", "برنامه");
    },
  };
}

export async function programEditor(id) {
  const program = id
    ? await api(`programs/${id}/`)
    : {
        title: "",
        description: "",
        kind: "class",
        category: "",
        poster: null,
        status: "draft",
        price: "0",
        requires_initial_approval: false,
        number_of_sessions: null,
        age_group: "",
        capacity: null,
        login_required: true,
        registration_open: false,
        registration_starts_at: null,
        registration_ends_at: null,
      };
  return {
    title: id ? "ویرایش برنامه" : "برنامهٔ جدید",
    html:
      pageTitle(
        id ? "ویرایش کلاس یا اردو" : "ایجاد کلاس یا اردوی جدید",
        "اطلاعات برنامه و شرایط ثبت‌نام را تنظیم کنید.",
        '<a class="button button-outline" href="/admin/programs/">بازگشت به برنامه‌ها</a>',
      ) +
      `<form id="program-editor"><div class="management-editor-grid"><div><section class="management-card"><h2 class="editor-heading">مشخصات برنامه</h2><div class="form-grid"><div class="form-field full"><label for="program-title">عنوان برنامه <span class="required">*</span></label><input id="program-title" name="title" required maxlength="200" value="${e(program.title)}"></div><div class="form-field"><label for="program-kind">نوع برنامه</label><select id="program-kind" name="kind">${option("class", "کلاس", program.kind)}${option("camp", "اردو", program.kind)}${option("event", "رویداد", program.kind)}</select></div><div class="form-field"><label for="program-category">دسته‌بندی</label><input id="program-category" name="category" maxlength="200" value="${e(program.category)}" placeholder="مثلاً فرهنگی یا قرآنی"></div><div class="form-field"><label for="program-age">گروه سنی</label><input id="program-age" name="age_group" maxlength="50" value="${e(program.age_group)}"></div><div class="form-field"><label for="program-sessions">تعداد جلسات</label><input id="program-sessions" name="number_of_sessions" type="number" min="0" step="1" value="${program.number_of_sessions ?? ""}" dir="ltr"></div><div class="form-field"><label for="program-date">تاریخ و ساعت برگزاری</label><input id="program-date" name="starts_at" type="text" data-persian-picker="datetime" readonly placeholder="۱۴۰۵/۰۱/۱۵ ۱۴:۳۰" inputmode="text" dir="ltr" value="${inputDate(program.starts_at)}"><span class="field-help">تاریخ و ساعت ایران را از تقویم انتخاب کنید.</span></div><div class="form-field"><label for="program-venue">محل برگزاری</label><input id="program-venue" name="venue" maxlength="250" value="${e(program.venue || '')}"></div><div class="form-field"><label for="program-instructor">مربی</label><input id="program-instructor" name="instructor" maxlength="150" value="${e(program.instructor || '')}"></div><div class="form-field"><label for="program-schedule">برنامه جلسات</label><input id="program-schedule" name="schedule" maxlength="250" value="${e(program.schedule || '')}"></div><div class="form-field full"><label for="program-description">توضیحات برنامه <span class="required">*</span></label><textarea id="program-description" name="description" rows="7" required>${e(program.description)}</textarea></div></div></section><section class="management-card"><h2 class="editor-heading">شرایط ثبت‌نام</h2><div class="form-grid"><div class="form-field"><label for="program-price">هزینه به تومان <span class="required">*</span></label><input id="program-price" name="price" inputmode="numeric" required value="${e(program.price)}" dir="ltr"><span class="field-help">برای برنامهٔ رایگان، صفر وارد کنید.</span></div><div class="form-field"><label for="program-capacity">ظرفیت کل</label><input id="program-capacity" name="capacity" type="number" min="1" step="1" value="${program.capacity ?? ""}" dir="ltr"><span class="field-help">خالی یعنی ظرفیت نامحدود.</span></div><div class="form-field"><label for="program-start">شروع ثبت‌نام</label><input id="program-start" name="registration_starts_at" type="text" data-persian-picker="datetime" readonly placeholder="۱۴۰۵/۰۱/۱۵ ۱۴:۳۰" inputmode="text" dir="ltr" value="${inputDate(program.registration_starts_at)}"></div><div class="form-field"><label for="program-end">پایان ثبت‌نام</label><input id="program-end" name="registration_ends_at" type="text" data-persian-picker="datetime" readonly placeholder="۱۴۰۵/۰۱/۱۵ ۱۴:۳۰" inputmode="text" dir="ltr" value="${inputDate(program.registration_ends_at)}"></div></div><p class="editor-note">تاریخ‌ها شمسی و زمان‌ها مطابق ساعت ایران هستند.</p><label class="switch-row"><span><strong>ثبت‌نام برنامه باز باشد</strong><small>تنها برنامهٔ منتشرشده در بازهٔ مجاز، ثبت‌نام می‌پذیرد.</small></span><input id="program-open" type="checkbox" ${program.registration_open ? "checked" : ""}></label><label class="switch-row"><span><strong>ورود به حساب برای ثبت‌نام اجباری باشد</strong><small>با غیرفعال‌کردن، ثبت‌نام مهمان هم مجاز است.</small></span><input id="program-login" type="checkbox" ${program.login_required ? "checked" : ""}></label></section></div><aside class="editor-sidebar"><section class="management-card"><h2>انتشار و ذخیره</h2><div class="form-field"><label for="program-status">وضعیت برنامه</label><select id="program-status" name="status">${[...contentStatuses, ["archived", "بایگانی"]].map(([value, label]) => option(value, label, program.status)).join("")}</select></div><div class="editor-actions"><button type="submit" class="button">ذخیرهٔ برنامه</button><button type="submit" class="button button-outline" data-next="form">ذخیره و تنظیم فرم</button></div>${id ? `<a class="button button-outline button-wide spaced" href="/admin/registrations/?program=${id}">مدیریت شرکت‌کنندگان</a><a class="table-link spaced" style="display:block" href="/admin/programs/${id}/form/">رفتن به فرم‌ساز ←</a>` : ""}<p class="editor-note">اطلاعات فرم اختصاصی در صفحهٔ فرم‌ساز مدیریت می‌شود.</p><div class="form-error" data-error role="alert" hidden></div></section><section class="management-card"><h2>پوستر برنامه</h2><div class="upload-preview" id="poster-preview">${program.poster ? `<img src="${mediaURL(program.poster)}" alt="پوستر فعلی">` : icon("book")}</div><div class="form-field"><label for="program-poster">انتخاب پوستر</label><input id="program-poster" type="file" accept=".jpg,.jpeg,.png,.webp"></div>${program.poster ? '<label class="builder-checkbox"><input type="checkbox" id="remove-poster"> حذف پوستر فعلی</label>' : ""}</section></aside></div></form>`,
    bind(root) {
      const form = root.querySelector("#program-editor");
      const approvalSetting=document.createElement("label");
      approvalSetting.className="switch-row";
      approvalSetting.id="initial-approval-setting";
      approvalSetting.innerHTML=`<span><strong>نیازمند تأیید اولیه مدیر قبل از پرداخت باشد</strong><small>پس از تأیید اولیه، شرکت‌کننده ۲۴ ساعت برای ارسال رسید فرصت دارد.</small></span><input id="requires-initial-approval" type="checkbox" ${program.requires_initial_approval ? "checked" : ""}>`;
      root.querySelector("#program-price").closest(".form-field").after(approvalSetting);
      // Registration settings use the existing editor and submit flow.
      if(!program.fields?.some(field=>field.system_role==="registrant_mobile")) {
        const notice=document.createElement("div"); notice.className="notice";
        notice.innerHTML=`برای فعال‌سازی جدید یا مجدد ثبت‌نام، ابتدا برنامه را با فرم غیرفعال ذخیره کنید؛ سپس در فرم‌ساز فیلد شماره تماس با کاربرد «شماره موبایل ثبت‌نام‌کننده» اضافه کنید.${id ? ` <a href="/admin/programs/${id}/form/">تنظیم فرم‌ساز ←</a>` : ""}`;
        form.prepend(notice);
      }
      const settings=document.createElement("section");
      settings.className="management-card";
      settings.innerHTML=`<h2 class="editor-heading">نوع ثبت‌نام و ظرفیت</h2><div class="form-field"><label for="registration-enabled">ثبت‌نام برنامه</label><select id="registration-enabled" name="registration_enabled"><option value="true">دارای ثبت‌نام</option><option value="false">اطلاع‌رسانی، بدون ثبت‌نام</option></select></div><div data-capacity-settings><div class="form-field"><label for="capacity-mode">نوع ظرفیت</label><select id="capacity-mode" name="capacity_mode"><option value="shared">عمومی</option><option value="segmented">تفکیک‌شده</option></select></div><div data-group-settings>${["women","men"].map(key => `<div class="form-field"><label><input type="checkbox" id="${key}-enabled"> گروه ${key==="women" ? "خانم‌ها" : "آقایان"} فعال</label><label for="${key}-capacity">ظرفیت ${key==="women" ? "خانم‌ها" : "آقایان"}</label><input type="number" min="0" step="1" id="${key}-capacity" name="${key}_capacity" value="${program[key+"_capacity"] ?? ""}"></div>`).join("")}</div><p class="editor-note">حداقل یک گروه فعال باشد. ظرفیت جدید نباید کمتر از ثبت‌نام‌های مؤثر باشد. سوابق بدون گروه مانع تغییر به ظرفیت تفکیکی می‌شوند.</p></div>`;
      root.querySelector("#program-capacity").closest("section").before(settings);
      settings.querySelector("#registration-enabled").value=String(program.registration_enabled!==false);
      settings.querySelector("#capacity-mode").value=program.capacity_mode || "shared";
      ["women","men"].forEach(key => settings.querySelector("#"+key+"-enabled").checked=!!program[key+"_enabled"]);
      const ages=document.createElement("div"); ages.className="form-grid";
      ages.innerHTML=`<p class="editor-note full">سن بر اساس تاریخ شروع برنامه کنترل می‌شود. ابتدا برنامه را پیش‌نویس و فرم را با یک فیلد «تاریخ تولد شرکت‌کننده» ذخیره کنید، سپس انتشار و ثبت‌نام را فعال کنید.</p>${["","women_","men_"].map(prefix=>`<fieldset class="full" data-age-prefix="${prefix}"><legend>محدودیت سنی ${prefix==="women_" ? "خانم‌ها" : prefix==="men_" ? "آقایان" : "عمومی"}</legend><div class="form-grid">${["min_age","max_age"].map(key=>`<div class="form-field"><label for="age-${prefix+key}">${key==="min_age" ? "حداقل سن" : "حداکثر سن"}</label><input type="number" min="0" max="130" step="1" id="age-${prefix+key}" name="${prefix+key}" value="${program[prefix+key] ?? ""}"></div>`).join("")}</div></fieldset>`).join("")}`;
      const identity=document.createElement('div');identity.className='full';
      identity.innerHTML=`<label class="switch-row"><span><strong>جلوگیری از ثبت‌نام تکراری با کد ملی</strong><small>هر شرکت‌کننده یک ثبت‌نام فعال در این برنامه؛ موبایل و حساب مشترک مجاز است.</small></span><input id="prevent-duplicate-national-id" type="checkbox" ${program.prevent_duplicate_national_id ? 'checked' : ''}></label><p class="editor-note">برای فعال‌سازی، در فرم‌ساز یک فیلد متن کوتاهِ اجباری با کاربرد «کد ملی شرکت‌کننده» تعریف کنید. سوابق قدیمی بدون کد ملی حدس زده نمی‌شوند. پس از رد یا لغو، درخواست جدید مجاز است.</p>`;
      settings.querySelector('[data-capacity-settings]').append(identity);
      settings.querySelector("[data-capacity-settings]").append(ages);
      const updateSettings=() => {
        const enabled=settings.querySelector("#registration-enabled").value==="true";
        const segmented=settings.querySelector("#capacity-mode").value==="segmented";
        settings.querySelector("[data-capacity-settings]").hidden=!enabled;
        settings.querySelector("[data-group-settings]").hidden=!segmented;
        ages.querySelectorAll("[data-age-prefix]").forEach(node => { const prefix=node.dataset.agePrefix; node.hidden=prefix ? !segmented || !settings.querySelector("#"+prefix.slice(0,-1)+"-enabled").checked : segmented; });
        ["women","men"].forEach(key => { const input=settings.querySelector("#"+key+"-capacity"); input.disabled=!enabled || !segmented || !settings.querySelector("#"+key+"-enabled").checked; input.required=!input.disabled; });
        root.querySelector("#program-capacity").closest(".form-field").hidden=!enabled || segmented;
        ["#program-start","#program-end","#program-open","#program-login"].forEach(selector => { const node=root.querySelector(selector); node.closest(".form-field,.switch-row").hidden=!enabled; });
        root.querySelector("#program-price").closest(".form-field").hidden=!enabled;
        approvalSetting.hidden=!enabled || Number(normalizeDigits(root.querySelector("#program-price").value || "0").replace(/[٬,\s]/g,""))<=0;
        if(approvalSetting.hidden) root.querySelector("#requires-initial-approval").checked=false;
      };
      settings.addEventListener("change",updateSettings); updateSettings();
      root.querySelector("#program-price").addEventListener("input",updateSettings);
      const previewCleanup = bindFilePreview(
        root,
        "program-poster",
        "poster-preview",
        program.poster,
      );
      form.addEventListener("submit", async (event) => {
        event.preventDefault();
        const next = event.submitter?.dataset.next;
        setSaving(form, true);
        try {
          const data = Object.fromEntries(new FormData(form));
          data.price = normalizeDigits(data.price).replace(/[٬,\s]/g, "");
          if (!/^\d+$/.test(data.price))
            throw new Error(
              "مبلغ را به تومان و با عدد صحیح غیرمنفی وارد کنید.",
            );
          data.requires_initial_approval=root.querySelector("#requires-initial-approval").checked && Number(data.price)>0;
          data.number_of_sessions = data.number_of_sessions
            ? Number(data.number_of_sessions)
            : null;
          data.capacity = data.capacity ? Number(data.capacity) : null;
          ["min_age","max_age","women_min_age","women_max_age","men_min_age","men_max_age"].forEach(key=> { const value=root.querySelector('[name="'+key+'"]').value; data[key]=value==="" ? null : Number(value); });
          data.registration_enabled=root.querySelector("#registration-enabled").value==="true";
          data.capacity_mode=root.querySelector("#capacity-mode").value;
          ["women","men"].forEach(key => { data[key+"_enabled"]=root.querySelector("#"+key+"-enabled").checked; const value=root.querySelector("#"+key+"-capacity").value; data[key+"_capacity"]=value==="" ? null : Number(value); });
          data.starts_at = isoDate(data.starts_at);
          data.registration_starts_at = isoDate(data.registration_starts_at);
          data.registration_ends_at = isoDate(data.registration_ends_at);
          data.registration_open = root.querySelector("#program-open").checked;
          data.login_required = root.querySelector("#program-login").checked;
          data.prevent_duplicate_national_id=root.querySelector("#prevent-duplicate-national-id").checked;
          const payload = filePayload(
            data,
            "poster",
            root.querySelector("#program-poster").files[0],
            root.querySelector("#remove-poster")?.checked,
          );
          const result = await api(id ? `programs/${id}/` : "programs/", {
            method: id ? "PATCH" : "POST",
            data: payload,
          });
          toast("برنامه ذخیره شد.");
          go(
            next === "form"
              ? `/admin/programs/${result.id}/form/`
              : "/admin/programs/",
          );
        } catch (error) {
          showError(form, error);
        } finally {
          setSaving(form, false);
        }
      });
      return previewCleanup;
    },
  };
}
