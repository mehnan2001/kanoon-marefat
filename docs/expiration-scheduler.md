# اجرای دوره‌ای انقضای ثبت‌نام

اجرای دستی از ریشهٔ پروژه:

```powershell
.\.venv\Scripts\python.exe manage.py expire_pending_registrations
```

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
