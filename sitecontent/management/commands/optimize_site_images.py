from collections import Counter
from django.apps import apps
from django.core.management.base import BaseCommand
from django.core.files.storage import default_storage
from django.db import models
from django.db import transaction
from sitecontent.appearance import clear_template_settings_cache
from core.image_optimization import optimize_file

class Command(BaseCommand):
    help = 'Create non-destructive WebP derivatives for public site images.'

    def add_arguments(self, parser):
        parser.add_argument('--dry-run', action='store_true')
        parser.add_argument('--scope', choices=['all', 'hero', 'programs', 'news', 'gallery'], default='all')
        parser.add_argument('--batch-size', type=int, default=100)
        parser.add_argument('--force', action='store_true')

    def handle(self, *args, **options):
        if options['dry_run']:
            return self._run(options)
        # A row lock works across worker processes and production instances
        # sharing the database, unlike LocMemCache or a local filesystem lock.
        with transaction.atomic():
            from sitecontent.models import TemplateSettings
            TemplateSettings.objects.select_for_update().get_or_create(pk=1)
            return self._run(options)

    def _run(self, options):
        names = set()
        scopes = {'hero': {'sitecontent'}, 'programs': {'programs'}, 'news': {'news'}, 'gallery': {'sitecontent'}}
        allowed = None if options['scope'] == 'all' else scopes[options['scope']]
        for model in apps.get_models():
            if allowed and model._meta.app_label not in allowed:
                continue
            image_fields = [f for f in model._meta.get_fields()
                            if isinstance(f, models.ImageField) and not f.auto_created]
            if not image_fields:
                continue
            for obj in model._default_manager.iterator(chunk_size=options['batch_size']):
                for field in image_fields:
                    value = getattr(obj, field.name, None)
                    if value and getattr(value, 'name', None):
                        names.add(value.name)
        if options['scope'] in {'all', 'hero'}:
            from sitecontent.models import TemplateSettings
            from sitecontent.appearance import template_settings
            obj = TemplateSettings.objects.filter(pk=1).first()
            if obj:
                hero = next(s for s in template_settings(obj)['homepage'] if s['id'] == 'hero')
                for slide in hero.get('slides', []):
                    names.update(filter(None, (slide.get('image'), slide.get('mobile_image'))))
                names.add(hero.get('image', ''))
        names = sorted(filter(default_storage.exists, names))
        counts = Counter()
        saved = 0
        for name in names:
            if options['dry_run']:
                result = {'status': 'would-create' if not default_storage.exists(name.rsplit('.', 1)[0] + '.optimized.webp') else 'existing'}
            else:
                result = optimize_file(name, force=options['force'])
            counts[result['status']] += 1
            if result['status'] == 'created':
                saved += result.get('source_bytes', 0) - result.get('optimized_bytes', 0)
        if not options['dry_run']:
            clear_template_settings_cache()
        self.stdout.write(f'Images: {len(names)} | {dict(counts)} | display-byte delta: {saved}')
