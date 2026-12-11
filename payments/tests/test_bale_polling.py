from unittest.mock import patch

from django.core.management import call_command, CommandError
from django.test import SimpleTestCase, override_settings


class BalePollingCommandTests(SimpleTestCase):
    @override_settings(DJANGO_ENV='development', DEBUG=True, BALE_BOT_TOKEN='test-token')
    @patch('payments.management.commands.bale_polling.handle_update')
    @patch('payments.management.commands.bale_polling.api_call')
    def test_get_updates_uses_offset_and_dispatches_updates(self, api_call, handle_update):
        api_call.side_effect = [
            {'url': ''},
            [{'update_id': 10, 'message': {'text': '/start'}}],
        ]
        call_command('bale_polling', once=True, timeout=12, limit=7)
        self.assertEqual(api_call.call_args_list[0].args, ('getWebhookInfo', {}))
        self.assertEqual(api_call.call_args_list[1].args[0], 'getUpdates')
        self.assertEqual(api_call.call_args_list[1].args[1], {'limit': 7, 'timeout': 12})
        handle_update.assert_called_once_with({'update_id': 10, 'message': {'text': '/start'}})

    @override_settings(DJANGO_ENV='development', DEBUG=True, BALE_BOT_TOKEN='test-token')
    @patch('payments.management.commands.bale_polling.api_call')
    def test_existing_webhook_is_never_deleted_or_overridden(self, api_call):
        api_call.return_value = {'url': 'https://example.test/webhook'}
        with self.assertRaises(CommandError):
            call_command('bale_polling', once=True)
        self.assertEqual(api_call.call_count, 1)
        self.assertEqual(api_call.call_args.args[0], 'getWebhookInfo')

    @override_settings(DJANGO_ENV='production', DEBUG=False, BALE_BOT_TOKEN='test-token')
    @patch('payments.management.commands.bale_polling.api_call')
    def test_command_is_rejected_outside_development(self, api_call):
        with self.assertRaises(CommandError):
            call_command('bale_polling', once=True)
        api_call.assert_not_called()
