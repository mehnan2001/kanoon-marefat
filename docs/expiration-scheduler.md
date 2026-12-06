# اجرای دوره‌ای انقضای ثبت‌نام

اجرای دستی از ریشهٔ پروژه:

```powershell
.\.venv\Scripts\python.exe manage.py expire_pending_registrations
```

در توسعه، اجرای هر ۵ دقیقه کافی است. در Production همین command را با cron یا زمان‌بند سرویس میزبان، هر ۵ دقیقه اجرا کنید؛ Celery یا سرویس جدید لازم نیست. command از تنظیمات فعال Django و دیتابیس همان محیط استفاده می‌کند و اجرای تکراری/هم‌زمان آن بی‌خطر است.
