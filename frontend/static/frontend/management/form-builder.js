import { fromPersianDate, toPersianDate } from '../persian-date.js';
import { api, e, fa, icon, pageTitle, go, toast } from "./shared.js";
import { showError, busy } from "../ui.js";
import { formHTML, bindForm, DISPLAY_KINDS, splitPages } from "../form-renderer.js";

const kinds = [
  ["text", "متن کوتاه"],
  ["textarea", "متن بلند"],
  ["integer", "عدد صحیح"],
  ["decimal", "عدد اعشاری"],
  ["date", "تاریخ"],
  ["boolean", "بله یا خیر"],
  ["email", "ایمیل"],
  ["phone", "شماره تماس"],
  ["select", "تک‌گزینه‌ای"],
  ["multiselect", "چندگزینه‌ای"],
  ["file", "بارگذاری فایل"],
  ["page_break","صفحه جدید"],
  ["section_heading","عنوان بخش"],
  ["static_text","متن ثابت"],
  ["rules","قوانین"],
  ["divider","جداکننده"],
  ["acceptance","پذیرش قوانین"],
];
const hasChoices = (kind) => ["select", "multiselect"].includes(kind);
const randomKey=() => "field_"+[...crypto.getRandomValues(new Uint8Array(12))].map(value => value.toString(16).padStart(2,"0")).join("");
const profileOptions=[["","بدون اتصال"],["first_name","نام"],["last_name","نام خانوادگی"],["full_name","نام و نام خانوادگی"],["phone_number","شماره موبایل"],["email","ایمیل"]];
const presets={first_name:{kind:"text",label:"نام",profile_source:"first_name"},last_name:{kind:"text",label:"نام خانوادگی",profile_source:"last_name"},full_name:{kind:"text",label:"نام و نام خانوادگی",profile_source:"full_name"},profile_phone:{kind:"phone",label:"شماره موبایل",profile_source:"phone_number"},profile_email:{kind:"email",label:"ایمیل",profile_source:"email"}};
const ruleInputs=kind => ({text:[["min_length","حداقل طول"],["max_length","حداکثر طول"]],textarea:[["min_length","حداقل طول"],["max_length","حداکثر طول"]],email:[["min_length","حداقل طول"],["max_length","حداکثر طول"]],phone:[["min_length","حداقل طول"],["max_length","حداکثر طول"]],integer:[["min","حداقل عدد"],["max","حداکثر عدد"]],decimal:[["min","حداقل عدد"],["max","حداکثر عدد"]],date:[["min_date","از تاریخ"],["max_date","تا تاریخ"]],multiselect:[["min_choices","حداقل انتخاب"],["max_choices","حداکثر انتخاب"]]})[kind] || [];

export async function formBuilder(id) {
  const program = await api(`programs/${id}/`);
  let convertLegacy=false;
  let fields = program.fields.map((field) => ({
    ...field,
    choices: [...field.choices],
  }));
  const deletedIds = new Set();
  let openFieldKey = fields[0]?.key || null;
  let activePageIndex = 0;
  return {
    title: "فرم‌ساز ثبت‌نام",
    html:
      pageTitle(
        "فرم اختصاصی ثبت‌نام",
        program.title,
        `<a class="button button-outline" href="/admin/programs/${id}/edit/">بازگشت به برنامه</a>`,
      ) +
      `${program.registration_enabled===false ? '<div class="notice">این برنامه اطلاع‌رسانی است؛ فرم در سایت عمومی نمایش داده نمی‌شود. تنظیمات فرم برای فعال‌سازی آینده حفظ می‌شوند.</div>' : !program.registration_open ? '<div class="notice">فرم ثبت‌نام موقتاً غیرفعال است؛ پیش‌نمایش فقط برای بررسی مدیر در دسترس است.</div>' : ""}<div class="form-builder-layout"><form id="form-builder"><div><div class="notice">فرم جدید هیچ ورودی پیش‌فرضی ندارد. تمام سؤال‌ها و اطلاعات تماس را خودتان اضافه و مرتب کنید؛ اتصال پروفایل فقط پیش‌پرکردن است و پروفایل را تغییر نمی‌دهد. تغییر فرم، پاسخ‌ها و ساختار ذخیره‌شدهٔ ثبت‌نام‌های قبلی را تغییر نمی‌دهد.</div>${program.legacy_identity_fields ? '<div class="notice" id="legacy-form-notice">این فرم قدیمی، ورودی‌های ثابت نام و تماس را حفظ کرده است. <button type="button" class="button button-outline button-small" id="convert-legacy-fields">قابل‌ویرایش کردن فیلدهای قدیمی</button></div>' : ""}<section class="management-card"><div class="card-heading"><h2>فیلدهای فرم</h2><span class="soft-pill" id="field-count"></span></div><div class="builder-toolbar"><select id="new-field-kind" aria-label="نوع فیلد جدید">${[...kinds,...Object.entries(presets).map(([value,preset]) => [value,preset.label+" (پروفایل)"])].map(([value, label]) => `<option value="${value}">${label}</option>`).join("")}</select><button type="button" id="add-field" class="button">+ افزودن فیلد</button><button type="button" id="add-page" class="button button-outline">+ صفحه جدید</button></div><div id="builder-fields" class="builder-fields"></div><div class="form-error" data-error role="alert" hidden></div><div class="editor-actions"><button class="button" type="submit">ذخیرهٔ فرم ثبت‌نام</button><a class="button button-outline" href="/programs/${id}/register/" target="_blank" rel="noopener">مشاهدهٔ فرم در سایت ↗</a></div></section></div></form><aside class="management-card builder-preview"><span class="preview-tag">پیش‌نمایش فرم</span><h2>${e(program.title)}</h2><p>پیش‌نمایش تعاملی است؛ پاسخ آزمایشی و خطاها را بررسی کنید. ثبت‌نام واقعی ایجاد نمی‌شود.</p><div id="builder-preview-fields" class="spaced"></div></aside></div>`,
    bind(root) {
      const form = root.querySelector("#form-builder"),
        list = root.querySelector("#builder-fields");
      const oldPreview = root.querySelector('.builder-preview');
      oldPreview?.remove();
      const toolbar = root.querySelector('.builder-toolbar');
      const previewButton = document.createElement('button');
      previewButton.type = 'button'; previewButton.className = 'button button-outline';
      previewButton.textContent = 'پیش‌نمایش فرم'; previewButton.setAttribute('aria-haspopup','dialog');
      toolbar?.append(previewButton);
      const previewDialog = document.createElement('dialog');
      previewDialog.className = 'form-builder-preview-dialog';
      previewDialog.setAttribute('aria-labelledby','form-builder-preview-title');
      previewDialog.innerHTML = '<div class="form-builder-preview-shell"><div class="form-builder-preview-head"><div><span class="preview-tag">پیش‌نمایش آزمایشی</span><h2 id="form-builder-preview-title">پیش‌نمایش فرم ثبت‌نام</h2><p>این فرم فقط برای بررسی ظاهر و مراحل است و هیچ عملیات واقعی انجام نمی‌دهد.</p></div><div class="form-builder-preview-tools"><button type="button" class="button button-small button-outline" data-preview-size="desktop">دسکتاپ</button><button type="button" class="button button-small button-outline" data-preview-size="mobile">موبایل</button><button type="button" class="button button-small" data-preview-close>بستن</button></div></div><div class="form-builder-preview-viewport" data-preview-viewport><div id="builder-preview-fields" class="spaced"></div></div></div>';
      root.append(previewDialog);
      const previewHost = previewDialog.querySelector('#builder-preview-fields');
      let previewReturnFocus = null;
      const closePreview = () => { if(previewDialog.open) previewDialog.close(); previewReturnFocus?.focus(); previewReturnFocus=null; };
      previewButton.addEventListener('click',()=>{ readFields(); previewReturnFocus=previewButton; paintPreview(); previewDialog.showModal(); });
      previewDialog.addEventListener('click',event=>{ if(event.target===previewDialog || event.target.closest('[data-preview-close]')) closePreview(); });
      previewDialog.addEventListener('cancel',event=>{ event.preventDefault(); closePreview(); });
      previewDialog.addEventListener('close',()=>{ previewCleanup?.(); previewCleanup=null; });
      previewDialog.querySelectorAll('[data-preview-size]').forEach(button=>button.addEventListener('click',()=>{ previewDialog.querySelector('[data-preview-viewport]').dataset.previewSize=button.dataset.previewSize; }));
      toolbar?.insertAdjacentHTML('afterbegin', '<input class="builder-search" type="search" placeholder="جست‌وجوی عنوان فیلد…" aria-label="جست‌وجوی فیلد"><select class="builder-filter" aria-label="فیلتر نوع فیلد"><option value="">همه انواع</option>'+kinds.map(([value,label])=>`<option value="${value}">${label}</option>`).join('')+'</select>');
      const search = toolbar?.querySelector('.builder-search'), filter = toolbar?.querySelector('.builder-filter');
      const applyFilter = () => { const query=(search?.value || '').trim().toLocaleLowerCase(); const kind=filter?.value || ''; const pages=splitPages(fields); list.querySelectorAll('[data-field-index]').forEach(row=>{const field=fields[Number(row.dataset.fieldIndex)]; if(!field){row.hidden=true; return;} const page=pages.findIndex(item=>item.fields.some(value=>value.key===field.key)); row.hidden=field.kind==='page_break' || page!==activePageIndex || Boolean((query && !(field.label || '').toLocaleLowerCase().includes(query)) || (kind && field.kind!==kind));}); };
      const pageTabs = document.createElement('div');
      pageTabs.className = 'builder-page-tabs';
      toolbar?.before(pageTabs);
      const renderPageTabs = () => {
        const pages = splitPages(fields);
        if (activePageIndex >= pages.length) activePageIndex = Math.max(0, pages.length - 1);
        pageTabs.innerHTML = pages.map((page,index)=>`<button type="button" class="builder-page-tab ${index===activePageIndex?'is-active':''}" data-page-tab="${index}"><span>${e(page.title || `صفحه ${index+1}`)}</span><small>${fa(page.fields.length)} فیلد</small><i data-page-rename="${index}" title="تغییر نام صفحه" aria-label="تغییر نام صفحه">✎</i>${pages.length>1?`<b data-page-delete="${index}" aria-label="حذف صفحه">×</b>`:''}</button>`).join('') + '<button type="button" class="builder-page-add" data-page-add>+ صفحه</button>';
      };
      form.addEventListener('input',event=>{if(event.target.dataset.rule?.includes('date'))event.target.setCustomValidity('');});
      let previewCleanup;
      function newPage(label) { return {key:randomKey(),label,kind:"page_break",required:false,choices:[],help_text:"",content:"",rules_key:"",validation:{}}; }
      function ensureFirstPage() { if(fields[0]?.kind!=="page_break") fields.unshift(newPage("اطلاعات ثبت‌نام")); }
      function readFields() {
        for (const [index, field] of fields.entries()) {
          const row = list.querySelector(`[data-field-index="${index}"]`);
          if (!row) continue;
          field.label = row.querySelector("[data-property=label]").value;
          field.kind = row.querySelector("[data-property=kind]").value;
          field.required = row.querySelector(
            "[data-property=required]",
          ).checked;
          field.help_text = row.querySelector(
            "[data-property=help_text]",
          ).value;
          field.key = row.querySelector("[data-property=key]").value;
          field.content = row.querySelector("[data-property=content]")?.value || "";
          field.rules_key = field.kind==="acceptance" ? row.querySelector("[data-property=rules_key]")?.value || "" : "";
          field.profile_source = row.querySelector("[data-property=profile_source]")?.value || "";
          field.system_role = row.querySelector("[data-property=system_role]")?.value || "";
          field.validation = {};
          row.querySelectorAll("[data-rule]").forEach(input => { if(input.value!=="") field.validation[input.dataset.rule]=input.dataset.rule.includes("date") ? (fromPersianDate(input.value) || input.value) : ["min_length","max_length","min_choices","max_choices"].includes(input.dataset.rule) ? Number(input.value) : input.value; });
          if(DISPLAY_KINDS.has(field.kind)) field.required=false;
          field.choices = hasChoices(field.kind)
            ? row
                .querySelector("[data-property=choices]")
                .value.split("\n")
                .map((value) => value.trim())
                .filter(Boolean)
            : [];
        }
      }
      function paintPreview() {
        previewCleanup?.();
        const host=root.querySelector("#builder-preview-fields");
        const draft={...program,fields};
        host.innerHTML=formHTML(draft,{preview:true});
        previewCleanup=bindForm(host.querySelector("form"),draft,{preview:true});
        root.querySelector("#field-count").textContent =
          fa(fields.length) + " فیلد اختصاصی";
        applyFilter();
      }
      function paint() {
        renderPageTabs();
        list.innerHTML = fields.length
          ? fields
              .map(
                (field, index) =>
                  `<section class="builder-field ${field.kind==="page_break" ? "builder-page" : ""}" data-field-index="${index}"><div class="builder-field-head"><strong>${field.kind==="page_break" ? "صفحه" : DISPLAY_KINDS.has(field.kind) ? "بلوک" : "فیلد"} ${fa(index + 1)}</strong><div class="builder-order"><button type="button" data-move="up" data-index="${index}" aria-label="انتقال فیلد ${index + 1} به بالا" ${index === 0 ? "disabled" : ""}>↑</button><button type="button" data-move="down" data-index="${index}" aria-label="انتقال فیلد ${index + 1} به پایین" ${index === fields.length - 1 ? "disabled" : ""}>↓</button><button type="button" class="remove-field" data-remove="${index}" aria-label="حذف فیلد ${index + 1}">×</button></div></div><div class="form-grid"><div class="form-field"><label for="builder-label-${index}">عنوان فیلد <span class="required">*</span></label><input id="builder-label-${index}" data-property="label" required maxlength="200" value="${e(field.label)}" placeholder="مثلاً نام پدر"></div><div class="form-field"><label for="builder-kind-${index}">نوع فیلد</label><select id="builder-kind-${index}" data-property="kind">${kinds.map(([value, label]) => `<option value="${value}" ${field.kind === value ? "selected" : ""}>${label}</option>`).join("")}</select></div><div class="form-field full"><label for="builder-help-${index}">متن راهنما (اختیاری)</label><input id="builder-help-${index}" data-property="help_text" maxlength="500" value="${e(field.help_text || "")}" placeholder="توضیح کوتاه برای ثبت‌نام‌کننده"></div><div class="form-field full choices-field" ${hasChoices(field.kind) ? "" : "hidden"}><label for="builder-choices-${index}">گزینه‌ها؛ هر گزینه در یک خط</label><textarea id="builder-choices-${index}" data-property="choices" rows="3" ${hasChoices(field.kind) ? "required" : ""}>${e(field.choices.join("\n"))}</textarea></div></div>${["date","phone","text"].includes(field.kind) ? `<div class="form-field"><label for="system-role-${index}">کاربرد سیستمی</label><select id="system-role-${index}" data-property="system_role"><option value="">بدون کاربرد سیستمی</option>${field.kind==="text" ? `<option value="national_id" ${field.system_role==="national_id" ? "selected" : ""}>کد ملی شرکت‌کننده</option>` : field.kind==="date" ? `<option value="birth_date" ${field.system_role==="birth_date" ? "selected" : ""}>تاریخ تولد شرکت‌کننده</option>` : `<option value="registrant_mobile" ${field.system_role==="registrant_mobile" ? "selected" : ""}>شماره موبایل ثبت‌نام‌کننده</option>`}</select><span class="field-help">${field.kind==="text" ? "ده رقم با کنترل صحت کد ملی؛ بدون اتصال به پروفایل. برای کنترل تکرار، تنظیم برنامه را فعال کنید." : field.kind==="date" ? "برای کنترل سن دقیق در روز شروع برنامه." : "برای پیگیری با OTP؛ حداکثر یک فیلد فعال. شماره ایران الزامی است و پروفایل حساب را تغییر نمی‌دهد."}</span></div>` : ""}${["static_text","section_heading","rules"].includes(field.kind) ? `<div class="form-field builder-block-controls"><label for="builder-content-${index}">متن چندپاراگرافی</label><textarea id="builder-content-${index}" data-property="content" rows="5" maxlength="20000">${e(field.content || "")}</textarea><span class="field-help">متن ساده؛ برای پاراگراف جدید یک خط خالی بگذارید. HTML اجرا نمی‌شود.</span></div>` : ""}${field.kind==="acceptance" ? `<div class="form-field builder-block-controls"><label for="builder-rules-${index}">قوانین مرتبط</label><select id="builder-rules-${index}" data-property="rules_key" required><option value="">انتخاب قوانین…</option>${fields.filter(item => item.kind==="rules").map(item => `<option value="${e(item.key)}" ${item.key===field.rules_key ? "selected" : ""}>${e(item.label)}</option>`).join("")}</select></div>` : ""}${field.system_role!=="national_id" && ["text","phone","email"].includes(field.kind) ? `<div class="form-field builder-block-controls"><label>پیش‌پرکردن از پروفایل<select data-property="profile_source">${profileOptions.filter(([value]) => !value || (field.kind==="text" ? ["first_name","last_name","full_name"].includes(value) : field.kind==="phone" ? value==="phone_number" : value==="email")).map(([value,label]) => `<option value="${value}" ${value===(field.profile_source || "") ? "selected" : ""}>${label}</option>`).join("")}</select></label></div>` : ""}${ruleInputs(field.kind).length ? `<details class="builder-advanced"><summary>محدودیت‌های پاسخ (اختیاری)</summary><div class="form-grid">${ruleInputs(field.kind).map(([key,label]) => `<div class="form-field"><label>${label}<input ${key.includes("date") ? 'data-persian-picker="date" readonly' : ""} data-rule="${key}" type="${key.includes("date") ? "text" : "number"}" placeholder="${key.includes("date") ? "۱۴۰۵/۰۱/۱۵" : ""}" step="${field.kind==="decimal" ? "any" : "1"}" dir="ltr" value="${e(key.includes("date") ? (toPersianDate(field.validation?.[key]) || field.validation?.[key] || "") : (field.validation?.[key] ?? ""))}"></label></div>`).join("")}</div></details>` : ""}${field.kind!=="page_break" ? `<div class="form-field builder-block-controls"><label>انتقال به صفحه<select data-page-to="${index}">${splitPages(fields).map((page,pageIndex) => `<option value="${page.marker?.key || "__first"}" ${fields.slice(0,index+1).filter(item => item.kind==="page_break").at(-1)?.key===(page.marker?.key) ? "selected" : ""}>${e(page.title)}</option>`).join("")}</select></label></div>` : `<div class="builder-order"><button type="button" data-page-move="up" data-index="${index}">صفحه قبل ↑</button><button type="button" data-page-move="down" data-index="${index}">صفحه بعد ↓</button><span class="field-help">حذف مرز صفحه، سؤال‌ها را به صفحه قبل منتقل می‌کند.</span></div>`}<label class="builder-checkbox" ${DISPLAY_KINDS.has(field.kind) ? "hidden" : ""}><input type="checkbox" data-property="required" ${field.required ? "checked" : ""}> پاسخ به این فیلد اجباری باشد</label><details class="builder-advanced"><summary>شناسهٔ فیلد (تنظیمات پیشرفته)</summary><div class="form-field"><input data-property="key" dir="ltr" required maxlength="50" pattern="[a-z][a-z0-9_]*" value="${e(field.key)}" ${field.id ? "readonly" : ""} aria-label="شناسهٔ فیلد ${index + 1}"><span class="field-help">کلید فیلد پس از ذخیره ثابت است؛ برای سؤال جدید فیلد جدید بسازید.</span></div></details></section>`,
              )
              .join("")
          : `<div class="management-empty"><h3>هنوز فیلدی اضافه نشده است.</h3><p>نوع فیلد را انتخاب کنید و «افزودن فیلد» را بزنید. فرم بدون فیلد اختصاصی هم قابل استفاده است.</p></div>`;
        list.querySelectorAll('.builder-field').forEach((row) => {
          const index = Number(row.dataset.fieldIndex), field = fields[index];
          const head = row.querySelector('.builder-field-head');
          if (!head || !field) return;
          const meta = document.createElement('span');
          meta.className = 'builder-field-meta';
          meta.textContent = `${field.label || 'بدون عنوان'} · ${(kinds.find(item=>item[0]===field.kind)?.[1] || field.kind)} · ${field.required ? 'ضروری' : 'اختیاری'}`;
          head.querySelector('strong')?.append(' ', meta);
          const edit = document.createElement('button');
          edit.type = 'button'; edit.className = 'button button-outline button-small';
          edit.dataset.editField = String(index); edit.textContent = 'ویرایش';
          head.querySelector('.builder-order')?.prepend(edit);
          const copy = document.createElement('button');
          copy.type = 'button'; copy.className = 'button button-outline button-small';
          copy.dataset.copyField = String(index); copy.textContent = 'تکثیر';
          head.querySelector('.builder-order')?.prepend(copy);
          row.classList.toggle('is-open', field.key === openFieldKey);
          const currentPage = splitPages(fields).findIndex(page=>page.fields.some(item=>item.key===field.key));
          row.hidden = field.kind === 'page_break' || (currentPage !== activePageIndex);
          row.draggable = field.kind !== 'page_break';
          const handle = document.createElement('button');
          handle.type='button'; handle.className='builder-drag-handle'; handle.dataset.dragHandle=''; handle.textContent='⠿'; handle.title='برای جابه‌جایی بکشید'; handle.setAttribute('aria-label','دستگیره جابه‌جایی فیلد');
          head.prepend(handle);
          const order = head.querySelector('.builder-order');
          if(order){
            const menu=document.createElement('div'); menu.className='builder-field-actions';
            const toggle=document.createElement('button'); toggle.type='button'; toggle.className='builder-actions-toggle'; toggle.textContent='⋯'; toggle.title='عملیات فیلد'; toggle.setAttribute('aria-label','عملیات فیلد'); toggle.setAttribute('aria-expanded','false');
            const items=document.createElement('div'); items.className='builder-actions-menu';
            [...order.querySelectorAll('button')].forEach(button=>items.append(button));
            const transfer=document.createElement('button'); transfer.type='button'; transfer.dataset.focusTransfer=''; transfer.textContent='انتقال به صفحه دیگر'; items.append(transfer);
            menu.append(toggle,items); order.replaceWith(menu);
          }
        });
        applyFilter();
        paintPreview();
      }
      root.querySelector("#add-field").addEventListener("click", () => {
        readFields();
        let key;
        do {
          key = randomKey();
        } while (fields.some((field) => field.key === key));
        const selected = root.querySelector("#new-field-kind").value;
        const preset=presets[selected];
        const kind = preset?.kind || selected;
        if(kind==="page_break") ensureFirstPage();
        fields.push({
          key,
          label: preset?.label || "",
          profile_source: preset?.profile_source || "",
          kind,
          required: !DISPLAY_KINDS.has(kind),
          content: "", rules_key: "", validation: {},
          help_text: "",
          choices: [],
          position: fields.length,
        });
        openFieldKey = key;
        paint();
        list.lastElementChild.querySelector("[data-property=label]")?.focus();
      });
      root.querySelector("#add-page").addEventListener("click",() => { readFields(); ensureFirstPage(); fields.push(newPage("مرحله "+fa(splitPages(fields).length+1))); paint(); });
      list.addEventListener("input", () => {
        readFields();
        paintPreview();
      });
      list.addEventListener("change", (event) => {
        readFields();
        if(event.target.dataset.pageTo!==undefined) {
          const index=Number(event.target.dataset.pageTo), target=event.target.value;
          const [item]=fields.splice(index,1);
          const marker=target==="__first" ? -1 : fields.findIndex(field => field.key===target);
          let end=fields.findIndex((field,i) => i>marker && field.kind==="page_break");
          if(end<0) end=fields.length;
          fields.splice(end,0,item); paint(); return;
        }
        if(event.target.dataset.property==="system_role") {
          const index=Number(event.target.closest('[data-field-index]').dataset.fieldIndex);
          if(fields[index].system_role==='national_id') fields[index].profile_source='';
          paint(); return;
        }
        if (event.target.dataset.property === "kind") {
          const index=Number(event.target.closest("[data-field-index]").dataset.fieldIndex);
          fields[index].validation={}; fields[index].rules_key=""; fields[index].profile_source=""; fields[index].system_role="";
          if(DISPLAY_KINDS.has(fields[index].kind)) fields[index].required=false;
          paint(); return;
        }
        paintPreview();
      });
      search?.addEventListener('input', applyFilter);
      filter?.addEventListener('change', applyFilter);
      list.addEventListener("click", (event) => {
        const actionToggle=event.target.closest('.builder-actions-toggle');
        if(actionToggle){const menu=actionToggle.closest('.builder-field-actions'); const open=menu.classList.toggle('is-open'); actionToggle.setAttribute('aria-expanded',String(open)); list.querySelectorAll('.builder-field-actions.is-open').forEach(item=>{if(item!==menu)item.classList.remove('is-open');}); return;}
        const focusTransfer=event.target.closest('[data-focus-transfer]');
        if(focusTransfer){const row=focusTransfer.closest('[data-field-index]'); row?.classList.add('is-open'); row?.querySelector('[data-page-to]')?.focus(); return;}
        if(!event.target.closest('button, input, select, textarea, summary, a, label, .builder-field-actions')){const row=event.target.closest('[data-field-index]'); if(row){const index=Number(row.dataset.fieldIndex); openFieldKey=fields[index]?.key||null; paint(); return;}}
        const pageMove=event.target.closest("[data-page-move]");
        if(pageMove) {
          readFields(); const key=fields[Number(pageMove.dataset.index)].key; ensureFirstPage();
          const pages=splitPages(fields), index=pages.findIndex(page => page.marker?.key===key), target=index+(pageMove.dataset.pageMove==="up" ? -1 : 1);
          if(target>=0 && target<pages.length) { [pages[index],pages[target]]=[pages[target],pages[index]]; fields=pages.flatMap(page => [page.marker,...page.fields]); paint(); } return;
        }
        const remove = event.target.closest("[data-remove]"),
          move = event.target.closest("[data-move]"),
          edit = event.target.closest('[data-edit-field]'),
          copy = event.target.closest('[data-copy-field]');
        if (!remove && !move && !edit && !copy) return;
        readFields();
        if (edit) { openFieldKey = fields[Number(edit.dataset.editField)]?.key || null; paint(); return; }
        if (copy) {
          const source = fields[Number(copy.dataset.copyField)];
          if (!source) return;
          let key; do { key = randomKey(); } while (fields.some(field => field.key === key));
          const clone = {...source, key, label: `${source.label || 'فیلد'} (کپی)`, choices: [...(source.choices || [])], validation: {...(source.validation || {})}};
          delete clone.id;
          fields.splice(Number(copy.dataset.copyField) + 1, 0, clone);
          openFieldKey = key; paint(); return;
        }
        if (remove) {
          const [removed] = fields.splice(Number(remove.dataset.remove), 1);
          if (removed.id) deletedIds.add(removed.id);
        }
        else {
          const index = Number(move.dataset.index),
            target = index + (move.dataset.move === "up" ? -1 : 1);
          if (target >= 0 && target < fields.length)
            [fields[index], fields[target]] = [fields[target], fields[index]];
        }
        paint();
      });
      pageTabs.addEventListener('click', event => {
        const removePage=event.target.closest('[data-page-delete]');
        if(removePage){
          event.preventDefault(); readFields(); const pages=splitPages(fields), index=Number(removePage.dataset.pageDelete);
          if(pages.length<=1)return;
          const source=pages[index]; let destination=index>0?index-1:1;
          if(source.fields.length){const answer=window.prompt(`این صفحه ${source.fields.length} فیلد دارد. شماره صفحه مقصد را وارد کنید:`,String(destination+1)); if(answer===null)return; destination=Number(answer)-1; if(!Number.isInteger(destination)||destination<0||destination>=pages.length||destination===index){toast('صفحه مقصد معتبر نیست.');return;}}
          if(!window.confirm(`صفحه «${source.title}» حذف شود؟ فیلدها به صفحه مقصد منتقل می‌شوند.`))return;
          const [removed]=pages.splice(index,1); if(removed.marker?.id) deletedIds.add(removed.marker.id);
          if(destination>index)destination--;
          if(source.fields.length) pages[destination].fields.push(...source.fields);
          fields=pages.flatMap(page=>[page.marker,...page.fields]); activePageIndex=Math.min(destination,pages.length-1); openFieldKey=source.fields[0]?.key||null; paint(); return;
        }
        const renamePage=event.target.closest('[data-page-rename]');
        if(renamePage){event.preventDefault(); readFields(); if(Number(renamePage.dataset.pageRename)===0) ensureFirstPage(); const pages=splitPages(fields), index=Number(renamePage.dataset.pageRename), current=pages[index]?.title||`صفحه ${index+1}`, title=window.prompt('عنوان صفحه:',current); if(title===null)return; const value=title.trim(); if(!value||value.length>100){toast('عنوان صفحه باید بین ۱ تا ۱۰۰ نویسه باشد.');return;} pages[index].marker.label=value; fields=pages.flatMap(page=>[page.marker,...page.fields]); paint(); return;}
        const tab=event.target.closest('[data-page-tab]');
        if(tab){ readFields(); activePageIndex=Number(tab.dataset.pageTab); paint(); return; }
        if(event.target.closest('[data-page-add]')){ readFields(); ensureFirstPage(); fields.push(newPage(`صفحه ${splitPages(fields).length+1}`)); activePageIndex=splitPages(fields).length-1; openFieldKey=fields.at(-1).key; paint(); }
      });
      pageTabs.addEventListener('dblclick',event=>{const tab=event.target.closest('[data-page-tab]'); if(!tab||event.target.closest('[data-page-delete]'))return; readFields(); const index=Number(tab.dataset.pageTab), pages=splitPages(fields), title=window.prompt('عنوان صفحه:',pages[index].title); if(title?.trim()){pages[index].marker.label=title.trim(); fields=pages.flatMap(page=>[page.marker,...page.fields]); paint();}});
      let draggedKey=null;
      let pointerDrag=null;
      list.addEventListener('pointerdown',event=>{const handle=event.target.closest('[data-drag-handle]'); if(!handle)return; const row=handle.closest('[data-field-index]'); if(!row)return; event.preventDefault(); pointerDrag={key:fields[Number(row.dataset.fieldIndex)]?.key,row}; row.classList.add('is-dragging'); handle.setPointerCapture?.(event.pointerId);});
      list.addEventListener('pointermove',event=>{if(!pointerDrag)return; const target=document.elementFromPoint(event.clientX,event.clientY)?.closest('[data-field-index]'); list.querySelectorAll('.is-drop-target').forEach(item=>item.classList.remove('is-drop-target')); if(target&&target!==pointerDrag.row&&!target.hidden)target.classList.add('is-drop-target');});
      list.addEventListener('pointerup',event=>{if(!pointerDrag)return; const target=document.elementFromPoint(event.clientX,event.clientY)?.closest('[data-field-index]'); const from=fields.findIndex(item=>item.key===pointerDrag.key), to=target?Number(target.dataset.fieldIndex):-1; if(target&&!target.hidden&&from>=0&&to>=0&&from!==to){const [item]=fields.splice(from,1); fields.splice(to,0,item); openFieldKey=pointerDrag.key;} pointerDrag.row.classList.remove('is-dragging'); list.querySelectorAll('.is-drop-target').forEach(item=>item.classList.remove('is-drop-target')); pointerDrag=null; if(from>=0&&to>=0&&from!==to)paint();});
      list.addEventListener('dragstart',event=>{const row=event.target.closest('[data-field-index]'); if(!row || !event.target.closest('[data-drag-handle]')){event.preventDefault();return;} draggedKey=fields[Number(row.dataset.fieldIndex)]?.key; row.classList.add('is-dragging'); event.dataTransfer.effectAllowed='move';});
      list.addEventListener('dragover',event=>{const row=event.target.closest('[data-field-index]'); if(row && draggedKey){event.preventDefault(); row.classList.add('is-drop-target');}});
      list.addEventListener('dragleave',event=>event.target.closest('[data-field-index]')?.classList.remove('is-drop-target'));
      list.addEventListener('drop',event=>{const row=event.target.closest('[data-field-index]'); if(!row || !draggedKey)return; event.preventDefault(); const targetKey=fields[Number(row.dataset.fieldIndex)]?.key; const from=fields.findIndex(item=>item.key===draggedKey), to=fields.findIndex(item=>item.key===targetKey); if(from>=0&&to>=0&&from!==to){const [item]=fields.splice(from,1); fields.splice(to,0,item); openFieldKey=draggedKey; paint();} draggedKey=null;});
      list.addEventListener('dragend',()=>{draggedKey=null; list.querySelectorAll('.is-dragging,.is-drop-target').forEach(row=>row.classList.remove('is-dragging','is-drop-target'));});
      form.addEventListener("submit", async (event) => {
        event.preventDefault();
        for (const input of form.querySelectorAll('[data-rule="min_date"],[data-rule="max_date"]')) {
          input.setCustomValidity(input.value && !fromPersianDate(input.value) ? 'تاریخ شمسی معتبر وارد کنید.' : '');
          if (!input.reportValidity()) return;
        }
        readFields();
        busy(form, true);
        try {
          const keys = new Set();
          const payload = fields.map((field, index) => {
            if (keys.has(field.key))
              throw new Error("شناسهٔ فیلدها باید یکتا باشد.");
            keys.add(field.key);
            if (!field.label.trim())
              throw new Error(`عنوان فیلد ${index + 1} را وارد کنید.`);
            if (hasChoices(field.kind) && !field.choices.length)
              throw new Error(`گزینه‌های «${field.label}» را وارد کنید.`);
            return {
              ...(field.id ? { id: field.id } : {}),
              key: field.key,
              label: field.label.trim(),
              kind: field.kind,
              required: field.required,
              help_text: field.help_text,
              choices: hasChoices(field.kind) ? field.choices : [],
              position: index,
              content: field.content || "", rules_key: field.rules_key || "", validation: field.validation || {}, profile_source: field.profile_source || "", system_role: field.system_role || "",
            };
          });
          const result = await api(`programs/${id}/form-fields/`, {
            method: "PUT",
            data: { fields: payload, deleted_ids: [...deletedIds], convert_legacy: convertLegacy },
          });
          deletedIds.clear();
          convertLegacy=false;
          fields = result.map((field) => ({
            ...field,
            choices: [...field.choices],
          }));
          paint();
          toast("فرم اختصاصی ثبت‌نام ذخیره شد.");
        } catch (error) {
          showError(form, error);
        } finally {
          busy(form, false);
        }
      });
      root.querySelector("#convert-legacy-fields")?.addEventListener("click",() => {
        readFields();
        const identity=[["full_name","نام و نام خانوادگی","text",true],["phone_number","شماره تماس","phone",true],["email","ایمیل","email",false]].map(([source,label,kind,required]) => ({key:randomKey(),label,kind,required,profile_source:source,choices:[],help_text:"",content:"",rules_key:"",validation:{}}));
        fields.splice(fields[0]?.kind==="page_break" ? 1 : 0,0,...identity);
        program.legacy_identity_fields=false; convertLegacy=true;
        root.querySelector("#legacy-form-notice").hidden=true; paint();
      });
      paint();
      return () => previewCleanup?.();
    },
  };
}
