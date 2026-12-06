import secrets

from rest_framework.exceptions import NotAuthenticated, PermissionDenied


def check_registration_access(request, registration):
    if request.user.is_staff:
        return
    from .otp import has_otp_access
    if has_otp_access(request,registration): return
    if not request.user.is_authenticated:
        raise NotAuthenticated('برای مشاهده یا اصلاح، کد پیگیری و موبایل را در صفحه پیگیری با OTP تأیید کنید؛ لینک خصوصی قبلی نیز پشتیبانی می‌شود.')
    raise PermissionDenied('به این ثبت‌نام دسترسی ندارید.')
