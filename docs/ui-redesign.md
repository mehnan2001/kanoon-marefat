# بازطراحی رابط کانون معرفت

مرجع طراحی: `design/kanon-home-reference.png`

## بررسی ساختار موجود

- تنظیمات Django در `config/settings/` و مسیرهای API در `config/api_urls.py` قرار دارند.
- حساب‌ها: `accounts`؛ ورود Token و Session و ثبت‌نام موجود حفظ شده‌اند.
- خبرها: `news.Article` و تصاویر خبر؛ فرم اختصاصی مدیریت و TinyMCE موجود است.
- کلاس و اردو: `programs.Program` و فرم‌های دلخواه `FormField`.
- ثبت‌نام و فایل خصوصی: `registrations`؛ پرداخت کارت‌به‌کارت و بررسی رسید: `payments`.
- گالری مستقل: `sitecontent.GalleryImage` با وضعیت انتشار و ترتیب تصاویر.
- پنل اختصاصی موجود در `/admin/` و Django admin در `/django-admin/` است.
- رابط عمومی از قالب Django و ماژول‌های JavaScript استفاده می‌کند؛ React اضافه نشده است.
- فایل‌های عمومی در `frontend/static/frontend/`، رسانه‌های عمومی در `media/` و فایل‌های خصوصی در `private_media/` هستند.

## تغییرهای این مرحله

1. رنگ‌ها و اجزای مشترک در theme یکپارچه شده‌اند: سرمه‌ای سبز، سبز تیره، کرم و طلایی؛ Vazirmatn محلی، فوکوس صفحه‌کلید و reduced-motion.
2. قالب مشترک `base.html` شامل هدر، فوتر، متادیتا و preload تصویر اصلی است. صفحه عمومی موجود از آن ارث می‌برد.
3. صفحه اصلی: Hero مسجد، اوقات شرعی، چهار دسترسی سریع، حداکثر دو خبر منتشرشده، وضعیت رویدادهای آینده، چهار تصویر منتشرشده و معرفی کوتاه کانون.
4. اوقات شرعی: ساعت‌های دارای ISO datetime و منطقه Asia/Tehran، انتخاب نزدیک‌ترین وقت آینده، شمارش معکوس، تغییر روز ایران، نمایش خطا و تلاش مجدد. تایمر هنگام تغییر صفحه متوقف می‌شود.
5. کتابخانه praytimes 2.3.2 در سازنده متغیر method را بازنویسی می‌کند. پارامترهای تهران صریح تنظیم شده‌اند؛ mutable state آن جدا شده و محاسبه با lock اجرا می‌شود.
6. مسیر مستقیم `/gallery/` اصلاح شده است؛ صفحه‌بندی و نمایش تصویر در اندازه اصلی دارد. عنوان و توضیح تصاویر escape می‌شوند.
7. اطلاعات تماس از `templates/_base.html` بازیابی شده: اصفهان، خیابان قائمیه، کوچه ۱۲۷، مسجدالمهدی (عج)، ۰۹۱۳۳۸۹۹۸۶۵. شبکه اجتماعی تأییدشده‌ای پیدا نشد.

پارامترهای محاسباتی: https://praytimes.org/docs/methods

## محدودیت داده‌های برنامه‌ها

مدل Program تاریخ/ساعت **برگزاری** و محل برگزاری ندارد؛ `registration_starts_at` و `registration_ends_at` فقط مهلت ثبت‌نام هستند. به همین دلیل رویداد آینده یا نشان نزدیک‌ترین رویداد از این دو فیلد ساخته نشده است. بخش پیش‌رو وضعیت خالی دارد و لینک واقعی برنامه‌ها را ارائه می‌دهد.

برای فعال‌کردن این بخش در مرحله بعد، ساختار پیشنهادی افزودن `starts_at` (DateTimeField با null/blank) و `venue` (CharField اختیاری) است؛ سپس فیلتر `starts_at > now` و مرتب‌سازی صعودی انجام می‌شود. در این مرحله هیچ تغییری در مدل‌ها یا migration انجام نشده است.

درباره ما و تماس با ما به بخش‌های واقعی صفحه متصل‌اند؛ صفحه و لینک ساختگی اضافه نشده است. انتشار عکس‌های واقعی از طریق گالری موجود انجام می‌شود؛ داده نمایشی وارد دیتابیس اصلی نشده است.

## فایل‌های تغییرکرده در این مرحله

- `frontend/templates/frontend/base.html` (جدید)
- `frontend/templates/frontend/index.html`
- `frontend/static/frontend/reference-theme.css`
- `frontend/static/frontend/app.js`
- `frontend/static/frontend/pages/home.js` (جدید)
- `frontend/static/frontend/pages/catalog.js`
- `frontend/static/frontend/ui.js`
- `frontend/urls.py`
- `sitecontent/prayer.py`
- `sitecontent/prayer_views.py`
- `sitecontent/tests.py` (جدید)
- `frontend/tests/test_browser.py`
- `frontend/tests/test_views.py`
- `docs/ui-redesign.md` (این گزارش)

## اجرا و بررسی

```powershell
.venv\Scripts\python.exe manage.py runserver
```

این مرحله migration جدید ندارد. برای تست کامل، با Edge نصب‌شده و وابستگی‌های توسعه موجود:

```powershell
$env:RUN_BROWSER_TESTS='1'
.venv\Scripts\python.exe manage.py check
.venv\Scripts\python.exe manage.py test
```

تست‌های مرورگر، ثبت‌نام مهمان و کاربر، ورود و خروج، رسید، تأیید/رد پرداخت و پنل فعلی را پوشش می‌دهند. تست جدید، دو خبر و چهار تصویر، گالری پس از reload، عدم نمایش پیش‌نویس، منطقه زمانی America/Los_Angeles، عبور از نیمه‌شب تهران، خطای دریافت اوقات شرعی و نبود overflow در عرض‌های ۳۲۰، ۳۹۰، ۷۶۸، ۱۰۲۴ و ۱۴۴۰ را بررسی می‌کند.

تصاویر خروجی در `test-artifacts/reference-home-filled-desktop.png` و `test-artifacts/reference-home-filled-mobile.png` هستند. این دو تصویر از دیتابیس موقت تست و عکس نمادین موجود گرفته شده‌اند؛ محتوای واقعی سایت نیستند.
