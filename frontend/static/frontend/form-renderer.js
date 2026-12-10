import { validNationalId } from './participant-identity.js';
import { fromPersianDate, toPersianDate } from './persian-date.js';
import { api } from './api.js';
import { ageText } from './program-presentation.js';
import { e, normalizeDigits } from './ui.js';
import { clearFieldErrors, clearFieldError, fieldError } from './form-feedback.js';
import { errorMessage } from './api.js';

export const DISPLAY_KINDS=new Set(['page_break','section_heading','static_text','rules','divider']);
export const isQuestion=field => !DISPLAY_KINDS.has(field.kind);
export function splitPages(fields) {
  const pages=[{title:'اطلاعات ثبت‌نام',fields:[],marker:null}];
  fields.forEach((field,index) => {
    if(field.kind==='page_break') {
      if(index===0) Object.assign(pages[0],{title:field.label,marker:field});
      else pages.push({title:field.label,fields:[],marker:field});
    } else pages.at(-1).fields.push(field);
  });
  return pages;
}
const paragraphs=text => String(text || '').split(/\n\s*\n/).filter(Boolean).map(part => `<p>${e(part)}</p>`).join('');
export function contentBlock(field,{acceptance=null,prefix=''}={}) {
  if(field.kind==='divider') return '<hr class="form-block-divider">';
  if(field.kind==='page_break') return `<h3 class="snapshot-page-title">${e(field.label)}</h3>`;
  if(field.kind==='section_heading') return `<section class="form-content-block"><h3>${e(field.label)}</h3>${paragraphs(field.content)}</section>`;
  const acceptanceControl=field.kind==='rules' && acceptance ? `<div class="rules-acceptance"><label class="acceptance-control" for="${e(prefix+'answer-'+acceptance.key)}"><input id="${e(prefix+'answer-'+acceptance.key)}" name="answer_${e(acceptance.key)}" type="checkbox" ${acceptance.required ? 'required' : ''}>${e(acceptance.label)} ${acceptance.required ? '<span class="required">*</span>' : '<span class="muted">(اختیاری)</span>'}</label></div>` : '';
  return `<section class="form-content-block ${field.kind==='rules' ? 'form-rules' : ''}"><h3>${e(field.label)}</h3>${paragraphs(field.content)}${acceptanceControl}</section>`;
}
const bases=[{key:'full_name',label:'نام و نام خانوادگی',kind:'text',required:true,validation:{max_length:200}},
  {key:'phone',label:'شماره تماس',kind:'phone',required:true,validation:{max_length:20}},
  {key:'email',label:'ایمیل',kind:'email',required:false,validation:{max_length:254}}];

function inputHTML(field,{prefix='',base=false,user={},rules={}}={}) {
  const id=prefix+(base ? ({full_name:'full-name',phone:'phone',email:'email'})[field.key] : 'answer-'+field.key);
  const name=base ? field.key : 'answer_'+field.key;
  const ageRequired=field.system_role==='registrant_mobile' || (field.system_role==='birth_date' && field.age_required);
  const attrs=`id="${e(id)}" name="${e(name)}" ${field.system_role==='national_id' ? 'dir="ltr" inputmode="numeric" maxlength="10" autocomplete="off"' : ''} ${field.required || ageRequired ? 'required' : ''} ${field.help_text ? `aria-describedby="${e(id)}-help"` : ''}`;
  const label=`${e(field.label)} ${field.required || ageRequired ? '<span class="required">*</span>' : '<span class="muted">(اختیاری)</span>'}`;
  let input;
  if(field.kind==='textarea') input=`<textarea ${attrs} rows="4"></textarea>`;
  else if(field.kind==='multiselect') input=`<div class="checkboxes">${field.choices.map((choice,i) => `<label><input type="checkbox" name="${e(name)}" id="${e(id)}-${i}" value="${e(choice)}">${e(choice)}</label>`).join('')}</div>`;
  else if(['select','boolean'].includes(field.kind)) input=`<select ${attrs}><option value="">انتخاب کنید…</option>${(field.kind==='boolean' ? [['true','بله'],['false','خیر']] : field.choices.map(value => [value,value])).map(([value,title]) => `<option value="${e(value)}">${e(title)}</option>`).join('')}</select>`;
  else if(field.kind==='acceptance') input=`<label class="acceptance-control" for="${e(id)}"><input ${attrs} type="checkbox">${label}</label><details class="acceptance-rules"><summary>مطالعه قوانین مرتبط</summary>${paragraphs(rules[field.rules_key]?.content || '')}</details>`;
  else if(field.kind==='file') input=`<input ${attrs} type="file" accept=".jpg,.jpeg,.png,.webp,.pdf"><span class="field-help">تصویر یا PDF؛ حداکثر ۵ مگابایت</span>`;
  else {
    const type=({email:'email',phone:'tel'})[field.kind] || 'text';
    let value='';
    if(base) value=field.key==='full_name' ? [user.first_name,user.last_name].filter(Boolean).join(' ') : field.key==='phone' ? user.phone_number || '' : user.email || '';
    else if(field.system_role==='registrant_mobile') value=user.phone_number || '';
    else if(field.profile_source) value=field.profile_source==='full_name' ? [user.first_name,user.last_name].filter(Boolean).join(' ') : user[field.profile_source] || '';
    input=`<input ${attrs} ${field.kind==='date' ? 'data-persian-picker="date" readonly' : ''} type="${type}" value="${e(value)}" ${['phone','email','integer','decimal','date'].includes(field.kind) ? 'dir="ltr"' : ''} ${['integer','decimal','phone','date'].includes(field.kind) ? `inputmode="${field.kind==='decimal' ? 'decimal' : 'numeric'}"` : ''} ${field.kind==='date' ? 'placeholder="۱۴۰۵/۰۱/۱۵"' : ''} ${base ? `autocomplete="${({full_name:'name',phone:'tel',email:'email'})[field.key]}"` : ''}>${field.kind==='date' ? '<span class="field-help">تاریخ را از تقویم شمسی انتخاب کنید.</span>' : ''}`;
  }
  const help=field.help_text ? `<span class="field-help" id="${e(id)}-help">${e(field.help_text)}</span>` : '';
  if(field.kind==='multiselect') return `<fieldset class="form-field full"><legend class="field-label">${label}</legend>${input}${help}</fieldset>`;
  return `<div class="form-field ${['textarea','file','acceptance'].includes(field.kind) || (base && field.key==='email') ? 'full' : ''}">${field.kind==='acceptance' ? '' : `<label for="${e(id)}">${label}</label>`}${input}${help}</div>`;
}

function groupField(program) {
  if(program.capacity_mode!=='segmented' || program.registration_enabled===false) return null;
  const allowed=Object.entries(program.group_capacities || {}).filter(([,group]) => group.enabled);
  return {key:'registration_group',label:'گروه ثبت‌نام',kind:'select',required:true,choices:allowed.filter(([,group]) => group.remaining>0).map(([key])=>key),
    groups:allowed, validation:{}};
}
function groupHTML(program,prefix) {
  const field=groupField(program); if(!field) return '';
  const id=prefix+'registration-group';
  return `<div class="form-field full"><label for="${id}">گروه ثبت‌نام <span class="required">*</span></label><select id="${id}" name="registration_group" required>${field.groups.length!==1 ? '<option value="">گروه خود را انتخاب کنید</option>' : ''}${field.groups.map(([key,group])=>`<option value="${key}" ${group.remaining<=0 ? 'disabled' : ''}>${e(group.label)} — ${group.remaining} نفر باقی‌مانده${group.remaining<=0 ? ' (تکمیل)' : ''}</option>`).join('')}</select><span class="field-help">این انتخاب سیستمی، مبنای کنترل ظرفیت است.</span></div>`;
}
function ageRequiredForProgram(program,selectedGroup='') {
  const groupMode=(program.policy_capacity_mode || program.capacity_mode)==='segmented';
  const groups=selectedGroup ? [selectedGroup] : ['women','men'].filter(key=>program[key+'_enabled']);
  return (groupMode ? groups.flatMap(key=>[key+'_min_age',key+'_max_age']) : ['min_age','max_age']).some(key=>program[key]!=null);
}
export function formHTML(program,{preview=false,user=null}={}) {
  const pages=splitPages(program.fields), multi=pages.length>1, prefix=preview ? 'preview-' : '';
  const rules=Object.fromEntries(program.fields.filter(field => field.kind==='rules').map(field => [field.key,field]));
  const total=pages.length+(multi ? 1 : 0);
  const acceptanceByRules=Object.fromEntries(program.fields.filter(field=>field.kind==='acceptance'&&field.rules_key).map(field=>[field.rules_key,field]));
  const renderPage=(page,index)=>page.fields.filter(field=>!(field.kind==='acceptance'&&acceptanceByRules[field.rules_key])).map(field=>isQuestion(field) ? inputHTML({...field,age_required:ageRequiredForProgram(program)},{prefix,rules,user:user || {}}) : `<div class="full">${contentBlock(field,{acceptance:acceptanceByRules[field.key],prefix})}</div>`).join('');
  return `<form id="${preview ? 'preview-form' : 'registration-form'}" class="dynamic-form spaced" autocomplete="off" novalidate><div class="wizard-progress" ${multi ? '' : 'hidden'}><p data-step-status>مرحله ۱ از ${total}</p><div role="progressbar" aria-label="پیشرفت فرم" aria-valuemin="1" aria-valuemax="${total}" aria-valuenow="1"><span data-step-bar></span></div></div>${pages.map((page,index) => `<section class="wizard-page" data-step="${index}" ${index ? 'hidden' : ''}><h3 class="wizard-title" tabindex="-1">${e(page.title)}</h3><div class="form-grid">${index===0 ? groupHTML(program,prefix) : ''}${index===0 && program.legacy_identity_fields ? bases.map(field => inputHTML(field,{prefix,base:true,user:user || {},rules})).join('') : ''}${renderPage(page,index)}</div></section>`).join('')}${multi ? '<section class="wizard-page wizard-review" data-review hidden><h3 class="wizard-title" tabindex="-1">بررسی و تأیید اطلاعات</h3><p class="hint">پاسخ‌ها را بررسی کنید؛ در صورت نیاز به هر مرحله برگردید.</p><div data-review-content></div></section>' : ''}<div class="form-error" data-error role="alert" hidden></div><div class="wizard-actions"><button type="button" class="button button-outline" data-step-prev hidden>مرحله قبل</button><button type="button" class="button" data-step-next ${multi ? '' : 'hidden'}>مرحله بعد</button><button type="submit" class="button" ${multi ? 'hidden' : ''}>${multi ? 'ثبت‌نام نهایی' : Number(program.price)>0 ? 'ثبت اطلاعات و ادامه' : 'تکمیل ثبت‌نام'} ←</button></div><p class="hint">${preview ? 'پیش‌نمایش آزمایشی است و ثبت‌نام واقعی ایجاد نمی‌کند.' : Number(program.price)>0 ? 'پس از ثبت نهایی، مراحل پرداخت فعلی نمایش داده می‌شود.' : 'این برنامه رایگان است.'}</p><p data-preview-result role="status" hidden></p></form>`;
}

export function bindForm(form,program,{preview=false,onSubmit}={}) {
  const pages=splitPages(program.fields), multi=pages.length>1, prefix=preview ? 'preview-' : '';
  const limits=program.form_constraints || {text_length:500,textarea_length:10000,number_abs:10**15,decimal_places:6,file_bytes:5*1024*1024,file_extensions:['jpg','jpeg','png','webp','pdf']};
  const descriptors=pages.flatMap((page,index) => [...(index===0 && program.legacy_identity_fields ? bases.map(field => ({field,index,base:true})) : []),...page.fields.filter(isQuestion).map(field => ({field,index,base:false}))]);
  const systemGroup=groupField(program);
  if(systemGroup) descriptors.unshift({field:systemGroup,index:0,system:true});
  const nameOf=descriptor => descriptor.system ? 'registration_group' : descriptor.base ? descriptor.field.key : 'answer_'+descriptor.field.key;
  const controls=descriptor => [...form.querySelectorAll(`[name="${CSS.escape(nameOf(descriptor))}"]`)];
  let step=0, working=false, disposed=false;
  function valueOf(descriptor) {
    const {field}=descriptor, nodes=controls(descriptor), node=nodes[0];
    if(field.kind==='multiselect') return nodes.filter(item => item.checked).map(item => item.value);
    if(field.kind==='file') return node?.files[0] || null;
    if(field.kind==='acceptance') return !!node?.checked;
    const value=node?.value.trim() || '';
    if(field.kind==='date' && value) return fromPersianDate(value) || value;
    if(field.kind==='boolean') return value==='' ? null : value==='true';
    if(field.kind==='phone') {
      let phone=normalizeDigits(value).replace(/[\s-]/g,'');
      if(field.system_role==='registrant_mobile') { if(phone.startsWith('+98')) phone='0'+phone.slice(3); else if(phone.startsWith('0098')) phone='0'+phone.slice(4); }
      return phone;
    }
    if(field.system_role==='national_id') return normalizeDigits(value);
    if(field.kind==='decimal') return normalizeDigits(value).replace(/٫/g,'.');
    if(field.kind==='integer') return normalizeDigits(value);
    return value;
  }
  async function issue(descriptor) {
    const {field,base}=descriptor, value=valueOf(descriptor), rules=field.validation || {}, node=controls(descriptor)[0];
    if(field.kind==='acceptance') return field.required && value!==true ? 'برای ادامه ثبت‌نام، ابتدا باید قوانین و مقررات را بپذیرید.' : '';
    const empty=value===null || value==='' || (Array.isArray(value) && !value.length);
    if(empty && field.kind==='file' && program.retained_files?.[field.key]) return '';
    if(empty) return field.required || field.system_role==='registrant_mobile' || (field.system_role==='birth_date' && ageRequiredForProgram(program,form.elements.registration_group?.value || program.selected_group || '')) ? 'تکمیل این فیلد الزامی است.' : '';
    if(field.system_role==='national_id' && !validNationalId(value)) return 'کد ملی ده‌رقمی معتبر وارد کنید؛ رقم کنترل را بررسی کنید.';
    if(['text','textarea','email','phone'].includes(field.kind)) {
      const defaultLimit=field.kind==='textarea' ? limits.textarea_length : limits.text_length;
      const maximum=Math.min(rules.max_length ?? defaultLimit,limits.profile_lengths?.[field.profile_source] ?? defaultLimit);
      if([...value].length>maximum) return `حداکثر ${maximum} نویسه مجاز است.`;
      if([...value].length<(rules.min_length || 0)) return `حداقل ${rules.min_length} نویسه وارد کنید.`;
      if(field.system_role==='registrant_mobile' && !/^09[0-9]{9}$/.test(value)) return 'شماره موبایل ایران مانند 09123456789 وارد کنید.';
      if(field.kind==='phone' && !/^\+?[0-9]{10,15}$/.test(value)) return 'شماره تماس معتبر با ۱۰ تا ۱۵ رقم وارد کنید.';
      if(field.kind==='email' && node.validity.typeMismatch) return 'نشانی ایمیل معتبر وارد کنید.';
    }
    if(['integer','decimal'].includes(field.kind)) {
      if(!(field.kind==='integer' ? /^-?\d+$/ : /^[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?$/).test(value) || !Number.isFinite(Number(value)) || Math.abs(Number(value))>limits.number_abs) return 'عدد معتبر در محدوده مجاز وارد کنید.';
      if(field.kind==='decimal') { const [coefficient,exponent='0']=value.toLowerCase().split('e'); if((coefficient.split('.')[1]?.length || 0)-Number(exponent)>limits.decimal_places) return 'حداکثر ۶ رقم اعشار مجاز است.'; }
      if((rules.min!==undefined && Number(value)<Number(rules.min)) || (rules.max!==undefined && Number(value)>Number(rules.max))) return 'عدد خارج از محدوده مجاز است.';
    }
    if(field.kind==='date' && value && !fromPersianDate(node.value)) return 'تاریخ شمسی معتبر مانند ۱۴۰۵/۰۱/۱۵ وارد کنید.';
    if(field.kind==='date' && field.system_role==='birth_date') {
      try {
        const data=await api(program.age_validation_url || `programs/${program.id}/validate-age/`,{method:'POST',data:{birth_date:value,registration_group:form.elements.registration_group?.value || program.selected_group || ''}});
        if((rules.min_date && data.date<rules.min_date) || (rules.max_date && data.date>rules.max_date)) return 'تاریخ خارج از محدوده مجاز است.';
      } catch(error) { return errorMessage(error.data?.birth_date || error.message); }
    } else if(field.kind==='date') {
      const parsed=new Date(value+'T00:00:00Z');
      if(!/^\d{4}-\d{2}-\d{2}$/.test(value) || !Number.isFinite(parsed.getTime()) || parsed.toISOString().slice(0,10)!==value) return 'تاریخ معتبر وارد کنید.';
      if((rules.min_date && value<rules.min_date) || (rules.max_date && value>rules.max_date)) return 'تاریخ خارج از محدوده مجاز است.';
    }
    if(field.kind==='select' && !field.choices.includes(value)) return 'یکی از گزینه‌های مجاز را انتخاب کنید.';
    if(field.kind==='multiselect' && (value.some(item => !field.choices.includes(item)) || new Set(value).size!==value.length || value.length<(rules.min_choices || 0) || value.length>(rules.max_choices ?? field.choices.length))) return 'تعداد یا مقدار گزینه‌های انتخاب‌شده معتبر نیست.';
    if(field.kind==='file') {
      const ext=value.name.split('.').at(-1).toLowerCase();
      if(value.size>limits.file_bytes) return 'حجم فایل باید حداکثر ۵ مگابایت باشد.';
      if(!limits.file_extensions.includes(ext)) return 'فقط تصویر JPG، PNG، WEBP یا PDF مجاز است.';
      const bytes=new Uint8Array(await value.slice(0,12).arrayBuffer()), text=new TextDecoder().decode(bytes);
      const signature=ext==='pdf' ? text.startsWith('%PDF-') : ext==='png' ? [137,80,78,71,13,10,26,10].every((b,i) => bytes[i]===b) : ext==='webp' ? text.startsWith('RIFF') && text.slice(8)==='WEBP' : bytes[0]===255 && bytes[1]===216 && bytes[2]===255;
      if(!signature) return 'محتوای فایل با نوع انتخاب‌شده سازگار نیست.';
    }
    return '';
  }
  function show(index,focus=true) {
    step=index;
    form.querySelectorAll('[data-step]').forEach(node => { node.hidden=Number(node.dataset.step)!==step; });
    const review=form.querySelector('[data-review]'); if(review) review.hidden=step!==pages.length;
    form.querySelector('[data-step-prev]').hidden=!multi || step===0;
    form.querySelector('[data-step-next]').hidden=!multi || step===pages.length;
    form.querySelector('[type=submit]').hidden=multi && step!==pages.length;
    const total=pages.length+(multi ? 1 : 0);
    form.querySelector('[data-step-status]').textContent=`مرحله ${new Intl.NumberFormat('fa-IR').format(step+1)} از ${new Intl.NumberFormat('fa-IR').format(total)}`;
    form.querySelector('[role=progressbar]').setAttribute('aria-valuenow',String(step+1));
    form.querySelector('[data-step-bar]').style.width=`${(step+1)/total*100}%`;
    if(focus) { const title=form.querySelector('.wizard-page:not([hidden]) .wizard-title'); title?.focus({preventScroll:true}); title?.scrollIntoView({block:'start',behavior:'smooth'}); }
  }
  function review() {
    form.querySelector('[data-review-content]').innerHTML=pages.map((page,index) => `<section class="review-section"><div><h4>${e(page.title)}</h4><button type="button" class="text-link" data-review-edit="${index}">اصلاح این مرحله</button></div><dl>${descriptors.filter(item => item.index===index).map(item => { let value=valueOf(item); if(item.field.kind==='date') value=toPersianDate(value); else if(item.field.kind==='file') value=value?.name || program.retained_files?.[item.field.key]; else if(item.field.kind==='acceptance') value=value ? 'قوانین پذیرفته شد' : 'پذیرفته نشده'; else if(typeof value==='boolean') value=value ? 'بله' : 'خیر'; else if(Array.isArray(value)) value=value.join('، '); if(item.system) value=({women:'خانم‌ها',men:'آقایان'})[value] || value; return `<div><dt>${e(item.field.label)}</dt><dd>${e(value || 'وارد نشده')}</dd></div>`; }).join('')}</dl></section>`).join('');
  }
  async function validate(all=false) {
    clearFieldErrors(form);
    const errors=[];
    for(const item of descriptors.filter(item => all || item.index===step || (item.field.system_role==="birth_date" && valueOf(item)))) { const message=await issue(item); if(message) errors.push({item,message}); }
    if(disposed) return false;
    if(errors.length) {
      show(errors[0].item.index);
      errors.forEach(({item,message}) => fieldError(form,nameOf(item),message));
      controls(errors[0].item)[0]?.focus(); return false;
    }
    return true;
  }
  function payload() {
    const data=new FormData(), answers={}; data.set('program',program.id);
    if(program.form_revision) data.set('form_revision',program.form_revision);
    descriptors.forEach(item => {
      let value=valueOf(item), {field}=item;
      if(item.system) { data.set('registration_group',value); return; }
      if(item.base) { data.set(field.key,value); return; }
      if(field.kind==='file') { if(value) data.set('file_'+field.key,value); return; }
      if(value===null || value==='' || (Array.isArray(value) && !value.length)) return;
      if(field.kind==='integer') value=Number(value);
      answers[field.key]=value;
    });
    data.set('answers',JSON.stringify(answers)); return data;
  }
  function serverError(error) {
    clearFieldErrors(form);
    const entries=[];
    for(const [name,messages] of Object.entries(error.data || {})) {
      if(name==='answers' && messages && typeof messages==='object' && !Array.isArray(messages)) {
        for(const [key,value] of Object.entries(messages)) { const item=descriptors.find(item => !item.base && item.field.key===key); if(item) entries.push({item,message:errorMessage(value)}); }
      } else { const item=descriptors.find(item => (item.base || item.system) && item.field.key===name); if(item) entries.push({item,message:errorMessage(messages)}); else if(form.elements.namedItem(name)) fieldError(form,name,errorMessage(messages)); }
    }
    entries.sort((a,b) => a.item.index-b.item.index);
    if(entries.length) show(entries[0].item.index);
    entries.forEach(({item,message}) => fieldError(form,nameOf(item),message));
    const summary=form.querySelector('[data-error]'); summary.hidden=false; summary.textContent=entries.length ? 'لطفاً خطاهای مشخص‌شده در فرم را اصلاح کنید.' : error.message || 'ثبت اطلاعات انجام نشد؛ دوباره بررسی کنید.';
    if(entries.length) controls(entries[0].item)[0]?.focus(); else { summary.tabIndex=-1; summary.focus(); }
  }
  function setWorking(value) { working=value; form.querySelectorAll('.wizard-actions button').forEach(button => button.disabled=value); form.setAttribute('aria-busy',String(value)); }
  if(preview && multi) {
    const progress=form.querySelector('.wizard-progress');
    const navigation=document.createElement('nav');
    navigation.className='preview-step-navigation'; navigation.setAttribute('aria-label','مراحل پیش‌نمایش');
    navigation.innerHTML=pages.map((page,index)=>`<button type="button" class="text-link" data-preview-step="${index}">${e(page.title)}</button>`).join('') + '<button type="button" class="text-link" data-preview-step="'+pages.length+'">بررسی</button>';
    progress?.append(navigation);
    navigation.addEventListener('click',event=>{const button=event.target.closest('[data-preview-step]'); if(button&&!working){clearFieldErrors(form); if(Number(button.dataset.previewStep)===pages.length) review(); show(Number(button.dataset.previewStep));}});
  }
  const advance=async () => { if(working) return; setWorking(true); try { if(preview || await validate()) { if(step+1===pages.length) review(); show(step+1); } } finally { setWorking(false); } };
  form.querySelector('[data-step-next]').onclick=advance;
  form.querySelector('[data-step-prev]').onclick=() => { if(!working) { clearFieldErrors(form); show(step-1); } };
  const click=event => { const button=event.target.closest('[data-review-edit]'); if(button && !working) { clearFieldErrors(form); show(Number(button.dataset.reviewEdit)); } };
  form.addEventListener('click',click);
  const submit=async event => {
    event.preventDefault(); if(working) return;
    if(multi && step<pages.length) { await advance(); return; }
    setWorking(true);
    try {
      if(!preview && !await validate(true)) return;
      if(preview) { const result=form.querySelector('[data-preview-result]'); result.hidden=false; result.textContent='پیش‌نمایش با موفقیت بررسی شد؛ هیچ ثبت‌نامی ایجاد نشد.'; }
      else await onSubmit(payload());
    } catch(error) { if(!disposed) serverError(error); }
    finally { setWorking(false); }
  };
  form.addEventListener('submit',submit); show(0,false);
  const groupChange=async event => {
    if(event.target.name==='registration_group') updateAgeHint();
    if(event.target.name!=='registration_group' || working || !descriptors.some(item=>item.field.system_role==='birth_date' && valueOf(item))) return;
    setWorking(true); try { await validate(); } finally { setWorking(false); }
  };
  const updateAgeHint=() => {
    let hint=form.querySelector('[data-selected-age]');
    if(!hint) { hint=document.createElement('p'); hint.dataset.selectedAge=''; hint.className='hint'; form.querySelector('.wizard-progress').after(hint); }
    hint.textContent=ageText(program,form.elements.registration_group?.value || program.selected_group || '');
    hint.hidden=!hint.textContent;
    descriptors.filter(item=>item.field.system_role==='birth_date').forEach(item=>{
      const node=controls(item)[0], required=item.field.required || ageRequiredForProgram(program,form.elements.registration_group?.value || program.selected_group || '');
      node.required=required;
      const label=form.querySelector(`label[for="${CSS.escape(node.id)}"]`);
      if(label) label.innerHTML=`${e(item.field.label)} ${required ? '<span class="required">*</span>' : '<span class="muted">(اختیاری)</span>'}`;
    });
  };
  updateAgeHint();
  form.addEventListener('change',groupChange);
  form.addEventListener('change',event=>{const control=event.target.closest('[name]'); if(control && control.checked && control.name.startsWith('answer_')) clearFieldError(form,control.name);});
  return () => { disposed=true; form.removeEventListener('submit',submit); form.removeEventListener('click',click); form.removeEventListener('change',groupChange); };
}
