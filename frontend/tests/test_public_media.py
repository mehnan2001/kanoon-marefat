import tempfile
from pathlib import Path

from django.test import TestCase, override_settings


class PublicMediaTests(TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.private = tempfile.TemporaryDirectory()
        self.media = Path(self.temp.name)
        self.private_media = Path(self.private.name)
        (self.media / 'appearance' / 'hero' / 'slides').mkdir(parents=True)
        (self.media / 'appearance' / 'hero' / 'slides' / 'sample.jpg').write_bytes(b'fake-jpeg')
        (self.private_media / 'receipt.pdf').write_bytes(b'private')
        self.override = override_settings(MEDIA_ROOT=self.media, PRIVATE_MEDIA_ROOT=self.private_media)
        self.override.enable()

    def tearDown(self):
        self.override.disable()
        self.temp.cleanup()
        self.private.cleanup()

    def test_public_media_is_streamed_from_media_root(self):
        response = self.client.get('/media/appearance/hero/slides/sample.jpg')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response['Content-Type'], 'image/jpeg')
        self.assertEqual(response['Content-Disposition'], 'inline; filename="sample.jpg"')
        self.assertEqual(b''.join(response.streaming_content), b'fake-jpeg')

    def test_missing_media_returns_404(self):
        self.assertEqual(self.client.get('/media/appearance/hero/slides/missing.jpg').status_code, 404)

    def test_private_root_is_not_publicly_served(self):
        self.assertEqual(self.client.get('/media/../private_media/receipt.pdf').status_code, 404)

    def test_path_traversal_is_rejected(self):
        self.assertEqual(self.client.get('/media/../../private_media/receipt.pdf').status_code, 404)
