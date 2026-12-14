from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone

from registrations.expiration import expire_registration, expiration_reason, remind_payment, reminder_candidate, reminder_reason
from registrations.models import Registration, RegistrationNotification
from registrations.notifications import deliver
from django.db.models import Q
from django.conf import settings
from datetime import timedelta


class Command(BaseCommand):
    help = 'Expire eligible registrations whose payment deadline has passed and retry notifications.'

    def add_arguments(self, parser):
        parser.add_argument('--dry-run', action='store_true',
                            help='Report eligible expirations/reminders without changing registrations, outbox, or SMS state.')

    def handle(self, *args, **options):
        now = timezone.now()
        dry_run = options['dry_run']
        candidates = Registration.objects.filter(status=Registration.Status.AWAITING_PAYMENT,
            review_state__in=['', 'awaiting_receipt'], payment_deadline__isnull=False).values_list('pk', flat=True)
        expired = 0
        would_expire = 0
        reminded = 0
        would_remind = 0
        try:
            for registration_id in candidates.iterator():
                registration = Registration.objects.get(pk=registration_id)
                if dry_run:
                    if reminder_candidate(registration, now=now) and reminder_reason(registration, now=now) == 'eligible':
                        would_remind += 1
                    if expiration_reason(registration, now=now) == 'eligible':
                        would_expire += 1
                else:
                    if reminder_candidate(registration, now=now) and remind_payment(registration_id, now=now):
                        reminded += 1
                    if expire_registration(registration_id, now=now):
                        expired += 1
            if dry_run:
                self.stdout.write(self.style.WARNING(
                    f'dry-run: {would_remind} reminder(s) and {would_expire} expiration(s) would be processed; no data changed.'))
                return
            retry_window=now-timedelta(seconds=settings.REGISTRATION_NOTIFICATION_RETRY_DELAY_SECONDS)
            outbox=RegistrationNotification.objects.filter(status__in=['pending','failed'])\
                .filter(Q(text__contains='http://')|Q(text__contains='https://'))
            eligible=RegistrationNotification.objects.filter(status='pending')
            failed=RegistrationNotification.objects.filter(status='failed',error_code='provider_unavailable',
                attempts__lt=settings.REGISTRATION_NOTIFICATION_MAX_ATTEMPTS)\
                .filter(Q(last_attempt_at__isnull=True)|Q(last_attempt_at__lte=retry_window))
            for row in list(eligible.exclude(pk__in=outbox.values('pk')).order_by('created_at')[:settings.REGISTRATION_NOTIFICATION_RETRY_BATCH_SIZE]):
                deliver(row.pk)
            for row in list(failed.exclude(pk__in=outbox.values('pk')).order_by('created_at')[:settings.REGISTRATION_NOTIFICATION_RETRY_BATCH_SIZE]):
                deliver(row.pk,retry=True)
        except Exception as exc:
            raise CommandError(f'پاک‌سازی ثبت‌نام‌های منقضی انجام نشد: {exc}') from exc
        self.stdout.write(self.style.SUCCESS(f'{reminded} یادآوری ارسال و {expired} ثبت‌نام منقضی و ظرفیت آزاد شد.'))
