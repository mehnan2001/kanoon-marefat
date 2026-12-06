# قرارداد API نسخهٔ اول

پیشوند همهٔ مسیرهای جدول: `/api/v1/`. فهرست‌ها صفحه‌بندی می‌شوند:
`count`، `next`، `previous` و `results`. جستجوی خبر و برنامه با `?search=...`
و فیلتر برنامه با `?kind=class` یا `?kind=camp` انجام می‌شود.

## احراز هویت و دسترسی

ورود و عضویت، توکن DRF برمی‌گردانند. درخواست‌های بعدی:

```http
Authorization: Token <token>
```

ادمین و مرورگر API از Session هم پشتیبانی می‌کنند؛ درخواست‌های نوشتنی Session
باید CSRF معتبر داشته باشند. APIهای مدیریتی نیازمند `is_staff=True` هستند.
برای ساخت حساب اصلی از `createsuperuser` استفاده کنید.

برای دسترسی مهمان به یک ثبت‌نام، پرداخت‌های آن و دریافت فایل خصوصی:

```http
X-Registration-Token: <tracking_token>
```

این توکن محرمانه است و مثل رمز دسترسی به همان ثبت‌نام عمل می‌کند؛ آن را در URL
نگذارید. مالک واردشده و مدیر نیازی به این هدر ندارند. پاسخ‌های خصوصی `no-store` هستند.

| مسیر | روش | کاربرد |
| --- | --- | --- |
| `management/overview/` | GET | آمار واقعی داشبورد، روند هفت‌روزه و موارد اخیر؛ فقط مدیر |
| `auth/signup/` | POST | عضویت؛ username، password، email |
| `auth/login/` | POST | ورود؛ username، password |
| `auth/logout/` | POST | ابطال توکن و خروج |
| `auth/me/` | GET، PATCH | پروفایل حساب جاری |
| `news/` | GET، POST | خبرهای عمومی؛ ایجاد فقط مدیر |
| `news/{id}/` | GET، PUT، PATCH، DELETE | جزئیات؛ تغییر فقط مدیر |
| `news-images/` | GET، POST | مدیریت تصاویر خبر فقط مدیر |
| `news-images/{id}/` | GET، PUT، PATCH، DELETE | مدیریت یک تصویر فقط مدیر |
| `news-inline-images/` | POST | آپلود عکس درون متن، فیلد image، فقط مدیر |
| `programs/` | GET، POST | برنامه‌های عمومی؛ ایجاد فقط مدیر |
| `programs/{id}/` | GET، PUT، PATCH، DELETE | جزئیات؛ تغییر فقط مدیر |
| `programs/{id}/form-fields/` | PUT | جایگزینی تعریف فرم، فقط مدیر |
| `registrations/` | POST | ثبت‌نام مهمان یا کاربر، طبق تنظیم برنامه |
| `registrations/` | GET | ثبت‌نام‌های خود کاربر؛ مدیر همه را می‌بیند |
| `registrations/{uuid}/` | GET | اطلاعات خصوصی ثبت‌نام |
| `registrations/track/` | POST | پیگیری با tracking_token در بدنه |
| `registrations/{uuid}/cancel/` | POST | لغو ثبت‌نام توسط مدیر |
| `registrations/{uuid}/attachments/{id}/` | GET | دریافت فایل با کنترل دسترسی |
| `payment-settings/` | GET | اطلاعات کارت مقصد فعال و روش‌های فعال |
| `payment-settings/` | PUT | تنظیم کارت مقصد توسط مدیر |
| `payments/` | GET | پرداخت‌های خود کاربر؛ مدیر همه را می‌بیند |
| `payments/{id}/` | GET | اطلاعات خصوصی یک پرداخت |
| `payments/card-receipts/` | POST | ارسال رسید کارت‌به‌کارت |
| `payments/{id}/receipt/` | GET | دریافت خصوصی رسید |
| `payments/{id}/review/` | POST | تأیید یا رد رسید توسط مدیر |
| `payments/online-start/` | POST | شروع درگاه؛ فعلاً غیرفعال |
| `payments/{id}/online-verify/` | POST | استعلام سمت سرور، پس از اتصال درگاه |

## نمونهٔ تعریف برنامه و فرم

مدیر ابتدا به `programs/` ارسال می‌کند:

```json
{
  "title": "اردوی علمی",
  "kind": "camp",
  "description": "شرح برنامه",
  "status": "published",
  "registration_open": true,
  "login_required": false,
  "price": "250000",
  "capacity": 30
}
```

سپس با شناسهٔ برنامه، `PUT programs/{id}/form-fields/`:

```json
[
  {"key": "age", "label": "سن", "kind": "integer", "required": true, "position": 0},
  {"key": "diet", "label": "نوع غذا", "kind": "select", "choices": ["عادی", "گیاهی"], "position": 1},
  {"key": "consent", "label": "رضایت‌نامه", "kind": "file", "required": false, "position": 2}
]
```

این عملیات تمام تعریف فرم را جایگزین می‌کند؛ آرایهٔ خالی تمام فیلدهای اختصاصی
را حذف می‌کند. تعریف فرم در پاسخ `GET programs/{id}/` داخل `fields` موجود است.
پاسخ‌ها و تعریف ذخیره‌شدهٔ ثبت‌نام‌های قبلی با این کار تغییر نمی‌کنند.

پاسخ خصوصی ثبت‌نام شامل آرایهٔ `payments` هم هست تا وضعیت رسیدها و توضیح بررسی
در پیگیری مهمان نمایش داده شود. برای فهرست ثبت‌نام‌های خود حساب، حتی اگر مدیر است،
از `GET registrations/?mine=1` استفاده کنید.

فهرست خبرها و برنامه‌ها از فیلتر `status`، فهرست ثبت‌نام‌ها از `status` و `program`،
و فهرست پرداخت‌ها از `status` و `method` پشتیبانی می‌کنند. `search` برای نام، شماره تماس،
عنوان برنامه و پیگیری بانکی در فهرست مرتبط فعال است. فیلترها دسترسی کاربر را
گسترش نمی‌دهند؛ کاربر عادی همواره فقط ثبت‌نام‌ها و پرداخت‌های خود را می‌بیند.

## ثبت‌نام JSON

`POST registrations/`:

```json
{
  "program": 1,
  "full_name": "نام ثبت‌نام‌کننده",
  "phone": "09123456789",
  "email": "parent@example.com",
  "answers": {"age": 12, "diet": "عادی"}
}
```

شمارهٔ `program` را با شناسهٔ واقعی جایگزین کنید. پاسخ `201` شامل `id` از نوع UUID،
`tracking_token`، `amount` و `status` است. مبلغ و وضعیت ورودی کاربر قابل تنظیم نیستند.
تاریخ فیلد سفارشی به شکل میلادی `YYYY-MM-DD`، عدد صحیح از نوع JSON integer،
بله/خیر از نوع JSON boolean و چندگزینه‌ای آرایه‌ای از رشته‌های مجاز است.
مقدار `false` برای فیلد بله/خیر اجباری معتبر است؛ اجباری‌بودن یعنی پاسخ لازم است.
مقدار فیلد اعشاری می‌تواند رشتهٔ عددی باشد و حداکثر ۶ رقم اعشار دارد.

## ثبت‌نام با فایل

نوع درخواست `multipart/form-data` است. `answers` یک رشتهٔ JSON است؛ فایل‌ها
با نام `file_<key>` ارسال می‌شوند. نمونه با curl (از مسیر فایل واقعی استفاده کنید):

```bash
curl -X POST http://127.0.0.1:8000/api/v1/registrations/ \
  -F 'program=1' \
  -F 'full_name=Sample Student' \
  -F 'phone=09123456789' \
  -F 'answers={"age":12,"diet":"عادی"}' \
  -F 'file_consent=@/path/to/consent.pdf'
```

برای فیلد فایل در `answers` چیزی نفرستید. فرمت‌های مجاز JPG، PNG، WEBP و PDF
با سقف ۵ مگابایت برای هر فایل‌اند. نام فایل و URL دریافت خصوصی در `attachments`
پاسخ ارائه می‌شوند؛ هنگام دریافت هم احراز هویت یا هدر پیگیری لازم است.

## کارت‌به‌کارت

ابتدا `GET payment-settings/` را دریافت کنید و بعد از واریز، رسید را با multipart
به `payments/card-receipts/` بفرستید:

```text
registration: <registration UUID>
receipt: <image or PDF file>
reference: <optional bank tracking number>
paid_at: <optional ISO datetime>
```

مهمان باید هدر `X-Registration-Token` را بفرستد. مبلغ از ثبت‌نام خوانده می‌شود.
برای هر ثبت‌نام فقط یک پرداخت در انتظار بررسی مجاز است. اگر رد شد، رسید جدید
ارسال کنید. برای مشاهدهٔ وضعیت پرداخت، `GET payments/{id}/` را با همان دسترسی بگیرید.

مدیر با `POST payments/{id}/review/` بررسی می‌کند:

```json
{"approve": true, "note": "واریز با گردش حساب تطبیق داده شد"}
```

با `approve: false` رسید رد می‌شود؛ ثبت‌نام تا تأیید یک رسید معتبر در انتظار پرداخت
می‌ماند. `review` پرداخت آنلاین را تأیید نمی‌کند؛ آن روش فقط با استعلام درگاه تأیید می‌شود.

## وضعیت‌ها و خطاها

- ثبت‌نام: `awaiting_payment`، `confirmed`، `cancelled`.
- پرداخت: `pending`، `approved`، `rejected`.
- خبر: `draft`، `published`؛ زمان انتشار آینده هنوز عمومی نیست.
- برنامه: `draft`، `published`، `archived`.
- خطای داده و شرایط ثبت‌نام: `400`؛ نیاز به ورود: `401`؛ نداشتن دسترسی: `403`؛
  مورد ناموجود یا محتوای منتشرنشده: `404`؛ محدودیت درخواست: `429`؛ درگاه غیرفعال: `503`.

محدودیت پیش‌فرض مهمان ۱۲۰ درخواست در ساعت، کاربر ۲۰۰۰ درخواست در ساعت و ورود/عضویت
۱۰ درخواست در دقیقه است. در محیط چندپردازه کش مشترک برای هماهنگی محدودیت‌ها تنظیم شود.
