from datetime import date, datetime, timezone as dt_timezone
from unittest.mock import patch

from django.test import SimpleTestCase
from rest_framework.test import APISimpleTestCase

from .prayer import times_for


class PrayerCalculationTests(SimpleTestCase):
    def test_real_times_order_seasons_and_offset(self):
        winter = times_for(date(2026, 1, 10))
        summer = times_for(date(2026, 7, 10))
        for result in [winter, summer]:
            instants = [datetime.fromisoformat(item['at']) for item in result['events']]
            self.assertEqual(instants, sorted(instants))
            self.assertTrue(all(value.utcoffset().total_seconds() == 12600 for value in instants))
            self.assertGreater(datetime.fromisoformat(result['next_fajr']['at']), instants[-1])
        self.assertNotEqual(winter['events'][0]['time'], summer['events'][0]['time'])


class PrayerAPITests(APISimpleTestCase):
    @patch('django.utils.timezone.now', return_value=datetime(2026, 11, 4, 22, 0, tzinfo=dt_timezone.utc))
    def test_default_date_uses_tehran_day(self, mocked_now):
        response = self.client.get('/api/v1/prayer-times/')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data['date'], '2026-11-05')

    def test_invalid_dates_have_a_clear_error(self):
        for value in ['invalid', '9999-12-31', '2026-02-30']:
            self.assertEqual(self.client.get('/api/v1/prayer-times/', {'date': value}).status_code, 400)
