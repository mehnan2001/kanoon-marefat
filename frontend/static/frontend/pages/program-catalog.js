import { api } from '../api.js';
import { e, fa, icon, pageHeading, empty, pagination } from '../ui.js';
import { catalogCard } from '../program-presentation.js';
import { navigate } from '../router.js';

const options=(items,selected) => items.map(([value,label]) => `<option value="${e(value)}" ${value===selected ? 'selected' : ''}>${e(label)}</option>`).join('');

export async function programs() {
  const query=new URLSearchParams(location.search);
  const kind=['class','camp','event'].includes(query.get('kind')) ? query.get('kind') : '';
  const title=({class:'کلاس‌های کانون معرفت',camp:'اردوهای کانون معرفت',event:'برنامه‌ها و رویدادهای کانون'})[kind] || 'برنامه‌های کانون معرفت';
  const description=({class:'کلاس‌های قرآنی، فرهنگی و مهارتی؛ برنامه‌ای متناسب با علاقه و زمان خود انتخاب کنید.',camp:'تجربه همراهی، زیارت و سفر؛ مقصد، زمان حرکت و شرایط اردوها را ببینید.',event:'با رویدادهای پیش‌رو آشنا شوید و برنامه‌های برگزارشده را مرور کنید.'})[kind] || 'کلاس‌ها، اردوها و رویدادهای فرهنگی مذهبی مسجدالمهدی را اینجا دنبال کنید.';
  const values={q:query.get('q') || '',category:query.get('category') || '',registration:query.get('registration') || '',period:query.get('period') || '',sort:query.get('sort') || (kind==='class' ? 'newest' : 'soonest')};
  const params=new URLSearchParams();
  params.set('page_size','12');
  if(kind) params.set('kind',kind);
  for(const [name,value] of Object.entries(values)) if(value) params.set(name==='q' ? 'search' : name,value);
  if(query.get('page')) params.set('page',query.get('page'));
  const [data,facets]=await Promise.all([api('programs/?'+params),api('programs/facets/?'+new URLSearchParams(kind ? {kind} : {})).catch(() => ({categories:[]}))]);
  return {
    title,
    html:pageHeading(title,description,[[title]])+`<section class="container page-content catalog-page"><div class="catalog-toolbar"><div class="tabs" aria-label="نوع برنامه">${[['','همهٔ برنامه‌ها'],['class','کلاس‌ها'],['camp','اردوها'],['event','رویدادها']].map(([value,label]) => `<a class="tab ${kind===value ? 'active' : ''}" href="/programs/${value ? '?kind='+value : ''}" ${kind===value ? 'aria-current="page"' : ''}>${label}</a>`).join('')}</div><p class="catalog-result-count">${fa(data.count)} برنامه</p></div><form id="search-form" class="catalog-filters" role="search">${kind ? `<input type="hidden" name="kind" value="${kind}">` : ''}<div class="form-field catalog-search"><label for="catalog-search">جستجوی برنامه</label><div class="catalog-search-input">${icon('search')}<input id="catalog-search" name="q" value="${e(values.q)}" placeholder="نام کلاس، اردو یا برنامه…" aria-label="جستجوی برنامه"></div></div><div class="form-field"><label for="catalog-category">موضوع</label><select id="catalog-category" name="category">${options([['','همه موضوع‌ها'],...facets.categories.map(value => [value,value])],values.category)}</select></div><div class="form-field"><label for="catalog-registration">وضعیت ثبت‌نام</label><select id="catalog-registration" name="registration">${options([['','همه وضعیت‌ها'],['informational','اطلاع‌رسانی'],['open','ثبت‌نام فعال'],['full','ظرفیت تکمیل'],['closed','ثبت‌نام بسته'],['not_started','ثبت‌نام به‌زودی'],['ended','پایان مهلت'],['past','برگزارشده']],values.registration)}</select></div><div class="form-field"><label for="catalog-period">زمان برگزاری</label><select id="catalog-period" name="period">${options([['','همه زمان‌ها'],['upcoming','آینده'],['past','گذشته'],['unscheduled','زمان اعلام‌نشده']],values.period)}</select></div><div class="form-field"><label for="catalog-sort">مرتب‌سازی</label><select id="catalog-sort" name="sort">${options([['soonest','نزدیک‌ترین زمان'],['newest','تازه‌ترین برنامه'],['price','کمترین هزینه']],values.sort)}</select></div><button class="button catalog-filter-button" type="submit" aria-label="جستجو">اعمال فیلتر</button></form><div class="catalog-results-heading"><span>${values.q ? `نتایج جستجو برای «${e(values.q)}»` : 'انتخاب و مشاهده برنامه‌ها'}</span><a class="text-link" href="/programs/${kind ? '?kind='+kind : ''}">پاک‌کردن فیلترها</a></div>${data.results.length ? `<div class="program-grid catalog-grid">${data.results.map(catalogCard).join('')}</div>` : empty('برنامه‌ای پیدا نشد','جستجو یا فیلترها را تغییر دهید؛ ممکن است برنامه مناسب شما در بخش دیگری باشد.',`<a class="button button-outline button-small" href="/programs/${kind ? '?kind='+kind : ''}">حذف فیلترها</a>`)}${pagination(data)}</section>`,
    bind(root) {
      const form=root.querySelector('#search-form');
      const apply=() => {
        const result=new URLSearchParams();
        for(const [key,value] of new FormData(form)) if(String(value).trim()) result.set(key,String(value).trim());
        navigate('/programs/?'+result);
      };
      form.addEventListener('submit',event => { event.preventDefault(); apply(); });
      form.querySelectorAll('select').forEach(select => select.addEventListener('change',apply));
    },
  };
}
