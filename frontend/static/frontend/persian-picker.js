import {fromPersianDate, toPersianDate, displayDateTime} from './persian-date.js';

const months=['فروردین','اردیبهشت','خرداد','تیر','مرداد','شهریور','مهر','آبان','آذر','دی','بهمن','اسفند'];
const fa=n=>String(n).replace(/\d/g,d=>'۰۱۲۳۴۵۶۷۸۹'[d]);
const pad=n=>String(n).padStart(2,'0');
let active=null;
function open(input){
  if(active || input.disabled)return;
  const dateTime=input.dataset.persianPicker==='datetime';
  const current=input.value || displayDateTime(new Date().toISOString());
  let [year,month]=current.split(' ')[0].split('/').map(Number);
  if(!year || !month){[year,month]=toPersianDate(new Date().toISOString().slice(0,10)).split('/').map(Number);}
  let selected=input.value.split(' ')[0];
  const dialog=document.createElement('dialog');dialog.className='persian-picker';dialog.dir='rtl';
  dialog.setAttribute('aria-label','انتخاب تاریخ شمسی');
  dialog.innerHTML=`<header><strong>انتخاب تاریخ شمسی</strong><button type="button" data-close aria-label="بستن تقویم">×</button></header><div class="picker-navigation"><button type="button" data-prev aria-label="ماه قبل">‹</button><select aria-label="ماه"></select><select aria-label="سال"></select><button type="button" data-next aria-label="ماه بعد">›</button></div><div class="picker-week">${['ش','ی','د','س','چ','پ','ج'].map(d=>`<span>${d}</span>`).join('')}</div><div class="picker-days"></div>${dateTime?'<div class="picker-time"><span>ساعت ایران</span><select aria-label="ساعت"></select><span>:</span><select aria-label="دقیقه"></select></div>':''}<footer><button type="button" data-clear>پاک کردن</button><button type="button" data-apply>تأیید تاریخ</button></footer>`;
  const monthSelect=dialog.querySelector('[aria-label="ماه"]'),yearSelect=dialog.querySelector('[aria-label="سال"]');
  months.forEach((label,i)=>monthSelect.add(new Option(label,i+1)));
  for(let y=1100;y<=1699;y++)yearSelect.add(new Option(fa(y),y));
  if(dateTime){const time=current.split(' ')[1]?.split(':') || ['00','00'];['ساعت','دقیقه'].forEach((label,i)=>{const select=dialog.querySelector(`[aria-label="${label}"]`);for(let n=0;n<(i?60:24);n++)select.add(new Option(fa(pad(n)),pad(n)));select.value=time[i];});}
  function draw(){
    yearSelect.value=year;monthSelect.value=month;
    const days=dialog.querySelector('.picker-days');days.replaceChildren();
    const iso=fromPersianDate(`${year}/${month}/1`);
    const offset=(new Date(`${iso}T12:00:00Z`).getUTCDay()+1)%7;
    for(let i=0;i<offset;i++)days.append(document.createElement('span'));
    for(let day=1;day<=31;day++){
      const value=`${year}/${pad(month)}/${pad(day)}`;if(!fromPersianDate(value))break;
      const button=document.createElement('button');button.type='button';button.textContent=fa(day);button.dataset.date=value;button.setAttribute('aria-label',`${fa(day)} ${months[month-1]} ${fa(year)}`);button.setAttribute('aria-pressed',String(selected===value));
      button.onclick=()=>{selected=value;draw();dialog.querySelector(`[data-date="${value}"]`).focus();};days.append(button);
    }
    dialog.querySelector('[data-apply]').disabled=!selected;
    dialog.querySelector('[data-prev]').disabled=year===1100&&month===1;
    dialog.querySelector('[data-next]').disabled=year===1699&&month===12;
  }
  const close=()=>dialog.close();
  dialog.addEventListener('close',()=>{dialog.remove();active=null;if(input.isConnected)input.focus();});
  dialog.querySelector('[data-close]').onclick=close;
  dialog.querySelector('[data-prev]').onclick=()=>{if(--month<1){month=12;year--;}draw();};
  dialog.querySelector('[data-next]').onclick=()=>{if(++month>12){month=1;year++;}draw();};
  monthSelect.onchange=()=>{month=+monthSelect.value;draw();};yearSelect.onchange=()=>{year=+yearSelect.value;draw();};
  function commit(value){input.value=value;input.setCustomValidity('');input.dispatchEvent(new Event('input',{bubbles:true}));input.dispatchEvent(new Event('change',{bubbles:true}));close();}
  dialog.querySelector('[data-clear]').onclick=()=>commit('');
  dialog.querySelector('[data-apply]').onclick=()=>commit(selected+(dateTime?` ${dialog.querySelector('[aria-label="ساعت"]').value}:${dialog.querySelector('[aria-label="دقیقه"]').value}`:''));
  document.body.append(dialog);active=dialog;draw();dialog.showModal();monthSelect.focus();
}
export function initialize(root){
  const inputs=[...(root.matches?.('[data-persian-picker]')?[root]:[]),...root.querySelectorAll('[data-persian-picker]')];
  for(const input of inputs){if(input.dataset.pickerReady)continue;input.dataset.pickerReady='true';input.readOnly=true;input.inputMode='none';input.setAttribute('aria-haspopup','dialog');input.onclick=()=>open(input);input.addEventListener('keydown',event=>{if(['Enter',' ','ArrowDown'].includes(event.key)){event.preventDefault();open(input);}});}
}
function start(){
  initialize(document);
  new MutationObserver(records=>{for(const record of records)for(const node of record.addedNodes)if(node.nodeType===1)initialize(node);}).observe(document.body,{childList:true,subtree:true});
}
if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',start,{once:true});else start();
