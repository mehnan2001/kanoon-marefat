import { api } from '../api.js';
import { e, showError, toast } from '../ui.js';

export async function headerEditor(user) {
  if(!user.can_manage_appearance) return {title:'مدیریت هدر',html:'<section class="management-card"><h1>مدیریت هدر</h1><p>شما مجوز مدیریت ظاهر سایت را ندارید.</p></section>'};
  const settings = await api('appearance/');
  const header = structuredClone(settings.header);
  let logoURL = settings.header_logo;
  return {
    title: 'مدیریت هدر',
    html: `<div class="management-page-heading"><div><span class="small-label">مدیریت ظاهر سایت</span><h1>مدیریت هدر</h1><p>عنوان، لوگو و پیوندهای منوی سایت را تنظیم کنید.</p></div><a class="button button-outline" href="/" target="_blank" rel="noopener">مشاهده سایت ↗</a></div>
      <form id="header-editor"><div class="management-editor-grid"><div>
        <section class="management-card"><h2 class="editor-heading">نام کانون</h2><div class="form-grid">
          <div class="form-field"><label for="header-title">عنوان سایت</label><input id="header-title" required maxlength="80" value="${e(header.title)}"></div>
          <div class="form-field"><label for="header-subtitle">متن زیر عنوان</label><input id="header-subtitle" maxlength="120" value="${e(header.subtitle)}"></div></div></section>
        <section class="management-card spaced"><h2 class="editor-heading">آیتم‌های منو</h2><p class="field-help">آیتم‌های اصلی قابل غیرفعال‌سازی هستند. ورود و حساب کاربری به‌صورت خودکار مدیریت می‌شوند.</p><div id="header-menu-editor"></div><button type="button" class="button button-outline spaced" id="header-add">افزودن پیوند</button></section>
        <section class="management-card spaced"><h2 class="editor-heading">دکمه سفارشی</h2><label class="builder-checkbox"><input id="header-button-enabled" type="checkbox" ${header.button.enabled ? 'checked' : ''}> نمایش دکمه در منو</label><div class="form-grid spaced"><div class="form-field"><label for="header-button-title">عنوان دکمه</label><input id="header-button-title" maxlength="60" value="${e(header.button.title)}"></div><div class="form-field"><label for="header-button-url">لینک دکمه</label><input id="header-button-url" dir="ltr" maxlength="500" value="${e(header.button.url)}" placeholder="/programs/"></div></div></section>
      </div><aside class="editor-sidebar"><section class="management-card"><h2>ذخیره هدر</h2><p class="editor-note">تغییرات بعد از ذخیره در سایت نمایش داده می‌شوند.</p><div class="form-error" data-error role="alert" hidden></div><button class="button button-wide" type="submit">ذخیره تغییرات</button></section>
        <section class="management-card spaced"><h2>لوگوی هدر</h2><div class="upload-preview"><img id="header-logo-preview" src="${e(logoURL)}" alt="لوگوی هدر"></div><div class="form-field"><label for="header-logo">انتخاب لوگو</label><input id="header-logo" type="file" accept=".jpg,.jpeg,.png,.webp"><span class="field-help">تصویر JPG، PNG یا WEBP تا ۵ مگابایت</span></div><label class="builder-checkbox"><input id="header-logo-default" type="checkbox"> استفاده از لوگوی پیش‌فرض</label></section></aside></div></form>`,
    bind(root) {
      const form=root.querySelector('#header-editor'), menu=root.querySelector('#header-menu-editor');
      const logo=form.querySelector('#header-logo'), resetLogo=form.querySelector('#header-logo-default');
      const preview=form.querySelector('#header-logo-preview');
      let dirty=false, objectURL=null, saving=false;
      const mark=()=>{dirty=true;};
      const renderMenu=()=>{
        menu.innerHTML=header.menu.map((item,index)=>`<div class="header-menu-item"><div class="header-menu-item-top"><strong>${e(item.title || 'پیوند جدید')}</strong><span class="field-help">${item.system ? 'سیستمی' : 'سفارشی'}</span><div class="header-menu-actions"><button type="button" data-move="up" data-index="${index}" aria-label="انتقال ${e(item.title)} به بالا" ${index===0?'disabled':''}>↑</button><button type="button" data-move="down" data-index="${index}" aria-label="انتقال ${e(item.title)} به پایین" ${index===header.menu.length-1?'disabled':''}>↓</button>${item.system?'':`<button type="button" class="link-danger" data-remove="${index}">حذف</button>`}</div></div><div class="form-grid"><div class="form-field"><label for="menu-title-${index}">عنوان پیوند</label><input id="menu-title-${index}" data-field="title" data-index="${index}" required maxlength="80" value="${e(item.title)}"></div><div class="form-field"><label for="menu-url-${index}">نشانی پیوند</label><input id="menu-url-${index}" data-field="url" data-index="${index}" required maxlength="500" dir="ltr" value="${e(item.url)}" placeholder="/news/ یا https://example.com"></div></div><label class="builder-checkbox"><input type="checkbox" data-field="enabled" data-index="${index}" ${item.enabled?'checked':''}> نمایش در منو</label></div>`).join('');
      };
      renderMenu();
      menu.addEventListener('input',event=>{
        const field=event.target.dataset.field;
        if(field){header.menu[Number(event.target.dataset.index)][field]=field==='enabled'?event.target.checked:event.target.value;mark();}
      });
      menu.addEventListener('click',event=>{
        const move=event.target.closest('[data-move]'), remove=event.target.closest('[data-remove]');
        if(move){const i=Number(move.dataset.index), j=i+(move.dataset.move==='up'?-1:1);[header.menu[i],header.menu[j]]=[header.menu[j],header.menu[i]];mark();renderMenu();menu.querySelector(`[data-move="${move.dataset.move}"][data-index="${j}"]`)?.focus();}
        if(remove){header.menu.splice(Number(remove.dataset.remove),1);mark();renderMenu();}
      });
      form.querySelector('#header-add').addEventListener('click',()=>{
        if(header.menu.length>=14){toast('حداکثر ۱۴ پیوند در منو مجاز است.');return;}
        let id;do{id='custom-'+crypto.randomUUID();}while(header.menu.some(item=>item.id===id));
        header.menu.push({id,title:'',url:'',enabled:true,system:false});mark();renderMenu();menu.querySelector(`#menu-title-${header.menu.length-1}`).focus();
      });
      form.addEventListener('input',mark);
      logo.addEventListener('change',()=>{
        if(objectURL) URL.revokeObjectURL(objectURL);
        objectURL=logo.files[0]?URL.createObjectURL(logo.files[0]):null;
        preview.src=objectURL || logoURL;
        if(objectURL)resetLogo.checked=false;
        mark();
      });
      resetLogo.addEventListener('change',()=>{if(resetLogo.checked){logo.value='';if(objectURL)URL.revokeObjectURL(objectURL);objectURL=null;preview.src='/static/frontend/brand.svg';}else preview.src=logoURL;mark();});
      const beforeUnload=event=>{if(dirty){event.preventDefault();event.returnValue='';}};
      const confirmLeave=()=>!dirty || window.confirm('تغییرات هدر هنوز ذخیره نشده‌اند. از صفحه خارج می‌شوید؟');
      const clickGuard=event=>{
        const link=event.target.closest('a[href]'), logout=event.target.closest('#management-logout');
        if(!dirty || (!logout && (!link || link.target==='_blank' || link.download || link.href===location.href))) return;
        if(!confirmLeave()){event.preventDefault();event.stopImmediatePropagation();}else dirty=false;
      };
      const editorURL=location.pathname+location.search+location.hash;
      const popGuard=event=>{
        if(!dirty)return;
        if(!confirmLeave()){history.pushState({},'',editorURL);event.stopImmediatePropagation();}else dirty=false;
      };
      window.addEventListener('beforeunload',beforeUnload);
      document.addEventListener('click',clickGuard,true);
      window.addEventListener('popstate',popGuard,true);
      form.addEventListener('submit',async event=>{
        event.preventDefault();if(saving || !form.reportValidity())return;
        header.title=form.querySelector('#header-title').value;
        header.subtitle=form.querySelector('#header-subtitle').value;
        header.button={enabled:form.querySelector('#header-button-enabled').checked,title:form.querySelector('#header-button-title').value,url:form.querySelector('#header-button-url').value};
        const errorBox=form.querySelector('[data-error]');errorBox.hidden=true;
        const controls=[...form.querySelectorAll('input,button')].map(control=>[control,control.disabled]);
        controls.forEach(([control])=>control.disabled=true);saving=true;
        let headerSaved=false;
        try{
          await api('appearance/header/',{method:'PATCH',data:header});headerSaved=true;
          let result;
          if(logo.files[0]){const data=new FormData();data.append('image',logo.files[0]);result=await api('appearance/header/logo/',{method:'POST',data});}
          else if(resetLogo.checked)result=await api('appearance/header/logo/',{method:'DELETE'});
          if(result)logoURL=result.header_logo;
          logo.value='';resetLogo.checked=false;if(objectURL)URL.revokeObjectURL(objectURL);objectURL=null;preview.src=logoURL;
          dirty=false;toast('تنظیمات هدر ذخیره شد.');
        }catch(error){
          if(headerSaved)error.message='تنظیمات منو ذخیره شد، اما ذخیره لوگو انجام نشد. '+error.message;
          showError(form,error);
        }finally{saving=false;controls.forEach(([control,disabled])=>control.disabled=disabled);}
      });
      return ()=>{window.removeEventListener('beforeunload',beforeUnload);document.removeEventListener('click',clickGuard,true);window.removeEventListener('popstate',popGuard,true);if(objectURL)URL.revokeObjectURL(objectURL);};
    },
  };
}
