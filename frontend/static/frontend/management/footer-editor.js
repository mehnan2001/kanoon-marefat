import { api } from '../api.js';
import { e, showError, toast } from '../ui.js';

export async function footerEditor(user) {
  if (!user.can_manage_appearance) return {title:'مدیریت فوتر',html:'<section class="management-card"><h1>مدیریت فوتر</h1><p>شما مجوز مدیریت ظاهر سایت را ندارید.</p></section>'};
  const settings = await api('appearance/');
  const footer = structuredClone(settings.footer);
  let logoURL = settings.footer_logo;
  return {
    title:'مدیریت فوتر',
    html:`<div class="management-page-heading"><div><span class="small-label">مدیریت ظاهر سایت</span><h1>مدیریت فوتر</h1><p>ستون‌ها، پیوندها و اطلاعات تماس پایین سایت را تنظیم کنید.</p></div><a class="button button-outline" href="/" target="_blank" rel="noopener">مشاهده سایت ↗</a></div>
      <form id="footer-editor"><div class="management-editor-grid"><div>
      <section class="management-card"><h2>معرفی و اطلاعات تماس</h2><div class="form-grid">
        <div class="form-field full"><label for="footer-description">متن معرفی</label><textarea id="footer-description" rows="3" maxlength="800">${e(footer.description)}</textarea></div>
        <div class="form-field"><label for="footer-contact-title">عنوان تماس</label><input id="footer-contact-title" required maxlength="80" value="${e(footer.contact_title)}"></div>
        <div class="form-field"><label for="footer-email">ایمیل</label><input id="footer-email" type="email" dir="ltr" maxlength="254" value="${e(footer.email)}"></div>
        <div class="form-field full"><label for="footer-address">نشانی</label><textarea id="footer-address" rows="2" maxlength="400">${e(footer.address)}</textarea></div>
        <div class="form-field"><label for="footer-phone">شماره تماس نمایشی</label><input id="footer-phone" maxlength="40" value="${e(footer.phone)}"></div>
        <div class="form-field"><label for="footer-phone-url">لینک تماس</label><input id="footer-phone-url" dir="ltr" maxlength="30" value="${e(footer.phone_url)}" placeholder="tel:+989123456789"><small class="field-help">برای قابلیت تماس، با tel: و ارقام انگلیسی وارد کنید.</small></div>
        <div class="form-field full"><label for="footer-copyright">متن حقوقی</label><input id="footer-copyright" maxlength="200" value="${e(footer.copyright)}"></div>
      </div></section>
      <section class="management-card spaced"><h2>ستون‌ها و پیوندها</h2><p class="field-help">حداکثر ۴ ستون و ۸ پیوند در هر ستون مجاز است.</p><div id="footer-columns"></div><button type="button" id="footer-add-column" class="button button-outline spaced">افزودن ستون</button></section>
      <section class="management-card spaced"><h2>شبکه‌های اجتماعی</h2><div id="footer-socials"></div><button type="button" id="footer-add-social" class="button button-outline spaced">افزودن پیوند شبکه اجتماعی</button></section>
      </div><aside class="editor-sidebar"><section class="management-card"><h2>ذخیره فوتر</h2><p class="editor-note">تغییرات پس از ذخیره در سایت نمایش داده می‌شوند.</p><div class="form-error" data-error role="alert" hidden></div><button type="submit" class="button button-wide">ذخیره تغییرات</button></section>
      <section class="management-card spaced"><h2>لوگوی فوتر</h2><div class="upload-preview"><img id="footer-logo-preview" src="${e(logoURL)}" alt="لوگوی فوتر"></div><div class="form-field"><label for="footer-logo">انتخاب لوگو</label><input id="footer-logo" type="file" accept=".jpg,.jpeg,.png,.webp"><span class="field-help">تصویر JPG، PNG یا WEBP تا ۵ مگابایت</span></div><label class="builder-checkbox"><input id="footer-logo-default" type="checkbox"> استفاده از لوگوی پیش‌فرض</label></section></aside></div></form>`,
    bind(root) {
      const form=root.querySelector('#footer-editor'), columns=form.querySelector('#footer-columns'), socials=form.querySelector('#footer-socials');
      const logo=form.querySelector('#footer-logo'), reset=form.querySelector('#footer-logo-default'), preview=form.querySelector('#footer-logo-preview');
      let dirty=false, saving=false, objectURL=null;
      const mark=()=>{dirty=true;};
      const newId=()=>`custom-${crypto.randomUUID()}`;
      const itemHTML=(item,group,ci,li,total)=>`<div class="header-menu-item"><div class="header-menu-item-top"><strong>${e(item.title || 'پیوند جدید')}</strong><div class="header-menu-actions"><button type="button" data-action="link-up" data-group="${group}" data-column="${ci}" data-link="${li}" aria-label="انتقال پیوند به بالا" ${li===0?'disabled':''}>↑</button><button type="button" data-action="link-down" data-group="${group}" data-column="${ci}" data-link="${li}" aria-label="انتقال پیوند به پایین" ${li===total-1?'disabled':''}>↓</button><button type="button" class="link-danger" data-action="link-remove" data-group="${group}" data-column="${ci}" data-link="${li}">حذف</button></div></div><div class="form-grid"><div class="form-field"><label for="${group}-${ci}-${li}-title">عنوان پیوند</label><input id="${group}-${ci}-${li}-title" data-group="${group}" data-column="${ci}" data-link="${li}" data-field="title" required maxlength="80" value="${e(item.title)}"></div><div class="form-field"><label for="${group}-${ci}-${li}-url">نشانی پیوند</label><input id="${group}-${ci}-${li}-url" data-group="${group}" data-column="${ci}" data-link="${li}" data-field="url" required maxlength="500" dir="ltr" value="${e(item.url)}" placeholder="/news/ یا https://example.com"></div></div><label class="builder-checkbox"><input type="checkbox" data-group="${group}" data-column="${ci}" data-link="${li}" data-field="enabled" ${item.enabled?'checked':''}> نمایش پیوند</label></div>`;
      function renderColumns(){
        columns.innerHTML=footer.columns.map((column,i)=>`<div class="footer-column-editor"><div class="header-menu-item-top"><strong>${e(column.title || 'ستون جدید')}</strong><div class="header-menu-actions"><button type="button" data-action="column-up" data-column="${i}" aria-label="انتقال ستون به بالا" ${i===0?'disabled':''}>↑</button><button type="button" data-action="column-down" data-column="${i}" aria-label="انتقال ستون به پایین" ${i===footer.columns.length-1?'disabled':''}>↓</button><button type="button" class="link-danger" data-action="column-remove" data-column="${i}">حذف ستون</button></div></div><div class="form-field"><label for="column-title-${i}">عنوان ستون</label><input id="column-title-${i}" data-group="column" data-column="${i}" data-field="title" required maxlength="80" value="${e(column.title)}"></div><label class="builder-checkbox"><input type="checkbox" data-group="column" data-column="${i}" data-field="enabled" ${column.enabled?'checked':''}> نمایش ستون</label><div>${column.links.map((link,j)=>itemHTML(link,'link',i,j,column.links.length)).join('')}</div><button type="button" class="button button-outline spaced" data-action="link-add" data-column="${i}">افزودن پیوند به ستون</button></div>`).join('');
      }
      function renderSocials(){socials.innerHTML=footer.socials.map((item,i)=>itemHTML(item,'social',0,i,footer.socials.length)).join('');}
      renderColumns();renderSocials();
      form.addEventListener('input',event=>{
        const target=event.target, {group,column,link,field}=target.dataset;
        if(group && field){const object=group==='column'?footer.columns[+column]:group==='social'?footer.socials[+link]:footer.columns[+column].links[+link];object[field]=field==='enabled'?target.checked:target.value;}
        mark();
      });
      form.addEventListener('click',event=>{
        const button=event.target.closest('[data-action]');if(!button)return;
        const {action,group,column,link}=button.dataset, ci=+column, li=+link;
        if(action.startsWith('column-')){
          if(action==='column-remove'){if(!window.confirm('این ستون و پیوندهای آن از فوتر حذف شوند؟'))return;footer.columns.splice(ci,1);}
          else {const other=ci+(action==='column-up'?-1:1);[footer.columns[ci],footer.columns[other]]=[footer.columns[other],footer.columns[ci]];}
          mark();renderColumns();return;
        }
        if(action==='link-add'){
          if(footer.columns[ci].links.length>=8){toast('حداکثر ۸ پیوند برای هر ستون مجاز است.');return;}
          footer.columns[ci].links.push({id:newId(),title:'',url:'',enabled:true});mark();renderColumns();columns.querySelector(`#link-${ci}-${footer.columns[ci].links.length-1}-title`)?.focus();return;
        }
        const list=group==='social'?footer.socials:footer.columns[ci].links;
        if(action==='link-remove') list.splice(li,1);
        else {const other=li+(action==='link-up'?-1:1);[list[li],list[other]]=[list[other],list[li]];}
        mark();group==='social'?renderSocials():renderColumns();
      });
      form.querySelector('#footer-add-column').addEventListener('click',()=>{
        if(footer.columns.length>=4){toast('حداکثر ۴ ستون مجاز است.');return;}
        footer.columns.push({id:newId(),title:'',enabled:true,links:[]});mark();renderColumns();columns.querySelector(`#column-title-${footer.columns.length-1}`).focus();
      });
      form.querySelector('#footer-add-social').addEventListener('click',()=>{
        if(footer.socials.length>=6){toast('حداکثر ۶ پیوند شبکه اجتماعی مجاز است.');return;}
        footer.socials.push({id:newId(),title:'',url:'',enabled:true});mark();renderSocials();socials.querySelector(`#social-0-${footer.socials.length-1}-title`).focus();
      });
      logo.addEventListener('change',()=>{if(objectURL)URL.revokeObjectURL(objectURL);objectURL=logo.files[0]?URL.createObjectURL(logo.files[0]):null;preview.src=objectURL||logoURL;if(objectURL)reset.checked=false;mark();});
      reset.addEventListener('change',()=>{if(reset.checked){logo.value='';if(objectURL)URL.revokeObjectURL(objectURL);objectURL=null;preview.src='/static/frontend/brand.svg';}else preview.src=logoURL;mark();});
      const beforeUnload=event=>{if(dirty){event.preventDefault();event.returnValue='';}};
      const confirmLeave=()=>!dirty||window.confirm('تغییرات فوتر هنوز ذخیره نشده‌اند. از صفحه خارج می‌شوید؟');
      const clickGuard=event=>{const link=event.target.closest('a[href]'),logout=event.target.closest('#management-logout');if(!dirty||(!logout&&(!link||link.target==='_blank'||link.download||link.href===location.href)))return;if(!confirmLeave()){event.preventDefault();event.stopImmediatePropagation();}else dirty=false;};
      const editorURL=location.pathname+location.search+location.hash;
      const popGuard=event=>{if(!dirty)return;if(!confirmLeave()){history.pushState({},'',editorURL);event.stopImmediatePropagation();}else dirty=false;};
      window.addEventListener('beforeunload',beforeUnload);document.addEventListener('click',clickGuard,true);window.addEventListener('popstate',popGuard,true);
      form.addEventListener('submit',async event=>{
        event.preventDefault();if(saving||!form.reportValidity())return;
        for(const [field,id] of Object.entries({description:'description',contact_title:'contact-title',address:'address',phone:'phone',phone_url:'phone-url',email:'email',copyright:'copyright'}))footer[field]=form.querySelector('#footer-'+id).value;
        form.querySelector('[data-error]').hidden=true;
        const controls=[...form.querySelectorAll('input,textarea,button')].map(control=>[control,control.disabled]);controls.forEach(([control])=>control.disabled=true);saving=true;
        let footerSaved=false;
        try{
          await api('appearance/footer/',{method:'PATCH',data:footer});footerSaved=true;
          let result;
          if(logo.files[0]){const data=new FormData();data.append('image',logo.files[0]);result=await api('appearance/footer/logo/',{method:'POST',data});}
          else if(reset.checked)result=await api('appearance/footer/logo/',{method:'DELETE'});
          if(result)logoURL=result.footer_logo;
          logo.value='';reset.checked=false;if(objectURL)URL.revokeObjectURL(objectURL);objectURL=null;preview.src=logoURL;dirty=false;toast('تنظیمات فوتر ذخیره شد.');
        }catch(error){if(footerSaved)error.message='تنظیمات فوتر ذخیره شد، اما ذخیره لوگو انجام نشد. '+error.message;showError(form,error);}
        finally{saving=false;controls.forEach(([control,disabled])=>control.disabled=disabled);}
      });
      return ()=>{window.removeEventListener('beforeunload',beforeUnload);document.removeEventListener('click',clickGuard,true);window.removeEventListener('popstate',popGuard,true);if(objectURL)URL.revokeObjectURL(objectURL);};
    },
  };
}
