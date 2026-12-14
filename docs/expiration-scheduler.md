# اجرای دوره‌ای انقضای ثبت‌نام

اجرای دستی از ریشهٔ پروژه:

```powershell
.\.venv\Scripts\python.exe manage.py expire_pending_registrations
```

## متغیرهای محیطی Scheduler

برای اجرای Production با `manage.py`، این متغیرها ضروری‌اند:

- `DJANGO_ENV=production`؛ باعث بارگذاری `config.settings.production` می‌شود.
- `DJANGO_SECRET_KEY`؛ در `production.py` اجباری است.
- `DJANGO_ALLOWED_HOSTS`؛ در `production.py` اجباری است.
- `DATABASE_URL`؛ برای اتصال قطعی به PostgreSQL 17 Production ضروری است. بدون آن، تنظیمات پایه به SQLite محلی fallback می‌کند و Scheduler نباید اجرا شود.

برای رفتار واقعی این Command، این متغیرها باید با Web Deployment یکسان باشند: `REGISTRATION_PAYMENT_DEADLINE_HOURS` (پیش‌فرض ۲۴)، `REGISTRATION_PAYMENT_REMINDER_HOURS` (۶)، `REGISTRATION_NOTIFICATION_MAX_ATTEMPTS` (۳)، `REGISTRATION_NOTIFICATION_RETRY_DELAY_SECONDS` (۳۰۰)، `REGISTRATION_NOTIFICATION_RETRY_BATCH_SIZE` (۱۰۰) و `PUBLIC_BASE_URL`. متغیرهای `OTP_PROVIDER`, `KAVENEGAR_API_KEY`, `KAVENEGAR_SENDER`, `KAVENEGAR_TIMEOUT` فقط در صورت پردازش Outbox قابل ارسال لازم‌اند و باید از همان Secret store Production بیایند.

متغیرهای Bale برای خود مسیر انقضا لازم نیستند و این Command هیچ فراخوانی Bale انجام نمی‌دهد؛ مقدار test نباید در محیط Production فعال باشد. `DJANGO_DEBUG` نیز باید `false` باشد.

## رفتار اولین اجرا و Dry-run

اولین اجرا فقط Registrationهای `status=awaiting_payment`، `review_state` خالی یا `awaiting_receipt` و دارای `payment_deadline` را candidate می‌کند؛ `awaiting_initial_approval` انتخاب نمی‌شود. سرویس انقضا در صورت وجود Payment موفق، رسید واقعی کارت، پرداخت online یا transaction/inquiry بله در حال بررسی، انقضا را انجام نمی‌دهد. Payment موفق حتی در داده تاریخی ناسازگار نیز مانع انقضا است.

پیش از اولین اجرای واقعی، روی همان image و همان `DATABASE_URL` اجرا شود:

```bash
python manage.py expire_pending_registrations --dry-run
```

Dry-run هیچ Registration، Payment، Notification یا SMS را تغییر نمی‌دهد. پس از تطبیق خروجی با گزارش Read-only، اجرای اصلی:

```bash
python manage.py expire_pending_registrations
```

این Command هیچ `migrate` یا `makemigrations` را فراخوانی نمی‌کند؛ migration نباید داخل CronJob انجام شود.

## محدودیت پنج‌دقیقه‌ای

`*/5 * * * *` برای deadline و reminder مناسب است، اما انقضا ممکن است تا حدود پنج دقیقه، زمان صف، DB lock و retry تأخیر داشته باشد. اگر اجرای قبلی بیشتر از پنج دقیقه طول بکشد، بدون `concurrencyPolicy: Forbid` احتمال overlap وجود دارد. آخرین اجرای موفق، duration، exit code، شکست‌ها و overlap باید در گردو پایش شوند. Job مستقل `masjed-almahdi-scheduler` باید همان commit/image و env اتصال Web Deployment را داشته باشد.

این command هم‌زمان ثبت‌نام‌های منقضی را تعیین تکلیف می‌کند و یادآوری پرداخت را در بازهٔ تنظیم‌شده ایجاد می‌کند. در توسعه، اجرای هر ۵ دقیقه کافی است. در Production همین command را با cron یا زمان‌بند سرویس میزبان، هر ۵ دقیقه اجرا کنید؛ Celery یا سرویس جدید لازم نیست. command از تنظیمات فعال Django و دیتابیس همان محیط استفاده می‌کند و اجرای تکراری/هم‌زمان آن بی‌خطر است.

تنظیمات پیش‌فرض در `config/settings/base.py`:

- `REGISTRATION_PAYMENT_DEADLINE_HOURS=24`
- `REGISTRATION_PAYMENT_REMINDER_HOURS=6`
- `REGISTRATION_NOTIFICATION_MAX_ATTEMPTS=3`
- `REGISTRATION_NOTIFICATION_RETRY_DELAY_SECONDS=300`
- `REGISTRATION_NOTIFICATION_RETRY_BATCH_SIZE=100`

دستور نهایی، هم‌زمان مهلت‌ها، یادآوری‌ها، انقضا، آزادسازی ظرفیت و تعداد محدودی Outbox واجد شرایط را پردازش می‌کند. پیامک‌های دارای URL تاریخی، خطای دائمی یا وضعیت نامشخص پذیرش کاوه‌نگار به‌صورت خودکار Retry نمی‌شوند.

روی گردو، زمان‌بندی باید خارج از Gunicorn و با همان محیط مجازی/تنظیمات Production اجرا شود؛ نمونهٔ cron:

```cron
*/5 * * * * cd /path/to/project && /path/to/project/.venv/bin/python manage.py expire_pending_registrations >> /var/log/kanoon-expiration.log 2>&1
```

در Kubernetes، CronJob باید همان Image و همان `envFrom` (ConfigMap و Secret) Deployment جنگو را استفاده کند و `concurrencyPolicy: Forbid` داشته باشد. پس از هر Deploy، tag Image CronJob نیز باید به همان نسخهٔ Deployment به‌روزرسانی شود. لاگ اجرای دستور از طریق `kubectl logs job/<job-name>` یا لاگ‌های متمرکز محیط قابل مشاهده است؛ نام Namespace، Deployment و Secret واقعی گردو در این پروژه مشخص نشده و فرض نمی‌شود.

نمونهٔ عمومی CronJob:

```yaml
apiVersion: batch/v1
kind: CronJob
metadata:
  name: django-registration-expiration
spec:
  schedule: "*/5 * * * *"
  timeZone: Asia/Tehran
  concurrencyPolicy: Forbid
  jobTemplate:
    spec:
      backoffLimit: 2
      template:
        spec:
          restartPolicy: OnFailure
          containers:
            - name: django
              image: registry.example.com/mosque-django:<same-deployment-tag>
              command: ["python", "manage.py", "expire_pending_registrations"]
              envFrom:
                - configMapRef: {name: <same-django-configmap>}
                - secretRef: {name: <same-django-secret>}
```
