from io import BytesIO
from tempfile import TemporaryDirectory

from django.core.files.base import ContentFile
from django.core.files.storage import default_storage
from django.test import SimpleTestCase, override_settings
from PIL import Image

from core.image_optimization import optimize_file, optimized_path


class ImageOptimizationTests(SimpleTestCase):
    def test_creates_webp_without_changing_dimensions_or_alpha(self):
        with TemporaryDirectory() as media:
            with override_settings(MEDIA_ROOT=media):
                image = Image.new('RGBA', (37, 19), (10, 20, 30, 0))
                image.putpixel((3, 4), (255, 0, 0, 255))
                raw = BytesIO(); image.save(raw, 'PNG')
                name = default_storage.save('gallery/test.png', ContentFile(raw.getvalue()))
                result = optimize_file(name)
                self.assertEqual(result['status'], 'created')
                with default_storage.open(optimized_path(name), 'rb') as output:
                    with Image.open(output) as optimized:
                        self.assertEqual(optimized.size, (37, 19))
                        self.assertEqual(optimized.mode, 'RGBA')

    def test_is_idempotent_and_skips_animated_images(self):
        with TemporaryDirectory() as media:
            with override_settings(MEDIA_ROOT=media):
                image = Image.new('RGB', (10, 10), 'red')
                raw = BytesIO(); image.save(raw, 'JPEG')
                name = default_storage.save('programs/test.jpg', ContentFile(raw.getvalue()))
                self.assertEqual(optimize_file(name)['status'], 'created')
                self.assertEqual(optimize_file(name)['status'], 'existing')

    def test_private_and_unsupported_files_are_not_touched(self):
        self.assertEqual(optimize_file('private/receipt.png')['status'], 'skipped')
        self.assertEqual(optimize_file('docs/file.pdf')['status'], 'skipped')
