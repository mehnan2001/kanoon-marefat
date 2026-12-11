from django.core.management.base import BaseCommand
from django.core.files.storage import default_storage

from sitecontent.appearance import hero_optimized_path, save_hero_variant, template_settings
from sitecontent.models import TemplateSettings


class Command(BaseCommand):
    help = 'Create non-destructive WebP derivatives for all stored Hero originals.'

    def handle(self, *args, **options):
        settings = template_settings(TemplateSettings.objects.filter(pk=1).first())
        hero = next(section for section in settings['homepage'] if section['id'] == 'hero')
        created = 0
        for slide in hero.get('slides', []):
            for key, variant in (('image', 'desktop'), ('mobile_image', 'mobile')):
                path = slide.get(key)
                target = hero_optimized_path(path, variant)
                if path and default_storage.exists(path) and not default_storage.exists(target):
                    with default_storage.open(path, 'rb') as original:
                        save_hero_variant(original, path, variant)
                    created += 1
        self.stdout.write(self.style.SUCCESS(f'Created {created} Hero WebP derivative(s); originals were retained.'))
