"""Non-destructive, storage-agnostic optimization for public raster images."""
from io import BytesIO
from pathlib import PurePosixPath

from django.core.files.base import ContentFile
from django.core.files.storage import default_storage
from PIL import Image, ImageOps
from rest_framework import serializers

PUBLIC_EXTENSIONS = {'.jpg', '.jpeg', '.png', '.webp'}
SKIP_PREFIXES = ('private/', 'private_media/')

def optimized_path(name):
    path = PurePosixPath(str(name))
    return str(path.with_name(f'{path.stem}.optimized.webp'))

def _is_public_raster(name):
    path = str(name).replace('\\', '/')
    return bool(path and not path.startswith(SKIP_PREFIXES)
                and PurePosixPath(path).suffix.lower() in PUBLIC_EXTENSIONS)

def optimize_file(name, *, force=False, storage=None):
    """Create a WebP sibling, retaining the uploaded source as the fallback."""
    storage = storage or default_storage
    if not _is_public_raster(name):
        return {'status': 'skipped', 'reason': 'unsupported-or-private', 'source': name}
    target = optimized_path(name)
    if storage.exists(target) and not force:
        return {'status': 'existing', 'source': name, 'target': target}
    try:
        with storage.open(name, 'rb') as source_file:
            original = source_file.read()
        with Image.open(BytesIO(original)) as source:
            if getattr(source, 'is_animated', False):
                return {'status': 'skipped', 'reason': 'animated', 'source': name}
            source = ImageOps.exif_transpose(source)
            has_alpha = source.mode in ('RGBA', 'LA') or 'transparency' in source.info
            prepared = source.convert('RGBA' if has_alpha else 'RGB')
            save_kwargs = {'lossless': True, 'method': 6} if has_alpha else {'quality': 88, 'method': 6}
            output = BytesIO()
            prepared.save(output, 'WEBP', **save_kwargs)
        data = output.getvalue()
        storage.save(target, ContentFile(data))
        return {'status': 'created', 'source': name, 'target': target,
                'source_bytes': len(original), 'optimized_bytes': len(data)}
    except Exception as exc:
        return {'status': 'error', 'source': name, 'error': str(exc)}

def optimized_url(name, *, storage=None):
    storage = storage or default_storage
    if not name:
        return ''
    target = optimized_path(name)
    return storage.url(target) if storage.exists(target) else storage.url(name)

class OptimizedImageField(serializers.ImageField):
    """Uses the derivative for reads while accepting the normal upload contract."""
    def to_representation(self, value):
        if not value:
            return None
        return optimized_url(value.name)
