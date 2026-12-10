import { api } from '../api.js';
import { e, showError, toast } from '../ui.js';

const makeId = (prefix, used = new Set()) => { let id; do { id = `${prefix}-${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 8)}`; } while(used.has(id)); used.add(id); return id; };
const normalizeHeroIds = hero => { const slideIds=new Set(), buttonIds=new Set(); (hero.slides||[]).forEach(slide=>{if(!/^[a-z][a-z0-9_-]{0,63}$/.test(slide.id||'') || slideIds.has(slide.id)) slide.id=makeId('slide',slideIds); else slideIds.add(slide.id); (slide.buttons||[]).forEach(button=>{if(!/^[a-z][a-z0-9_-]{0,31}$/.test(button.id||'') || buttonIds.has(button.id)) button.id=makeId('button',buttonIds); else buttonIds.add(button.id);});}); return hero; };
const normalizeButtons = buttons => { const used=new Set(); return buttons.map(button=>{ const next={...button}; if(!/^[a-z][a-z0-9_-]{0,31}$/.test(next.id||'') || used.has(next.id)) next.id=makeId('button',used); else used.add(next.id); return next; }); };
const cloneSlideWithNewIds = slide => { const used=new Set(); return {...slide,id:makeId('slide'),buttons:normalizeButtons((slide.buttons||[]).map(button=>({...button,id:''}))).map(button=>({...button,id:makeId('button',used)}))}; };

const slideImagePreview = path => path ? (path.startsWith('/') ? path : `/media/${path}`) : '';
const buttonEditor = buttons => `<div class="hero-buttons-editor"><div class="hero-buttons-list">${buttons.map((button,index)=>`<div class="hero-button-row" data-button-index="${index}"><span class="hero-button-drag" aria-hidden="true">☷</span><input data-button-key="title" maxlength="60" value="${e(button.title||'')}" placeholder="متن دکمه"><input data-button-key="url" maxlength="500" dir="ltr" value="${e(button.url||'')}" placeholder="/مسیر یا https://..."><select data-button-key="style"><option value="gold" ${button.style==='gold'?'selected':''}>اصلی / طلایی</option><option value="outline" ${button.style==='outline'?'selected':''}>ثانویه / حاشیه‌دار</option><option value="text" ${button.style==='text'?'selected':''}>متنی</option></select><select data-button-key="target"><option value="_self" ${button.target!=='_blank'?'selected':''}>همان صفحه</option><option value="_blank" ${button.target==='_blank'?'selected':''}>تب جدید</option></select><label><input type="checkbox" data-button-key="enabled" ${button.enabled?'checked':''}> فعال</label><button type="button" class="link-button link-danger" data-button-remove>حذف</button><button type="button" class="icon-button" data-button-up aria-label="انتقال دکمه به بالا">↑</button><button type="button" class="icon-button" data-button-down aria-label="انتقال دکمه به پایین">↓</button></div>`).join('')}</div><button type="button" class="button button-outline button-small" data-button-add>افزودن دکمه</button></div>`;
function upgradeSlideCards(form, hero) {
  form.querySelectorAll('.hero-slide-item').forEach((row,index,rows) => {
    const slide = hero.slides.find(item => item.id === row.dataset.slideId) || {};
    const existing = [...row.children];
    const header = existing.shift();
    const summary = document.createElement('div');
    summary.className = 'hero-slide-summary';
    summary.innerHTML = `<span class="hero-slide-thumbs">${slide.image ? `<img src="${e(slideImagePreview(slide.image))}" alt="تصویر دسکتاپ">` : '<span class="hero-slide-thumb">D</span>'}${slide.mobile_image ? `<img src="${e(slideImagePreview(slide.mobile_image))}" alt="تصویر موبایل">` : '<span class="hero-slide-thumb">M</span>'}</span><span class="hero-slide-number">اسلاید ${index+1}</span><strong>${e(slide.title || 'بدون عنوان')}</strong><span class="hero-slide-status">${slide.enabled ? 'فعال' : 'غیرفعال'}</span><button type="button" class="hero-slide-toggle" aria-label="ویرایش اسلاید">ویرایش</button>`;
    const details = document.createElement('div');
    const deleteButton = document.createElement('button');
    deleteButton.type = 'button';
    deleteButton.className = 'link-button link-danger hero-slide-delete';
    deleteButton.dataset.slideDelete = '';
    deleteButton.setAttribute('aria-label', 'حذف اسلاید');
    deleteButton.textContent = '🗑';
    summary.append(deleteButton);
    details.className = 'hero-slide-details';
    existing.forEach(child => details.append(child));
    row.replaceChildren(summary, details);
    row.classList.add('hero-slide-card');
    details.insertAdjacentHTML('afterbegin', `<div class="hero-image-link-settings"><div class="form-field"><label>لینک تصویر</label><input data-slide-key="image_link" maxlength="500" dir="ltr" value="${e(slide.image_link || '')}" placeholder="/مسیر یا https://..."></div><div class="form-field"><label>نحوه باز شدن</label><select data-slide-key="image_link_target"><option value="_self" ${slide.image_link_target !== '_blank' ? 'selected' : ''}>همان صفحه</option><option value="_blank" ${slide.image_link_target === '_blank' ? 'selected' : ''}>تب جدید</option></select></div></div>`);
    summary.addEventListener('click', event => { if(event.target.closest('button')) event.preventDefault(); row.classList.toggle('is-open'); });
    const json = details.querySelector('[data-slide-key="buttons_json"]');
    if(!json) return;
    let buttons=[]; try { buttons=JSON.parse(json.value||'[]'); } catch { buttons=[]; }
    json.hidden=true;
    json.insertAdjacentHTML('afterend', `<div class="hero-buttons-heading"><strong>دکمه‌های این اسلاید</strong><small>اختیاری</small></div>${buttonEditor(buttons)}`);
    const sync = () => { const result=[...details.querySelectorAll('.hero-button-row')].map(buttonRow=>Object.fromEntries(['title','url','style','target','enabled'].map(key=>{const control=buttonRow.querySelector(`[data-button-key="${key}"]`);return [key,control.type==='checkbox'?control.checked:control.value];}))); json.value=JSON.stringify(result); json.dispatchEvent(new Event('input',{bubbles:true})); };
    details.addEventListener('click', event => {
      if(event.target.closest('[data-button-add]')) { const buttonList=details.querySelector('.hero-buttons-list'); if(buttonList.children.length>=4){toast('حداکثر ۴ دکمه برای هر اسلاید مجاز است.');return;} buttonList.insertAdjacentHTML('beforeend',`<div class="hero-button-row" data-button-index="${buttonList.children.length}"><span class="hero-button-drag" aria-hidden="true">☷</span><input data-button-key="title" maxlength="60" placeholder="متن دکمه"><input data-button-key="url" maxlength="500" dir="ltr" placeholder="/مسیر یا https://..."><select data-button-key="style"><option value="gold">اصلی / طلایی</option><option value="outline">ثانویه / حاشیه‌دار</option><option value="text">متنی</option></select><select data-button-key="target"><option value="_self">همان صفحه</option><option value="_blank">تب جدید</option></select><label><input type="checkbox" data-button-key="enabled" checked> فعال</label><button type="button" class="link-button link-danger" data-button-remove>حذف</button><button type="button" class="icon-button" data-button-up aria-label="انتقال دکمه به بالا">↑</button><button type="button" class="icon-button" data-button-down aria-label="انتقال دکمه به پایین">↓</button></div>`); sync(); return; }
      const buttonRow=event.target.closest('.hero-button-row'); if(!buttonRow)return;
      const list=details.querySelector('.hero-buttons-list'), buttonRows=[...list.children], at=buttonRows.indexOf(buttonRow);
      if(event.target.closest('[data-button-remove]')) buttonRow.remove();
      else if(event.target.closest('[data-button-up]') && at>0) list.insertBefore(buttonRow,buttonRows[at-1]);
      else if(event.target.closest('[data-button-down]') && at<buttonRows.length-1) list.insertBefore(buttonRows[at+1],buttonRow);
      else return;
      sync();
    });
    details.addEventListener('input', event => { if(event.target.closest('.hero-button-row')) sync(); const title=details.querySelector('[data-slide-key="title"]'); const status=details.querySelector('[data-slide-key="enabled"]'); if(title) summary.querySelector('strong').textContent=title.value||'بدون عنوان'; if(status) summary.querySelector('.hero-slide-status').textContent=status.checked?'فعال':'غیرفعال'; });
  });
}

const slideEditor = (hero) => `<section class="management-card spaced" id="hero-slides-editor"><div class="card-heading"><div><h2>اسلایدهای Hero</h2><p>اسلایدها فعلاً فقط در پنل مدیریت ذخیره می‌شوند.</p></div><button type="button" class="button button-small" id="add-hero-slide">افزودن اسلاید</button></div><div class="form-grid" id="hero-slider-settings"><label class="switch-row"><span><strong>پخش خودکار</strong></span><input type="checkbox" data-slider-key="autoplay" ${hero.slider.autoplay?'checked':''}></label><div class="form-field"><label>مدت نمایش (ثانیه)</label><input type="number" min="2" max="30" data-slider-key="duration" value="${hero.slider.duration}"></div><div class="form-field"><label>نوع انتقال</label><select data-slider-key="transition"><option value="fade" ${hero.slider.transition==='fade'?'selected':''}>محو شدن</option><option value="slide" ${hero.slider.transition==='slide'?'selected':''}>حرکت</option></select></div><label class="switch-row"><span><strong>نمایش فلش‌ها</strong></span><input type="checkbox" data-slider-key="arrows" ${hero.slider.arrows?'checked':''}></label><label class="switch-row"><span><strong>نمایش نشانگرها</strong></span><input type="checkbox" data-slider-key="indicators" ${hero.slider.indicators?'checked':''}></label></div><div id="hero-slides-list">${hero.slides.map((slide,index)=>slideEditorItem(slide,index,hero.slides.length)).join('')}</div></section>`;
const slideEditorItem = (slide,index,total) => `<article class="hero-slide-item" data-slide-id="${e(slide.id)}"><div class="builder-field-head"><strong>اسلاید ${index+1}</strong><div class="builder-order"><button type="button" data-slide-move="up" ${index===0?'disabled':''} aria-label="انتقال اسلاید به بالا">↑</button><button type="button" data-slide-move="down" ${index===total-1?'disabled':''} aria-label="انتقال اسلاید به پایین">↓</button><button type="button" data-slide-copy aria-label="کپی اسلاید">کپی</button><button type="button" data-slide-remove aria-label="حذف اسلاید">×</button></div></div><label class="switch-row"><span><strong>اسلاید فعال باشد</strong></span><input type="checkbox" data-slide-key="enabled" ${slide.enabled?'checked':''}></label><div class="form-grid"><div class="form-field"><label>عنوان</label><input data-slide-key="title" maxlength="160" value="${e(slide.title)}"></div><div class="form-field"><label>زیرعنوان</label><input data-slide-key="subtitle" maxlength="200" value="${e(slide.subtitle)}"></div><div class="form-field full"><label>توضیحات</label><textarea data-slide-key="description" maxlength="500" rows="3">${e(slide.description)}</textarea></div><div class="form-field"><label>چینش متن</label><select data-slide-key="alignment"><option value="right" ${slide.alignment==='right'?'selected':''}>راست</option><option value="center" ${slide.alignment==='center'?'selected':''}>وسط</option><option value="left" ${slide.alignment==='left'?'selected':''}>چپ</option></select></div><div class="form-field"><label>رنگ متن</label><input type="color" data-slide-key="text_color" value="${e(slide.text_color)}"></div><div class="form-field"><label>تمرکز دسکتاپ</label><input data-slide-key="desktop_focus" value="${e(slide.desktop_focus)}" placeholder="center یا 40%"></div><div class="form-field"><label>تمرکز موبایل</label><input data-slide-key="mobile_focus" value="${e(slide.mobile_focus)}" placeholder="center یا 40%"></div><div class="form-field"><label>شدت Overlay</label><input type="number" min="0" max="1" step="0.05" data-slide-key="overlay" value="${slide.overlay}"></div><div class="form-field"><label>تصویر دسکتاپ</label><input type="file" accept=".jpg,.jpeg,.png,.webp" data-slide-image="desktop"><small class="field-help">${slide.image?'تصویر بارگذاری شده است.':'اختیاری'}</small></div><div class="form-field"><label>تصویر موبایل</label><input type="file" accept=".jpg,.jpeg,.png,.webp" data-slide-image="mobile"><small class="field-help">${slide.mobile_image?'تصویر بارگذاری شده است.':'اختیاری'}</small></div></div><div class="form-field"><label>دکمه‌ها</label><textarea data-slide-key="buttons_json" rows="3" placeholder='[{"title":"...","url":"/programs/","style":"gold","enabled":true}]'>${e(JSON.stringify(slide.buttons))}</textarea><small class="field-help">فهرست JSON؛ متن و دکمه‌ها اختیاری هستند.</small></div></article>`;

export async function homepageVisibility(user) {
  if (!user.can_manage_appearance) return {title:'صفحه اصلی',html:'<section class="management-card"><h1>صفحه اصلی</h1><p>شما مجوز مدیریت ظاهر سایت را ندارید.</p></section>'};
  const settings=await api('appearance/');
  const sections=settings.homepage;
  const hero=sections.find(section=>section.id==='hero');
  const heroButtons=hero.buttons;
  hero.slider=hero.slider || {autoplay:true,duration:6,transition:'fade',arrows:true,indicators:true};
  hero.slides=hero.slides || [];
  normalizeHeroIds(hero);
  return {
    title:'مدیریت صفحه اصلی',
    html:`<div class="management-page-heading"><div><span class="small-label">مدیریت ظاهر سایت</span><h1>بخش‌های صفحه اصلی</h1><p>نمایش و ترتیب بخش‌های صفحه اصلی را تنظیم کنید.</p></div><a class="button button-outline" href="/" target="_blank" rel="noopener">مشاهده سایت ↗</a></div>
      <form id="homepage-visibility"><div class="management-editor-grid"><section class="management-card"><h2>نمایش و ترتیب بخش‌ها</h2><p class="field-help">پنهان‌کردن یک بخش، اطلاعات و صفحه مستقل آن را حذف نمی‌کند.</p><div id="homepage-sections">${sections.map((section,index)=>`<div class="homepage-section-row" data-section-id="${e(section.id)}"><label class="switch-row"><span><strong>${e(section.title)}</strong></span><input type="checkbox" name="${e(section.id)}" ${section.enabled?'checked':''} aria-label="نمایش ${e(section.title)}"></label><div class="form-field homepage-section-title"><label for="section-title-${e(section.id)}">عنوان بخش</label><input id="section-title-${e(section.id)}" data-section-title="${e(section.id)}" required maxlength="100" value="${e(section.title)}"></div>${typeof section.description === 'string' ? `<div class="form-field homepage-section-description"><label for="section-description-${e(section.id)}">توضیح کوتاه</label><textarea id="section-description-${e(section.id)}" data-section-description="${e(section.id)}" maxlength="400" rows="2">${e(section.description)}</textarea></div>` : ''}${typeof section.count === 'number' ? `<div class="form-field homepage-section-count"><label for="section-count-${e(section.id)}">تعداد نمایش</label><input id="section-count-${e(section.id)}" data-section-count="${e(section.id)}" type="number" min="1" max="8" step="1" required value="${section.count}" inputmode="numeric"><small class="field-help">بین ۱ تا ۸</small></div>` : ''}<div class="header-menu-actions"><button type="button" data-section-move="up" aria-label="انتقال ${e(section.title)} به بالا" ${index===0?'disabled':''}>↑</button><button type="button" data-section-move="down" aria-label="انتقال ${e(section.title)} به پایین" ${index===sections.length-1?'disabled':''}>↓</button></div></div>`).join('')}</div></section><aside class="editor-sidebar"><section class="management-card"><h2>تصویر بنر اصلی</h2><div class="upload-preview"><img id="hero-image-preview" src="${e(settings.hero_image)}" alt="تصویر فعلی بنر"></div><div class="form-field"><label for="hero-image-file">انتخاب تصویر</label><input type="file" id="hero-image-file" accept=".jpg,.jpeg,.png,.webp"><small class="field-help">JPG، PNG یا WEBP، حداکثر ۵ مگابایت</small></div><label class="builder-checkbox"><input type="checkbox" id="hero-image-default"> استفاده از تصویر پیش‌فرض</label></section><section class="management-card spaced"><h2>دکمه‌های بنر</h2><div class="form-field"><label for="hero-primary-title">متن دکمه اول</label><input id="hero-primary-title" data-hero-button="primary" required maxlength="60" value="${e(heroButtons.primary.title)}"></div><div class="form-field spaced"><label for="hero-primary-url">لینک دکمه اول</label><input id="hero-primary-url" data-hero-button="primary" required maxlength="500" dir="ltr" value="${e(heroButtons.primary.url)}"></div><div class="form-field spaced"><label for="hero-secondary-title">متن دکمه دوم</label><input id="hero-secondary-title" data-hero-button="secondary" required maxlength="60" value="${e(heroButtons.secondary.title)}"></div><div class="form-field spaced"><label for="hero-secondary-url">لینک دکمه دوم</label><input id="hero-secondary-url" data-hero-button="secondary" required maxlength="500" dir="ltr" value="${e(heroButtons.secondary.url)}"></div></section><section class="management-card spaced"><h2>ذخیره تنظیمات</h2><p class="editor-note">پس از ذخیره، تغییرات در صفحه اصلی نمایش داده می‌شوند.</p><div class="form-error" data-error role="alert" hidden></div><button class="button button-wide" type="submit">ذخیره تغییرات</button></section></aside></div>${slideEditor(hero)}</form>`,
    bind(root) {
      const form=root.querySelector('#homepage-visibility');
      const list=form.querySelector('#homepage-sections');
      const image=form.querySelector('#hero-image-file'), resetImage=form.querySelector('#hero-image-default'), preview=form.querySelector('#hero-image-preview');
      let imageURL=settings.hero_image, objectURL=null;
      let dirty=false, saving=false, visibilityDirty=false, orderDirty=false, buttonsDirty=false;
      const changedTitles=new Set(), changedDescriptions=new Set(), changedCounts=new Set();
      const slideList=form.querySelector('#hero-slides-list');
      let slidesDirty=false, sliderDirty=false;
      upgradeSlideCards(form, hero);
      const readSlides=()=>[...slideList.querySelectorAll('.hero-slide-item')].map(row=>{const value=key=>row.querySelector(`[data-slide-key="${key}"]`);let buttons=[];try{buttons=normalizeButtons(JSON.parse(value('buttons_json').value||'[]'));}catch(error){throw new Error('ساختار JSON دکمه‌های یکی از اسلایدها معتبر نیست.');}return {id:row.dataset.slideId,image:hero.slides.find(item=>item.id===row.dataset.slideId)?.image||'',mobile_image:hero.slides.find(item=>item.id===row.dataset.slideId)?.mobile_image||'',image_link:value('image_link')?.value||'',image_link_target:value('image_link_target')?.value||'_self',title:value('title').value,subtitle:value('subtitle').value,description:value('description').value,buttons,alignment:value('alignment').value,desktop_focus:value('desktop_focus').value,mobile_focus:value('mobile_focus').value,text_color:value('text_color').value,overlay:Number(value('overlay').value),enabled:value('enabled').checked};});
      const refreshSlideList=slides=>{slideList.innerHTML=slides.map((slide,index)=>slideEditorItem(slide,index,slides.length)).join('');hero.slides=slides;upgradeSlideCards(form,hero);};
      form.querySelector('#add-hero-slide').addEventListener('click',()=>{const slides=readSlides();const used=new Set(slides.map(slide=>slide.id));const id=makeId('slide',used);slides.push({id,title:'',subtitle:'',description:'',image_link:'',image_link_target:'_self',buttons:[],alignment:'center',desktop_focus:'center',mobile_focus:'center',text_color:'#ffffff',overlay:.55,enabled:true});refreshSlideList(slides);slidesDirty=true;dirty=true;});
      slideList.addEventListener('click',event=>{const row=event.target.closest('.hero-slide-item');if(!row)return;const slides=readSlides(),index=slides.findIndex(item=>item.id===row.dataset.slideId);if(event.target.closest('[data-slide-remove]')){if(slides.length===1)return toast('حداقل یک اسلاید باید باقی بماند.');if(!window.confirm('این اسلاید حذف شود؟ تغییرات پس از ذخیره اعمال می‌شود.'))return;slides.splice(index,1);}else if(event.target.closest('[data-slide-copy]')){slides.splice(index+1,0,cloneSlideWithNewIds(slides[index]));}else if(event.target.closest('[data-slide-move]')){const direction=event.target.closest('[data-slide-move]').dataset.slideMove,next=direction==='up'?index-1:index+1;if(next<0||next>=slides.length)return;[slides[index],slides[next]]=[slides[next],slides[index]];}else return;refreshSlideList(slides);slidesDirty=true;dirty=true;});
      const persistedSlideIds=new Set(hero.slides.map(slide=>slide.id));
      const deletingSlides=new Set();
      slideList.addEventListener('click',async event=>{
        const remove=event.target.closest('[data-slide-delete]');
        if(!remove)return;
        event.preventDefault(); event.stopImmediatePropagation();
        const row=remove.closest('.hero-slide-item');
        if(!row || deletingSlides.has(row.dataset.slideId))return;
        const title=row.querySelector('.hero-slide-summary strong')?.textContent || 'اسلاید';
        if(!window.confirm(`«${title}» حذف شود؟ این عملیات فقط همین اسلاید را حذف می‌کند.`))return;
        const slideId=row.dataset.slideId;
        deletingSlides.add(slideId); remove.disabled=true;
        try {
          if(persistedSlideIds.has(slideId)) await api(`appearance/homepage/hero-slide/?slide_id=${encodeURIComponent(slideId)}`,{method:'DELETE'});
          const slides=readSlides().filter(slide=>slide.id!==slideId);
          refreshSlideList(slides); slidesDirty=!persistedSlideIds.has(slideId); dirty=slidesDirty||dirty;
          toast('اسلاید حذف شد.');
        } catch(error) { remove.disabled=false; showError(form,error); }
        finally { deletingSlides.delete(slideId); }
      });
      form.addEventListener('input',event=>{if(event.target.closest('#hero-slides-editor')){slidesDirty=true;dirty=true;}});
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
        if(slidesDirty){data.hero_slides=readSlides();data.hero_slider=Object.fromEntries([...form.querySelectorAll('[data-slider-key]')].map(control=>[control.dataset.sliderKey,control.type==='checkbox'?control.checked:control.dataset.sliderKey==='duration'?Number(control.value):control.value]));}
        if(!Object.keys(data).length && !image.files[0] && !resetImage.checked){dirty=false;return;}
        const controls=[...form.querySelectorAll('input,textarea,button')].map(control=>[control,control.disabled]);controls.forEach(([control])=>control.disabled=true);saving=true;
        form.querySelector('[data-error]').hidden=true;
        let settingsSaved=false;
        try{if(Object.keys(data).length){await api('appearance/homepage/',{method:'PATCH',data});settingsSaved=true;}
          let result;if(slidesDirty){for(const row of slideList.querySelectorAll('.hero-slide-item'))for(const input of row.querySelectorAll('[data-slide-image]'))if(input.files[0]){const upload=new FormData();upload.append('image',input.files[0]);upload.append('slide_id',row.dataset.slideId);upload.append('variant',input.dataset.slideImage);result=await api('appearance/homepage/hero-slide-image/',{method:'POST',data:upload});}}
          if(image.files[0]){const upload=new FormData();upload.append('image',image.files[0]);result=await api('appearance/homepage/hero-image/',{method:'POST',data:upload});}else if(resetImage.checked)result=await api('appearance/homepage/hero-image/',{method:'DELETE'});
          if(result)imageURL=result.hero_image;image.value='';resetImage.checked=false;if(objectURL)URL.revokeObjectURL(objectURL);objectURL=null;preview.src=imageURL;dirty=false;visibilityDirty=false;orderDirty=false;changedTitles.clear();changedDescriptions.clear();changedCounts.clear();buttonsDirty=false;slidesDirty=false;sliderDirty=false;toast('تنظیمات صفحه اصلی ذخیره شد.');}
        catch(error){if(settingsSaved)error.message='تنظیمات صفحه ذخیره شد، اما ذخیره تصویر انجام نشد. '+error.message;showError(form,error);}
        finally{saving=false;controls.forEach(([control,disabled])=>control.disabled=disabled);}
      });
      return ()=>{window.removeEventListener('beforeunload',beforeUnload);document.removeEventListener('click',clickGuard,true);window.removeEventListener('popstate',popGuard,true);if(objectURL)URL.revokeObjectURL(objectURL);};
    },
  };
}
