import { api } from '../api.js';
import { e, showError, toast } from '../ui.js';

export async function homepageVisibility(user) {
  if (!user.can_manage_appearance) return {title:'صفحه اصلی',html:'<section class="management-card"><h1>صفحه اصلی</h1><p>شما مجوز مدیریت ظاهر سایت را ندارید.</p></section>'};
  const settings=await api('appearance/');
  const sections=settings.homepage;
  const heroButtons=sections.find(section=>section.id==='hero').buttons;
  return {
    title:'مدیریت صفحه اصلی',
    html:`<div class="management-page-heading"><div><span class="small-label">مدیریت ظاهر سایت</span><h1>بخش‌های صفحه اصلی</h1><p>نمایش و ترتیب بخش‌های صفحه اصلی را تنظیم کنید.</p></div><a class="button button-outline" href="/" target="_blank" rel="noopener">مشاهده سایت ↗</a></div>
      <form id="homepage-visibility"><div class="management-editor-grid"><section class="management-card"><h2>نمایش و ترتیب بخش‌ها</h2><p class="field-help">پنهان‌کردن یک بخش، اطلاعات و صفحه مستقل آن را حذف نمی‌کند.</p><div id="homepage-sections">${sections.map((section,index)=>`<div class="homepage-section-row" data-section-id="${e(section.id)}"><label class="switch-row"><span><strong>${e(section.title)}</strong></span><input type="checkbox" name="${e(section.id)}" ${section.enabled?'checked':''} aria-label="نمایش ${e(section.title)}"></label><div class="form-field homepage-section-title"><label for="section-title-${e(section.id)}">عنوان بخش</label><input id="section-title-${e(section.id)}" data-section-title="${e(section.id)}" required maxlength="100" value="${e(section.title)}"></div>${typeof section.description === 'string' ? `<div class="form-field homepage-section-description"><label for="section-description-${e(section.id)}">توضیح کوتاه</label><textarea id="section-description-${e(section.id)}" data-section-description="${e(section.id)}" maxlength="400" rows="2">${e(section.description)}</textarea></div>` : ''}${typeof section.count === 'number' ? `<div class="form-field homepage-section-count"><label for="section-count-${e(section.id)}">تعداد نمایش</label><input id="section-count-${e(section.id)}" data-section-count="${e(section.id)}" type="number" min="1" max="8" step="1" required value="${section.count}" inputmode="numeric"><small class="field-help">بین ۱ تا ۸</small></div>` : ''}<div class="header-menu-actions"><button type="button" data-section-move="up" aria-label="انتقال ${e(section.title)} به بالا" ${index===0?'disabled':''}>↑</button><button type="button" data-section-move="down" aria-label="انتقال ${e(section.title)} به پایین" ${index===sections.length-1?'disabled':''}>↓</button></div></div>`).join('')}</div></section><aside class="editor-sidebar"><section class="management-card"><h2>تصویر بنر اصلی</h2><div class="upload-preview"><img id="hero-image-preview" src="${e(settings.hero_image)}" alt="تصویر فعلی بنر"></div><div class="form-field"><label for="hero-image-file">انتخاب تصویر</label><input type="file" id="hero-image-file" accept=".jpg,.jpeg,.png,.webp"><small class="field-help">JPG، PNG یا WEBP، حداکثر ۵ مگابایت</small></div><label class="builder-checkbox"><input type="checkbox" id="hero-image-default"> استفاده از تصویر پیش‌فرض</label></section><section class="management-card spaced"><h2>دکمه‌های بنر</h2><div class="form-field"><label for="hero-primary-title">متن دکمه اول</label><input id="hero-primary-title" data-hero-button="primary" required maxlength="60" value="${e(heroButtons.primary.title)}"></div><div class="form-field spaced"><label for="hero-primary-url">لینک دکمه اول</label><input id="hero-primary-url" data-hero-button="primary" required maxlength="500" dir="ltr" value="${e(heroButtons.primary.url)}"></div><div class="form-field spaced"><label for="hero-secondary-title">متن دکمه دوم</label><input id="hero-secondary-title" data-hero-button="secondary" required maxlength="60" value="${e(heroButtons.secondary.title)}"></div><div class="form-field spaced"><label for="hero-secondary-url">لینک دکمه دوم</label><input id="hero-secondary-url" data-hero-button="secondary" required maxlength="500" dir="ltr" value="${e(heroButtons.secondary.url)}"></div></section><section class="management-card spaced"><h2>ذخیره تنظیمات</h2><p class="editor-note">پس از ذخیره، تغییرات در صفحه اصلی نمایش داده می‌شوند.</p><div class="form-error" data-error role="alert" hidden></div><button class="button button-wide" type="submit">ذخیره تغییرات</button></section></aside></div></form>`,
    bind(root) {
      const form=root.querySelector('#homepage-visibility');
      const list=form.querySelector('#homepage-sections');
      const image=form.querySelector('#hero-image-file'), resetImage=form.querySelector('#hero-image-default'), preview=form.querySelector('#hero-image-preview');
      let imageURL=settings.hero_image, objectURL=null;
      let dirty=false, saving=false, visibilityDirty=false, orderDirty=false, buttonsDirty=false;
      const changedTitles=new Set(), changedDescriptions=new Set(), changedCounts=new Set();
      form.addEventListener('change',event=>{if(event.target.type==='checkbox' && event.target.closest('#homepage-sections')){dirty=true;visibilityDirty=true;}});
      image.addEventListener('change',()=>{if(objectURL)URL.revokeObjectURL(objectURL);objectURL=image.files[0]?URL.createObjectURL(image.files[0]):null;preview.src=objectURL||imageURL;if(objectURL)resetImage.checked=false;dirty=true;});
      resetImage.addEventListener('change',()=>{if(resetImage.checked){image.value='';if(objectURL)URL.revokeObjectURL(objectURL);objectURL=null;preview.src=settings.default_hero_image;}else preview.src=imageURL;dirty=true;});
      form.addEventListener('input',event=>{if(event.target.dataset.sectionTitle){dirty=true;changedTitles.add(event.target.dataset.sectionTitle);} if(event.target.dataset.sectionDescription){dirty=true;changedDescriptions.add(event.target.dataset.sectionDescription);} if(event.target.dataset.sectionCount){dirty=true;changedCounts.add(event.target.dataset.sectionCount);} if(event.target.dataset.heroButton){dirty=true;buttonsDirty=true;}});
      list.addEventListener('click',event=>{
        const button=event.target.closest('[data-section-move]');if(!button)return;
        const row=button.closest('[data-section-id]'), up=button.dataset.sectionMove==='up';
        const neighbor=up?row.previousElementSibling:row.nextElementSibling;if(!neighbor)return;
        if(up)list.insertBefore(row,neighbor);else list.insertBefore(neighbor,row);
        [...list.children].forEach((item,index,rows)=>{item.querySelector('[data-section-move=up]').disabled=index===0;item.querySelector('[data-section-move=down]').disabled=index===rows.length-1;});
        dirty=true;orderDirty=true;
        (button.disabled?row.querySelector(up?'[data-section-move=down]':'[data-section-move=up]'):button).focus();
      });
      const beforeUnload=event=>{if(dirty){event.preventDefault();event.returnValue='';}};
      const confirmLeave=()=>!dirty||window.confirm('تغییرات صفحه اصلی هنوز ذخیره نشده‌اند. از صفحه خارج می‌شوید؟');
      const clickGuard=event=>{const link=event.target.closest('a[href]'),logout=event.target.closest('#management-logout');if(!dirty||(!logout&&(!link||link.target==='_blank'||link.download||link.href===location.href)))return;if(!confirmLeave()){event.preventDefault();event.stopImmediatePropagation();}else dirty=false;};
      const editorURL=location.pathname+location.search+location.hash;
      const popGuard=event=>{if(!dirty)return;if(!confirmLeave()){history.pushState({},'',editorURL);event.stopImmediatePropagation();}else dirty=false;};
      window.addEventListener('beforeunload',beforeUnload);document.addEventListener('click',clickGuard,true);window.addEventListener('popstate',popGuard,true);
      form.addEventListener('submit',async event=>{
        event.preventDefault();if(saving || !form.reportValidity())return;
        const data={};
        if(visibilityDirty)data.visibility=Object.fromEntries(sections.map(section=>[section.id,form.elements[section.id].checked]));
        if(orderDirty)data.order=[...list.children].map(row=>row.dataset.sectionId);
        if(changedTitles.size)data.titles=Object.fromEntries([...changedTitles].map(id=>[id,form.querySelector(`[data-section-title="${id}"]`).value]));
        if(changedDescriptions.size)data.descriptions=Object.fromEntries([...changedDescriptions].map(id=>[id,form.querySelector(`[data-section-description="${id}"]`).value]));
        if(changedCounts.size)data.counts=Object.fromEntries([...changedCounts].map(id=>[id,Number(form.querySelector(`[data-section-count="${id}"]`).value)]));
        if(buttonsDirty)data.hero_buttons=Object.fromEntries(['primary','secondary'].map(id=>[id,{title:form.querySelector(`#hero-${id}-title`).value,url:form.querySelector(`#hero-${id}-url`).value}]));
        if(!Object.keys(data).length && !image.files[0] && !resetImage.checked){dirty=false;return;}
        const controls=[...form.querySelectorAll('input,textarea,button')].map(control=>[control,control.disabled]);controls.forEach(([control])=>control.disabled=true);saving=true;
        form.querySelector('[data-error]').hidden=true;
        let settingsSaved=false;
        try{if(Object.keys(data).length){await api('appearance/homepage/',{method:'PATCH',data});settingsSaved=true;}
          let result;if(image.files[0]){const upload=new FormData();upload.append('image',image.files[0]);result=await api('appearance/homepage/hero-image/',{method:'POST',data:upload});}else if(resetImage.checked)result=await api('appearance/homepage/hero-image/',{method:'DELETE'});
          if(result)imageURL=result.hero_image;image.value='';resetImage.checked=false;if(objectURL)URL.revokeObjectURL(objectURL);objectURL=null;preview.src=imageURL;dirty=false;visibilityDirty=false;orderDirty=false;changedTitles.clear();changedDescriptions.clear();changedCounts.clear();buttonsDirty=false;toast('تنظیمات صفحه اصلی ذخیره شد.');}
        catch(error){if(settingsSaved)error.message='تنظیمات صفحه ذخیره شد، اما ذخیره تصویر انجام نشد. '+error.message;showError(form,error);}
        finally{saving=false;controls.forEach(([control,disabled])=>control.disabled=disabled);}
      });
      return ()=>{window.removeEventListener('beforeunload',beforeUnload);document.removeEventListener('click',clickGuard,true);window.removeEventListener('popstate',popGuard,true);if(objectURL)URL.revokeObjectURL(objectURL);};
    },
  };
}
