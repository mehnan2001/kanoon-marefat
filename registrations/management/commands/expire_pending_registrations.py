from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone

from registrations.expiration import expire_registration
from registrations.models import Registration


class Command(BaseCommand):
    help = 'Expire two-step registrations whose initial approval or payment deadline has passed.'

    def handle(self, *args, **options):
        now = timezone.now()
        candidates = Registration.objects.filter(
            status=Registration.Status.AWAITING_PAYMENT,
            review_state__in=['awaiting_initial_approval', 'awaiting_receipt'],
        ).values_list('pk', flat=True)
        expired = 0
        try:
            for registration_id in candidates.iterator():
                if expire_registration(registration_id, now=now):
                    expired += 1
        except Exception as exc:
            raise CommandError(f'پاک‌سازی ثبت‌نام‌های منقضی انجام نشد: {exc}') from exc
        self.stdout.write(self.style.SUCCESS(f'{expired} ثبت‌نام منقضی و ظرفیت آزاد شد.'))
