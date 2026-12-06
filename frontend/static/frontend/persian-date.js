// Convert at the UI boundary; the API continues to receive ISO Gregorian dates.
const calendar=new Intl.DateTimeFormat('en-US-u-ca-persian-nu-latn',{timeZone:'UTC',year:'numeric',month:'2-digit',day:'2-digit'});
const tehran=new Intl.DateTimeFormat('en-US-u-ca-gregory-nu-latn',{timeZone:'Asia/Tehran',year:'numeric',month:'2-digit',day:'2-digit',hour:'2-digit',minute:'2-digit',hourCycle:'h23'});
const normalize=value=>String(value).replace(/[۰-۹٠-٩]/g,c=>'۰۱۲۳۴۵۶۷۸۹'.includes(c)?'۰۱۲۳۴۵۶۷۸۹'.indexOf(c):'٠١٢٣٤٥٦٧٨٩'.indexOf(c));
function parts(format,date){return Object.fromEntries(format.formatToParts(date).filter(p=>p.type!=='literal').map(p=>[p.type,p.value]));}
const pad=value=>String(value).padStart(2,'0');
export function toPersianDate(iso){
  if(!iso)return '';
  const match=String(iso).match(/^(\d{4})-(\d{2})-(\d{2})$/);if(!match)return '';
  const date=new Date(`${iso}T12:00:00Z`);if(!Number.isFinite(date.getTime())||date.toISOString().slice(0,10)!==iso)return '';
  const p=parts(calendar,date);return `${p.year}/${pad(p.month)}/${pad(p.day)}`;
}
export function fromPersianDate(value){
  const m=normalize(value).trim().match(/^(\d{4})[/-](\d{1,2})[/-](\d{1,2})$/);if(!m)return null;
  const year=+m[1],month=+m[2],day=+m[3];if(year<1100||year>1699||month<1||month>12||day<1||day>31)return null;
  const target=year*10000+month*100+day;
  let lo=Math.floor(Date.UTC(year+620,0,1)/86400000),hi=Math.floor(Date.UTC(year+623,0,1)/86400000);
  while(lo<=hi){const mid=Math.floor((lo+hi)/2),d=new Date(mid*86400000+43200000),p=parts(calendar,d),current=+p.year*10000+(+p.month)*100+(+p.day);if(current===target)return d.toISOString().slice(0,10);if(current<target)lo=mid+1;else hi=mid-1;}
  return null;
}
export function displayDateTime(value){
  if(!value)return '';const date=new Date(value);if(!Number.isFinite(date.getTime()))return '';
  const p=parts(tehran,date),iso=`${p.year}-${p.month}-${p.day}`;return `${toPersianDate(iso)} ${p.hour}:${p.minute}`;
}
export function parseDateTime(value){
  if(!value)return null;
  const match=normalize(value).trim().match(/^(\d{4}[/-]\d{1,2}[/-]\d{1,2})\s+(\d{1,2}):(\d{2})$/);
  if(!match)throw new Error('تاریخ و ساعت شمسی معتبر مانند ۱۴۰۵/۰۱/۱۵ ۱۴:۳۰ وارد کنید.');
  const iso=fromPersianDate(match[1]),hour=+match[2],minute=+match[3];
  if(!iso||hour>23||minute>59)throw new Error('تاریخ و ساعت شمسی معتبر وارد کنید.');
  const target=Date.parse(`${iso}T${pad(hour)}:${pad(minute)}:00Z`);let instant=target;
  for(let i=0;i<3;i++){const p=parts(tehran,new Date(instant));const local=Date.parse(`${p.year}-${p.month}-${p.day}T${p.hour}:${p.minute}:00Z`);instant+=target-local;}
  const p=parts(tehran,new Date(instant));if(`${p.year}-${p.month}-${p.day} ${p.hour}:${p.minute}`!==`${iso} ${pad(hour)}:${pad(minute)}`)throw new Error('این ساعت در تاریخ انتخاب‌شده معتبر نیست.');
  return new Date(instant).toISOString();
}
