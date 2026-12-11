import { homeSettings, arrangeHome } from '../home-settings.js';
import { api } from '../api.js';
import { e, icon, newsCard, empty } from '../ui.js';
import { eventCard } from '../program-presentation.js';
import { galleryFigure, bindGallery } from '../gallery.js';

const heading = (title, description = '') => `<div class="reference-heading"><div><span class="heading-ornament" aria-hidden="true">❖</span><h2>${e(title)}</h2><span class="heading-ornament" aria-hidden="true">❖</span></div>${description ? `<p>${e(description)}</p>` : ''}</div>`;

export async function home() {
  const settings=homeSettings();
  const section=id=>settings.find(item=>item.id===id);
  const count=(id,fallback)=>section(id)?.count ?? fallback;
  const load=(id,path)=>section(id)?.enabled===false ? Promise.resolve({results:[]}) : api(path);
  const [news, gallery, programs] = await Promise.allSettled([load('news','news/?status=published'), load('gallery','gallery/'), load('programs','programs/?upcoming=true')]);
  const articles = news.status === 'fulfilled' ? news.value.results.filter(item => item.status === 'published' && new Date(item.published_at) <= new Date()).sort((a,b) => new Date(b.published_at)-new Date(a.published_at)).slice(0,count('news',2)) : [];
  const images = gallery.status === 'fulfilled' ? gallery.value.results.filter(item => item.is_published).slice(0,count('gallery',4)) : [];
  const upcoming = programs.status === 'fulfilled' ? programs.value.results.slice(0,count('programs',2)) : [];
  return {
    title: 'کانون معرفت | مسجدالمهدی',
    html: arrangeHome(`<div class="home-page">
      <section data-home-section="hero" class="mosque-hero" aria-labelledby="welcome-title"><div class="container mosque-hero-inner"><div class="mosque-hero-copy"><span class="mosque-hero-eyebrow">کانون فرهنگی مذهبی مسجدالمهدی</span><h1 id="welcome-title">به <span>کانون معرفت</span><br>خوش آمدید</h1><div class="gold-divider" aria-hidden="true"><span></span>❖<span></span></div><p>پایگاهی برای فرهنگ، ایمان و همدلی<br>در کنار مسجدالمهدی و همراه اهالی محله</p><div class="mosque-hero-actions"><a class="button button-gold" href="/programs/">${icon('clock')} مشاهده برنامه‌ها</a><a class="button hero-outline" href="/#about">${icon('mosque')} آشنایی با کانون</a></div></div></div><span class="hero-image-caption">تصویر نمادین مسجد</span></section>
      <section data-home-section="prayer" class="prayer-times-panel" aria-label="اوقات شرعی اصفهان"><div class="container">${heading('اوقات شرعی اصفهان')}<p class="prayer-subtitle"><time class="prayer-date"></time><span>به افق اصفهان · ساعت ایران</span></p><div class="prayer-grid" id="prayer-times" role="status">در حال دریافت اوقات شرعی…</div><p class="prayer-countdown" aria-live="off"></p><p class="prayer-method">محاسبه به روش تهران</p></div></section>
      <section data-home-section="quick" class="quick-access container" aria-label="دسترسی سریع"><div class="quick-grid">${[['book','کلاس‌های کانون','/programs/?kind=class'],['clock','برنامه‌ها و رویدادها','/programs/'],['news','اخبار و اطلاعیه‌ها','/news/'],['users','عضویت در کانون','/signup/']].map(([symbol,title,url]) => `<a href="${url}">${icon(symbol)}<span>${title}</span></a>`).join('')}</div></section>
      <section data-home-section="news" class="reference-section announcements"><div class="container">${heading('اخبار و اطلاعیه‌ها','آخرین اخبار، اطلاعیه‌ها و گزارش فعالیت‌های کانون معرفت')}<div class="news-grid">${articles.length ? articles.map(newsCard).join('') : empty(news.status === 'rejected' ? 'دریافت خبرها ممکن نشد' : 'هنوز خبری منتشر نشده است', 'خبرها و اطلاعیه‌های کانون در این بخش قرار می‌گیرند.')}</div><div class="section-more"><a class="text-link" href="/news/">مشاهده همه اخبار ←</a></div></div></section>
      <section data-home-section="programs" class="reference-section program-section"><div class="container">${heading('برنامه‌ها و رویدادهای پیش‌رو','همراهی در برنامه‌های فرهنگی و مذهبی کانون')}${upcoming.length ? `<div class="event-grid">${upcoming.map((item,index) => eventCard(item,index===0)).join('')}</div>` : `<div class="upcoming-empty">${icon('clock')}<div><h3>${programs.status === 'rejected' ? 'دریافت برنامه‌ها ممکن نشد' : 'زمان برنامه‌های آینده به‌زودی اعلام می‌شود'}</h3><p>کلاس‌ها و اردوهای کانون را در بخش برنامه‌ها ببینید.</p></div></div>`}<div class="section-more"><a class="text-link" href="/programs/">مشاهده همه برنامه‌ها ←</a></div></div></section>
      <section data-home-section="gallery" class="reference-section home-gallery-preview"><div class="container">${heading('گالری تصاویر','تصاویری از برنامه‌ها و لحظه‌های همراهی کانون')}<div class="site-gallery">${images.length ? images.map(galleryFigure).join('') : empty(gallery.status === 'rejected' ? 'دریافت تصاویر ممکن نشد' : 'هنوز تصویری منتشر نشده است', 'تصاویر فعالیت‌های کانون پس از انتشار در اینجا نمایش داده می‌شوند.')}</div><div class="section-more"><a class="text-link" href="/gallery/">مشاهده همه تصاویر ←</a></div></div></section>
      <section data-home-section="about" class="container about-container" id="about"><div class="mosque-about"><div class="mosque-about-art" aria-hidden="true"></div><div class="mosque-about-copy"><span class="small-label">درباره کانون معرفت</span><h2>معرفی کانون معرفت</h2><p>کانون معرفت، یک مرکز فرهنگی مذهبی وابسته به مسجدالمهدی است؛ فضایی برای همراهی اهالی محله و مشارکت در برنامه‌های فرهنگی، مذهبی و اجتماعی.</p><details><summary>بیشتر درباره ما</summary><p>در این سایت می‌توانید خبرهای کانون را دنبال کنید، با کلاس‌ها و اردوها آشنا شوید و ثبت‌نام و پرداخت خود را پیگیری کنید.</p><a href="/#contact" class="text-link">ارتباط با کانون ←</a></details></div></div></section>
    </div>`, settings),
    bind(root) {
      const prayerCleanup = bindPrayer(root), galleryCleanup = bindGallery(root), heroCleanup = bindHero(root);
      return () => { prayerCleanup(); galleryCleanup(); heroCleanup(); };
    },
  };
}

function bindHero(root) {
  const slider = root.querySelector('[data-hero-slider]');
  if(!slider) return ()=>{};
  const slides = [...slider.querySelectorAll('.hero-slide')];
  if(slides.length < 2) return ()=>{};
  const reduced = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  let current = 0, timer = null, touchStart = 0, swiping = false;
  const show = index => {
    current = (index + slides.length) % slides.length;
    const image = slides[current].querySelector('img[data-src]');
    if (image) { image.src = image.dataset.src; image.removeAttribute('data-src'); }
    const source = slides[current].querySelector('source[data-srcset]');
    if (source) { source.srcset = source.dataset.srcset; source.removeAttribute('data-srcset'); }
    slides.forEach((slide, position) => {
      const active = position === current;
      slide.classList.toggle('is-active', active);
      slide.setAttribute('aria-hidden', String(!active));
      slide.tabIndex = active ? 0 : -1;
    });
    slider.querySelectorAll('[data-hero-indicator]').forEach((button, position) => button.setAttribute('aria-selected', String(position === current)));
  };
  const stop = () => { if(timer !== null) { clearInterval(timer); timer = null; } };
  const durationMs = () => { const seconds = Number.parseInt(slider.dataset.duration, 10); return Math.max(2, Math.min(30, Number.isFinite(seconds) ? seconds : 6)) * 1000; };
  const start = () => { stop(); if(!reduced && slider.dataset.autoplay === 'true') timer = setInterval(() => show(current + 1), durationMs()); };
  const manualChange = index => { show(index); start(); };
  slider.querySelector('.hero-prev')?.addEventListener('click', () => manualChange(current - 1));
  slider.querySelector('.hero-next')?.addEventListener('click', () => manualChange(current + 1));
  slider.querySelectorAll('[data-hero-indicator]').forEach(button => button.addEventListener('click', () => manualChange(Number(button.dataset.heroIndicator))));
  slider.addEventListener('keydown', event => { if(event.key === 'ArrowLeft') { manualChange(current + 1); } if(event.key === 'ArrowRight') { manualChange(current - 1); } });
  slider.addEventListener('click', event => { if(swiping && event.target.closest('.hero-slide-image-link')) { event.preventDefault(); event.stopPropagation(); } swiping = false; }, true);
  slider.addEventListener('touchstart', event => { touchStart = event.changedTouches[0].clientX; swiping = false; }, {passive:true});
  slider.addEventListener('touchend', event => { const delta = event.changedTouches[0].clientX - touchStart; if(Math.abs(delta) > 40) { swiping = true; manualChange(current + (delta < 0 ? 1 : -1)); } }, {passive:true});
  const onVisibility = () => { if(document.hidden) stop(); else start(); };
  document.addEventListener('visibilitychange', onVisibility);
  start();
  return () => { stop(); document.removeEventListener('visibilitychange', onVisibility); };
}

function bindPrayer(root) {
  let stopped = false, timer, loading = false, data;
  const grid = root.querySelector('#prayer-times');
  if(!grid) return ()=>{};
  const dayInTehran = () => new Intl.DateTimeFormat('en-CA', {timeZone:'Asia/Tehran', year:'numeric', month:'2-digit',day:'2-digit'}).format(new Date());
  const digits = value => String(value).replace(/\d/g, char => '۰۱۲۳۴۵۶۷۸۹'[char]);
  const symbol = key => `<svg viewBox="0 0 40 32" fill="none" stroke="currentColor" stroke-width="1.6" aria-hidden="true">${['midnight','isha','maghrib'].includes(key) ? '<path d="M26 4a11 11 0 1 0 7 18A12 12 0 0 1 26 4Z"/>' : '<path d="M4 27h32M10 23a10 10 0 0 1 20 0M20 2v5M5 10l4 4m26-4-4 4M2 21h4m28 0h4"/>'}</svg>`;
  async function refresh() {
    if (loading || stopped) return;
    loading = true;
    try {
      const fresh = await api('prayer-times/?date=' + dayInTehran());
      if (stopped) return;
      data = fresh;
      grid.removeAttribute('role');
      grid.innerHTML = data.events.map(item => `<div class="prayer-card" data-prayer="${e(item.key)}"><span class="next-prayer-label" hidden>وقت بعدی</span><span class="prayer-icon">${symbol(item.key)}</span><span>${e(item.label)}</span><strong>${digits(e(item.time))}</strong></div>`).join('');
      tick();
    } catch {
      if (!stopped) { data = null; grid.innerHTML = '<div class="prayer-error">دریافت اوقات شرعی ممکن نشد. <button type="button" class="text-link">تلاش دوباره</button></div>'; grid.querySelector('button').onclick = refresh; root.querySelector('.prayer-countdown').textContent = ''; }
    } finally { loading = false; }
  }
  function tick() {
    if (!data || stopped) return;
    const now = Date.now();
    root.querySelector('.prayer-date').textContent = new Intl.DateTimeFormat('fa-IR', {timeZone:'Asia/Tehran', dateStyle:'full'}).format(now);
    if (data.date !== dayInTehran()) { refresh(); return; }
    const next = [...data.events, data.next_fajr].filter(item => new Date(item.at).getTime() > now).sort((a,b) => new Date(a.at)-new Date(b.at))[0];
    if (!next) { refresh(); return; }
    grid.querySelectorAll('.prayer-card').forEach(card => { const active = card.dataset.prayer === next.key; card.classList.toggle('active', active); card.querySelector('.next-prayer-label').hidden = !active; });
    const seconds = Math.max(0, Math.ceil((new Date(next.at).getTime()-now)/1000));
    const parts = [Math.floor(seconds/3600), Math.floor(seconds%3600/60), seconds%60].map(value => String(value).padStart(2,'0'));
    root.querySelector('.prayer-countdown').textContent = `تا ${next.label}: ${digits(parts.join(':'))}`;
  }
  refresh(); timer = setInterval(tick,1000);
  return () => { stopped = true; clearInterval(timer); };
}
