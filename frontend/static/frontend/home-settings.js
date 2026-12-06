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
    const title=node.querySelector('h1,h2');
    // Keep the original welcome typography until the title is actually edited.
    if(title && !(setting.id==='hero' && setting.title==='به کانون معرفت خوش آمدید')) title.textContent=setting.title;
    if(setting.id==='quick') {
      node.setAttribute('aria-label',setting.title);
      if(setting.title!=='دسترسی سریع') {
        const heading=document.createElement('h2');heading.textContent=setting.title;node.prepend(heading);
      }
    }
    if(typeof setting.description === 'string') {
      const selector = {hero:'.mosque-hero-copy > p', news:'.reference-heading > p', programs:'.reference-heading > p', gallery:'.reference-heading > p', about:'.mosque-about-copy > p'}[setting.id];
      const description = selector && node.querySelector(selector);
      if(description && !(setting.id==='hero' && setting.description==='پایگاهی برای فرهنگ، ایمان و همدلی\nدر کنار مسجدالمهدی و همراه اهالی محله')) {
        description.textContent=setting.description;
        description.style.whiteSpace='pre-line';
        description.hidden=!setting.description;
      }
    }
    if(setting.id==='hero' && setting.buttons) {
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
