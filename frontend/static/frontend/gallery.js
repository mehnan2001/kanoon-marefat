import { e, mediaURL } from './ui.js';

export function galleryFigure(item) {
  const label = item.title || item.caption || 'تصویر کانون';
  return `<figure><a href="${mediaURL(item.image)}" data-lightbox data-caption="${e(item.caption || label)}" aria-label="بزرگ‌نمایی ${e(label)}"><img src="${mediaURL(item.image)}" width="400" height="260" alt="${e(label)}" loading="lazy"></a>${item.caption ? `<figcaption>${e(item.caption)}</figcaption>` : ''}</figure>`;
}

export function bindGallery(root) {
  const links = [...root.querySelectorAll('[data-lightbox]')];
  if (!links.length) return () => {};
  const dialog = document.createElement('dialog');
  dialog.className = 'gallery-lightbox';
  dialog.setAttribute('aria-label','نمایش بزرگ تصویر');
  dialog.innerHTML = '<button type="button" class="lightbox-close" aria-label="بستن تصویر">×</button><button type="button" class="lightbox-prev" aria-label="تصویر قبلی">→</button><figure><img alt=""><figcaption></figcaption></figure><button type="button" class="lightbox-next" aria-label="تصویر بعدی">←</button>';
  document.body.append(dialog);
  let current = 0, trigger;
  function show(index) {
    current = (index + links.length) % links.length;
    const link = links[current], img = dialog.querySelector('img');
    img.src = link.href;
    img.alt = link.querySelector('img')?.alt || '';
    dialog.querySelector('figcaption').textContent = link.dataset.caption || img.alt;
  }
  const click = event => {
    const link = event.target.closest('[data-lightbox]');
    if (!link || event.ctrlKey || event.metaKey || event.shiftKey) return;
    event.preventDefault(); trigger = link; show(links.indexOf(link)); dialog.showModal();
  };
  root.addEventListener('click',click);
  dialog.querySelector('.lightbox-close').onclick = () => dialog.close();
  dialog.querySelector('.lightbox-prev').onclick = () => show(current-1);
  dialog.querySelector('.lightbox-next').onclick = () => show(current+1);
  dialog.addEventListener('click',event => { if(event.target === dialog) dialog.close(); });
  dialog.addEventListener('close',() => { if(trigger?.isConnected) trigger.focus({preventScroll:true}); });
  dialog.addEventListener('keydown',event => {
    if(event.key === 'ArrowLeft') { event.preventDefault(); show(current+1); }
    if(event.key === 'ArrowRight') { event.preventDefault(); show(current-1); }
  });
  return () => { root.removeEventListener('click',click); dialog.close(); dialog.remove(); };
}
