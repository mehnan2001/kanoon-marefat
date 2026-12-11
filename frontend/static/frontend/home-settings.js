// Stable section identifiers are shared with Django and the appearance panel.
export function homeSettings() {
  try { return JSON.parse(document.querySelector('#homepage-settings').textContent); }
  catch { return []; }
}
export function arrangeHome(html, sections) {
  if(!sections.length) return html;
  const template=document.createElement('template');template.innerHTML=html;
  const wrapper=template.content.querySelector('.home-page');
  try {
    const image=JSON.parse(document.querySelector('#homepage-hero-image').textContent);
    if (typeof image === 'string' && image) wrapper.querySelector('[data-home-section="hero"]').style.setProperty('--hero-image', `url(${JSON.stringify(image)})`);
  } catch { /* Retain the bundled default. */ }
  for(const setting of sections) {
    const node=wrapper.querySelector(`[data-home-section="${setting.id}"]`);
    if(!node) continue;
    if(!setting.enabled){node.remove();continue;}
    if(setting.id==='hero' && Array.isArray(setting.slides)) renderHero(node, setting, JSON.parse(document.querySelector('#homepage-hero-image').textContent));
    const title=node.querySelector('h1,h2');
    // Keep the original welcome typography until the title is actually edited.
    if(title && !(setting.id==='hero' && (setting.title==='به کانون معرفت خوش آمدید' || Array.isArray(setting.slides)))) title.textContent=setting.title;
    if(setting.id==='quick') {
      node.setAttribute('aria-label',setting.title);
      if(setting.title!=='دسترسی سریع') {
        const heading=document.createElement('h2');heading.textContent=setting.title;node.prepend(heading);
      }
    }
    if(typeof setting.description === 'string' && !(setting.id==='hero' && Array.isArray(setting.slides))) {
      const selector = {hero:'.mosque-hero-copy > p', news:'.reference-heading > p', programs:'.reference-heading > p', gallery:'.reference-heading > p', about:'.mosque-about-copy > p'}[setting.id];
      const description = selector && node.querySelector(selector);
      if(description && !(setting.id==='hero' && setting.description==='پایگاهی برای فرهنگ، ایمان و همدلی\nدر کنار مسجدالمهدی و همراه اهالی محله')) {
        description.textContent=setting.description;
        description.style.whiteSpace='pre-line';
        description.hidden=!setting.description;
      }
    }
    if(setting.id==='hero' && setting.buttons && !Array.isArray(setting.slides)) {
      const links=node.querySelectorAll('.mosque-hero-actions a');
      [setting.buttons.primary,setting.buttons.secondary].forEach((button,index)=>{
        const link=links[index];if(!link || !button)return;
        link.href=button.url;
        const icon=link.querySelector('svg');
        link.replaceChildren(...(icon?[icon]:[]),document.createTextNode(' '+button.title));
      });
    }
    wrapper.append(node);
  }
  return template.innerHTML;
}

const esc = value => String(value ?? '').replace(/[&<>"']/g, char => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[char]));
function renderHero(node, setting, fallbackImage) {
  const active = setting.slides.filter(slide => slide.enabled);
  const slider = setting.slider || {autoplay:false,duration:6,transition:'fade',arrows:false,indicators:false};
  const track = document.createElement('div');
  track.className = 'mosque-hero-track';
  track.setAttribute('data-hero-slider', '');
  track.setAttribute('data-transition', slider.transition);
  track.setAttribute('data-autoplay', String(Boolean(slider.autoplay && active.length > 1)));
  track.setAttribute('data-duration', String(slider.duration || 6));
  if(!active.length) { node.replaceChildren(track); return; }
  track.innerHTML = active.map((slide,index) => {
    const buttons = (slide.buttons || []).filter(button => button.enabled && button.title && button.url);
    const hasContent = Boolean(slide.title || slide.subtitle || slide.description || buttons.length);
    const style = button => button.style === 'gold' ? 'button-gold' : button.style === 'text' ? 'hero-text-button' : 'hero-outline';
    return `<article class="hero-slide${index===0?' is-active':''}${hasContent?'':' hero-slide--empty'}" data-slide-index="${index}" tabindex="${index===0?'0':'-1'}" aria-hidden="${index===0?'false':'true'}" style="--hero-text-color:${esc(slide.text_color || '#ffffff')};--hero-overlay:${Math.max(0,Math.min(1,Number(slide.overlay ?? .55)))};--hero-desktop-focus:${esc(slide.desktop_focus || 'center')};--hero-mobile-focus:${esc(slide.mobile_focus || 'center')}"><picture class="hero-slide-media">${slide.mobile_image_url?`<source media="(max-width: 780px)" srcset="${esc(slide.mobile_image_url)}">`:''}<img src="${esc(slide.image_url || fallbackImage)}" alt="" loading="${index===0?'eager':'lazy'}" decoding="async"${index===0?' fetchpriority="high"':''}></picture><div class="container hero-slide-inner"><div class="mosque-hero-copy"${slide.alignment?` data-align="${esc(slide.alignment)}"`:''}>${slide.title?`<h1>${esc(slide.title)}</h1>`:''}${slide.subtitle?`<span class="mosque-hero-eyebrow">${esc(slide.subtitle)}</span>`:''}${slide.description?`<p>${esc(slide.description)}</p>`:''}${buttons.length?`<div class="mosque-hero-actions">${buttons.map(button=>`<a class="button ${style(button)}" href="${esc(button.url)}"${button.target==='_blank'?' target="_blank" rel="noopener noreferrer"':''}>${esc(button.title)}</a>`).join('')}</div>`:''}</div></div></article>`;
  }).join('');
  track.querySelectorAll('.hero-slide:not(:first-child) img').forEach(image => {
    image.dataset.src = image.src;
    image.removeAttribute('src');
    const source = image.closest('picture')?.querySelector('source');
    if (source?.srcset) { source.dataset.srcset = source.srcset; source.removeAttribute('srcset'); }
  });
  track.querySelectorAll('.hero-slide').forEach((slide, slideIndex) => {
    const link = active[slideIndex].image_link;
    if (!link) return;
    const picture = slide.querySelector('.hero-slide-media');
    if (!picture) return;
    const anchor = document.createElement('a');
    anchor.className = 'hero-slide-image-link';
    anchor.href = link;
    anchor.target = active[slideIndex].image_link_target === '_blank' ? '_blank' : '_self';
    if (anchor.target === '_blank') anchor.rel = 'noopener noreferrer';
    picture.replaceWith(anchor);
    anchor.appendChild(picture);
  });
  if(slider.arrows && active.length>1) track.insertAdjacentHTML('beforeend','<button class="hero-control hero-prev" type="button" aria-label="اسلاید قبلی">‹</button><button class="hero-control hero-next" type="button" aria-label="اسلاید بعدی">›</button>');
  if(slider.indicators && active.length>1) track.insertAdjacentHTML('beforeend',`<div class="hero-indicators" role="tablist" aria-label="اسلایدهای Hero">${active.map((_,index)=>`<button type="button" role="tab" aria-label="اسلاید ${index+1}" aria-selected="${index===0}" data-hero-indicator="${index}"></button>`).join('')}</div>`);
  node.replaceChildren(track);
}
