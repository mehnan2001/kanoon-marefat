from datetime import timedelta

from django.utils import timezone
from django.urls import reverse

from core.testing import MediaAPITestCase, image_upload
from news.models import Article


class NewsTests(MediaAPITestCase):
    def test_public_only_sees_published_due_news(self):
        visible = Article.objects.create(title='Public', body='Text', status='published')
        draft = Article.objects.create(title='Draft', body='Secret')
        Article.objects.create(title='Future', body='Future', status='published', published_at=timezone.now() + timedelta(days=1))
        response = self.client.get(reverse('news-list'))
        self.assertEqual(response.status_code, 200)
        self.assertEqual([item['id'] for item in response.data['results']], [visible.pk])
        self.assertEqual(self.client.get(reverse('news-detail', args=[draft.pk])).status_code, 404)
        self.as_staff()
        self.assertEqual(self.client.get(reverse('news-list')).data['count'], 3)

    def test_only_staff_can_publish_and_upload_images(self):
        payload = {'title': 'News', 'body': 'Hello', 'status': 'published'}
        self.assertEqual(self.client.post(reverse('news-list'), payload).status_code, 401)
        self.as_user()
        self.assertEqual(self.client.post(reverse('news-list'), payload).status_code, 403)
        self.as_staff()
        response = self.client.post(reverse('news-list'), payload)
        self.assertEqual(response.status_code, 201, response.data)
        article_id = response.data['id']
        response = self.client.post(reverse('news-image-list'), {'article': article_id, 'image': image_upload(), 'caption': 'Photo', 'position': 1}, format='multipart')
        self.assertEqual(response.status_code, 201, response.data)
        self.as_guest()
        response = self.client.get(reverse('news-detail', args=[article_id]))
        self.assertEqual(response.data['images'][0]['caption'], 'Photo')
