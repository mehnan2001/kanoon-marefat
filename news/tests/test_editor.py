from django.urls import reverse

from core.testing import MediaAPITestCase, image_upload
from news.models import Article


class EditorTests(MediaAPITestCase):
    def test_editor_upload_requires_staff_and_returns_image_location(self):
        url = reverse('news-inline-image-upload')
        self.assertEqual(self.client.post(url, {'image': image_upload()}, format='multipart').status_code, 401)
        self.as_staff()
        response = self.client.post(url, {'image': image_upload()}, format='multipart')
        self.assertEqual(response.status_code, 201, response.data)
        self.assertIn('/media/news/inline/', response.data['location'])

    def test_html_preserves_paragraphs_and_images_but_removes_scripts(self):
        body = '<p>First</p><img src="/media/news/photo.png" onerror="alert(1)"><p>Second</p><script>alert(1)</script><a href="javascript:alert(1)">link</a>'
        self.as_staff()
        response = self.client.post(reverse('news-list'), {'title': 'Rich news', 'body': body})
        self.assertEqual(response.status_code, 201)
        article = Article.objects.get()
        self.assertIn('<p>First</p>', article.body)
        self.assertIn('<img src="/media/news/photo.png">', article.body)
        self.assertIn('<p>Second</p>', article.body)
        self.assertNotIn('script', article.body)
        self.assertNotIn('onerror', article.body)
        self.assertNotIn('javascript:', article.body)
