from datetime import timedelta
from unittest.mock import patch

from django.urls import reverse
from django.utils import timezone

from core.testing import MediaAPITestCase
from programs.models import Program
from registrations.models import Registration


class CatalogTests(MediaAPITestCase):
    def setUp(self):
        super().setUp()
        now=timezone.now()
        clock=patch('django.utils.timezone.now',return_value=now)
        clock.start(); self.addCleanup(clock.stop)
        common=dict(description='Text',status='published',registration_open=True)
        self.near=Program.objects.create(title='Near',kind='event',category='قرآنی',starts_at=now+timedelta(days=1),**common)
        self.camp=Program.objects.create(title='Camp',kind='camp',category='گردش',starts_at=now+timedelta(days=3),**common)
        self.past=Program.objects.create(title='Past',kind='camp',category='گردش',starts_at=now-timedelta(days=1),**common)
        self.full=Program.objects.create(title='Full',kind='class',category='قرآنی',capacity=1,**common)
        Registration.objects.create(program=self.full,full_name='Test',phone='00000000000',amount=0,status='confirmed')
        self.closed=Program.objects.create(title='Closed',description='Text',status='published',registration_open=False)
        self.not_started=Program.objects.create(title='Later registration',registration_starts_at=now+timedelta(days=3),**common)
        self.ended=Program.objects.create(title='Ended',registration_ends_at=now-timedelta(days=1),**common)
        Program.objects.create(title='Secret',description='Text',status='draft',category='پنهان')
        self.url=reverse('program-list')

    def test_filters_use_database_fields_and_hide_drafts(self):
        data=self.client.get(self.url,{'kind':'camp','category':'گردش','period':'upcoming'}).data
        self.assertEqual([item['id'] for item in data['results']],[self.camp.pk])
        data=self.client.get(self.url,{'search':'Near'}).data
        self.assertEqual(data['count'],1)
        categories=self.client.get(reverse('program-facets')).data['categories']
        self.assertEqual(categories,['قرآنی','گردش'])
        self.assertNotIn('پنهان',categories)
        self.assertEqual(self.client.get(self.url,{'category':'missing'}).data['count'],0)

    def test_registration_filters_match_serialized_state_and_capacity(self):
        items=self.client.get(self.url).data['results']
        for state in ['open','full','closed','not_started','ended','past']:
            filtered=self.client.get(self.url,{'registration':state}).data['results']
            self.assertEqual({item['id'] for item in filtered},{item['id'] for item in items if item['registration_state']==state})
        full=next(item for item in items if item['id']==self.full.pk)
        self.assertEqual(full['remaining_capacity'],0)

    def test_aware_sorting_nearest_and_undated_items(self):
        data=self.client.get(self.url,{'sort':'soonest'}).data['results']
        self.assertEqual([item['id'] for item in data[:2]],[self.near.pk,self.camp.pk])
        self.assertEqual(data[-1]['id'],self.past.pk)
        self.assertEqual([item['id'] for item in data if item['is_nearest_upcoming']],[self.near.pk])
        past=self.client.get(self.url,{'period':'past'}).data['results']
        self.assertEqual([item['id'] for item in past],[self.past.pk])
        self.assertFalse(past[0]['is_nearest_upcoming'])
        self.assertEqual(self.client.get(self.url,{'period':'unscheduled'}).data['count'],4)
        for name,value in [('sort','bad'),('period','bad'),('registration','bad')]:
            self.assertEqual(self.client.get(self.url,{name:value}).status_code,400)

    def test_twelve_card_pagination_keeps_filters_and_search(self):
        from urllib.parse import urlsplit, parse_qs
        for index in range(14):
            Program.objects.create(title=f'Page course {index:02d}',description='Text',kind='class',
                status='published',registration_open=True,category='قرآنی',capacity=5,
                starts_at=timezone.now()+timedelta(days=10+index))
        params={'page_size':'12','kind':'class','category':'قرآنی','registration':'open',
                'period':'upcoming','sort':'soonest','search':'Page course'}
        first=self.client.get(self.url,params)
        self.assertEqual(first.status_code,200)
        self.assertEqual(first.data['count'],14)
        self.assertEqual(len(first.data['results']),12)
        next_query=parse_qs(urlsplit(first.data['next']).query)
        for key,value in params.items():
            self.assertEqual(next_query[key],[value])
        self.assertEqual(next_query['page'],['2'])
        second=self.client.get(first.data['next'])
        self.assertEqual(len(second.data['results']),2)
        self.assertFalse({item['id'] for item in first.data['results']} & {item['id'] for item in second.data['results']})
        self.assertIsNone(second.data['next'])
