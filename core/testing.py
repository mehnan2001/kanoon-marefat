"""Shared test fixtures; uploads never touch real project media."""
import shutil
import tempfile
from io import BytesIO

from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import override_settings
from PIL import Image
from rest_framework.test import APITestCase


def image_upload(name='image.png'):
    stream = BytesIO()
    Image.new('RGB', (4, 4), 'blue').save(stream, 'PNG')
    return SimpleUploadedFile(name, stream.getvalue(), content_type='image/png')


class MediaAPITestCase(APITestCase):
    def setUp(self):
        super().setUp()
        cache.clear()
        self.media_dir = tempfile.mkdtemp(prefix='kanoon-test-media-')
        self.private_dir = tempfile.mkdtemp(prefix='kanoon-test-private-')
        self.settings_override = override_settings(MEDIA_ROOT=self.media_dir, PRIVATE_MEDIA_ROOT=self.private_dir)
        self.settings_override.enable()
        self.addCleanup(shutil.rmtree, self.media_dir)
        self.addCleanup(shutil.rmtree, self.private_dir)
        self.addCleanup(self.settings_override.disable)
        self.staff = get_user_model().objects.create_user(username='manager', is_staff=True)
        self.user = get_user_model().objects.create_user(username='student')

    def as_staff(self):
        self.client.force_authenticate(self.staff)

    def as_user(self):
        self.client.force_authenticate(self.user)

    def as_guest(self):
        self.client.force_authenticate(None)
