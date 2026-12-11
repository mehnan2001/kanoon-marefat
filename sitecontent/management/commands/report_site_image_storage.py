import hashlib
from collections import defaultdict

from django.apps import apps
from django.core.management.base import BaseCommand
from django.core.files.storage import default_storage
from django.db import models

from core.image_optimization import optimized_path


class Command(BaseCommand):
    help = 'Report public image derivatives, duplicates and unreferenced files; never deletes files.'

    def handle(self, *args, **options):
        referenced = set()
        for model in apps.get_models():
            fields = [f for f in model._meta.get_fields()
                      if isinstance(f, models.FileField) and not f.auto_created]
            for obj in model._default_manager.iterator(chunk_size=200):
                for field in fields:
                    value = getattr(obj, field.name, None)
                    if value and getattr(value, 'name', None):
                        referenced.add(value.name.replace('\\', '/'))
        files = []
        for name in default_storage.listdir('')[1]:
            self._walk(name, files)
        optimized = [name for name in files if name.endswith('.optimized.webp')]
        originals = [name for name in files if not name.endswith('.optimized.webp')]
        orphan_derivatives = [name for name in optimized if name not in {optimized_path(src) for src in referenced}]
        unreferenced = [name for name in originals if name not in referenced and not name.startswith(('private/', 'private_media/'))]
        hashes = defaultdict(list)
        sizes = {}
        for name in files:
            with default_storage.open(name, 'rb') as stream:
                digest = hashlib.sha256(stream.read()).hexdigest()
            hashes[digest].append(name)
            sizes[name] = default_storage.size(name)
        duplicates = [group for group in hashes.values() if len(group) > 1]
        self.stdout.write(f'public files: {len(files)}')
        self.stdout.write(f'originals with optimized sibling: {sum(optimized_path(n) in optimized for n in originals)}')
        self.stdout.write(f'orphan derivatives: {len(orphan_derivatives)}')
        self.stdout.write(f'unreferenced public files: {len(unreferenced)}')
        self.stdout.write(f'duplicate groups: {len(duplicates)}')
        self.stdout.write(f'bytes in unreferenced public files: {sum(sizes[n] for n in unreferenced)}')
        for label, values in [('ORPHAN_DERIVATIVE', orphan_derivatives), ('UNREFERENCED', unreferenced)]:
            for name in values:
                self.stdout.write(f'{label}\t{name}\t{sizes[name]}')

    def _walk(self, prefix, files):
        directories, names = default_storage.listdir(prefix)
        for name in names:
            files.append(f'{prefix}/{name}' if prefix else name)
        for directory in directories:
            self._walk(f'{prefix}/{directory}' if prefix else directory, files)
