import time
import logging

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from payments.bale import api_call, handle_update


logger = logging.getLogger(__name__)


class Command(BaseCommand):
    help = 'Receive Bale bot updates using local-development long polling.'

    def add_arguments(self, parser):
        parser.add_argument('--timeout', type=int, default=30, help='Bale long-poll timeout in seconds (0-50).')
        parser.add_argument('--limit', type=int, default=100, help='Maximum updates per request (1-100).')
        parser.add_argument('--retry-delay', type=float, default=2.0, help='Delay after a network/API error.')
        parser.add_argument('--once', action='store_true', help='Fetch one batch and exit; useful for tests.')

    def handle(self, *args, **options):
        if settings.DJANGO_ENV != 'development' or not settings.DEBUG:
            raise CommandError('bale_polling is available only in local development.')
        if not settings.BALE_BOT_TOKEN:
            raise CommandError('BALE_BOT_TOKEN is not configured.')
        timeout = max(0, min(options['timeout'], 50))
        limit = max(1, min(options['limit'], 100))
        retry_delay = max(0.1, options['retry_delay'])
        self._ensure_no_webhook()
        offset = None
        self.stdout.write('Bale polling started. Press Ctrl+C to stop.')
        try:
            while True:
                try:
                    payload = {'limit': limit, 'timeout': timeout}
                    if offset is not None:
                        payload['offset'] = offset
                    updates = api_call('getUpdates', payload) or []
                    for update in updates:
                        handle_update(update)
                        update_id = update.get('update_id')
                        if isinstance(update_id, int):
                            offset = update_id + 1
                    if options['once']:
                        return
                except KeyboardInterrupt:
                    raise
                except Exception as exc:
                    logger.warning('Bale polling request failed: %s', type(exc).__name__)
                    if options['once']:
                        raise CommandError('Bale polling request failed.') from exc
                    time.sleep(retry_delay)
        except KeyboardInterrupt:
            self.stdout.write('\nBale polling stopped.')

    def _ensure_no_webhook(self):
        try:
            info = api_call('getWebhookInfo', {}) or {}
        except Exception as exc:
            raise CommandError('Could not inspect Bale webhook state; polling was not started.') from exc
        if info.get('url'):
            raise CommandError('A Bale webhook is configured; polling will not delete or override it.')
