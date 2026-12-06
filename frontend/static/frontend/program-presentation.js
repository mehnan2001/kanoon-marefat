import { e, date, fa, money, icon, programVisual } from './ui.js';

export const kindLabel = program => ({class:'کلاس',camp:'اردو',event:'رویداد'}[program.kind] || 'برنامه');
// Visual emphasis only: the server's registration state remains authoritative.
export function registrationAppearance(program) {
  if(program.registration_enabled===false) return {state:'informational',label:'اطلاع‌رسانی'};
  const state=program.registration_state || (program.registration_open ? 'open' : 'closed');
  const limited=state==='open' && Number.isInteger(program.remaining_capacity) && program.remaining_capacity>0 && program.remaining_capacity<=3;
  const visualState=limited ? 'limited' : state;
  return {state:visualState,label:({open:'ثبت‌نام فعال',limited:'ظرفیت محدود',closed:'ثبت‌نام بسته',full:'ظرفیت تکمیل',ended:'مهلت ثبت‌نام پایان یافته',not_started:'ثبت‌نام به‌زودی',past:'برگزارشده'})[visualState] || 'ثبت‌نام بسته'};
}
export const registrationLabel = program => registrationAppearance(program).label;
export const eventTime = value => value ? new Intl.DateTimeFormat('fa-IR',{timeZone:'Asia/Tehran',hour:'2-digit',minute:'2-digit',hour12:false}).format(new Date(value)) : '';

export function capacityText(program) {
  if(program.registration_enabled===false) return '';
  if(program.capacity_mode==='segmented') return Object.values(program.group_capacities || {}).filter(group => group.enabled).map(group => `${group.label}: ${fa(group.remaining)} نفر باقی‌مانده${group.remaining===0 ? ' (تکمیل)' : ''}`).join(' · ');
  return program.remaining_capacity==null ? 'ظرفیت نامحدود' : `${fa(program.remaining_capacity)} نفر ظرفیت باقی‌مانده`;
}
export function groupLabel(value) { return ({women:'خانم‌ها',men:'آقایان'})[value] || '—'; }
export function ageText(program,selectedGroup='') {
  const label=prefix => { const low=program[prefix+'min_age'], high=program[prefix+'max_age']; return low==null && high==null ? '' : `${low==null ? '' : 'از '+fa(low)+' سال'} ${high==null ? '' : 'تا '+fa(high)+' سال'}`; };
  if(program.registration_enabled===false) return '';
  const result=(program.policy_capacity_mode || program.capacity_mode)==='segmented' ? ['women','men'].filter(key=>program[key+'_enabled'] && (!selectedGroup || key===selectedGroup)).map(key=>label(key+'_') ? groupLabel(key)+': '+label(key+'_') : '').filter(Boolean).join(' · ') : label('');
  return result ? 'شرط سنی در روز شروع برنامه: '+result : '';
}
export function scheduleFacts(program) {
  return `${ageText(program) ? `<p class="notice">${e(ageText(program))}</p>` : ''}<dl class="facts schedule-facts">${program.starts_at ? `<div><dt>زمان برگزاری</dt><dd><time datetime="${e(program.starts_at)}">${date(program.starts_at)} · ${eventTime(program.starts_at)}</time></dd></div>` : ''}${program.venue ? `<div><dt>محل برگزاری</dt><dd>${e(program.venue)}</dd></div>` : ''}${program.instructor ? `<div><dt>مربی</dt><dd>${e(program.instructor)}</dd></div>` : ''}${program.schedule ? `<div><dt>برنامه جلسات</dt><dd>${e(program.schedule)}</dd></div>` : ''}${program.registration_enabled!==false && program.capacity_mode!=='segmented' && program.remaining_capacity !== null && program.remaining_capacity !== undefined ? `<div class="capacity-fact"><dt>ظرفیت باقی‌مانده</dt><dd><strong>${fa(program.remaining_capacity)}</strong> نفر</dd></div>` : ''}</dl>`;
}

export function catalogCard(program) {
  const state=registrationAppearance(program).state;
  return `<article class="program-card catalog-card"><a class="catalog-image" href="/programs/${program.id}/" aria-label="${e(program.title)}">${programVisual(program)}</a>${program.is_nearest_upcoming ? '<span class="catalog-nearest">رویداد نزدیک</span>' : ''}<div class="program-card-body"><div class="catalog-card-top"><span class="card-category">${e(program.category || kindLabel(program))}</span><span class="registration-pill registration-${e(state)}">${registrationLabel(program)}</span></div><h3><a href="/programs/${program.id}/">${e(program.title)}</a></h3>${ageText(program) ? `<p class="hint">${e(ageText(program))}</p>` : ''}<div class="catalog-meta">${program.instructor ? `<p>${icon('users')}<span>مربی: ${e(program.instructor)}</span></p>` : ''}${program.schedule ? `<p>${icon('clock')}<span>${e(program.schedule)}</span></p>` : program.starts_at ? `<p>${icon('clock')}<time datetime="${e(program.starts_at)}">${date(program.starts_at)} · ${eventTime(program.starts_at)}</time></p>` : ''}${program.kind!=='class' && program.venue ? `<p>${icon('mosque')}<span>${e(program.venue)}</span></p>` : ''}${program.registration_enabled!==false ? `<p>${icon('users')}<span>${e(capacityText(program))}</span></p>` : ''}</div><div class="card-bottom"><span class="price">${money(program.price)}</span><a class="card-action" href="/programs/${program.id}/">مشاهده جزئیات <span>←</span></a></div></div></article>`;
}

export function eventCard(program, nearest=false) {
  return `<article class="event-card program-card ${nearest ? 'nearest-event' : ''}">${nearest ? '<span class="nearest-event-label">رویداد نزدیک</span>' : ''}<a class="event-picture" href="/programs/${program.id}/" aria-label="${e(program.title)}">${programVisual(program)}</a><div class="event-copy"><h3><a href="/programs/${program.id}/">${e(program.title)}</a></h3><p>${icon('clock')}<time datetime="${e(program.starts_at)}">${date(program.starts_at)} · ${eventTime(program.starts_at)}</time></p>${program.venue ? `<p>${icon('mosque')}${e(program.venue)}</p>` : ''}<p>${e(capacityText(program))} · ${registrationLabel(program)}</p><div class="event-bottom"><span class="price">${money(program.price)}</span><a class="button button-small ${nearest ? '' : 'button-outline'}" href="/programs/${program.id}/">${program.registration_enabled===false ? "مشاهده جزئیات" : "جزئیات و ثبت‌نام"} ←</a></div></div></article>`;
}
