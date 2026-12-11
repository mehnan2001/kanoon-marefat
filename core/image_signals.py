from django.db.models.signals import post_save
from django.dispatch import receiver

from .image_optimization import optimize_file

PUBLIC_IMAGE_MODELS = {
    'sitecontent.templatesettings', 'sitecontent.galleryimage',
    'programs.program', 'news.article', 'news.articleimage', 'news.inlineimage',
}

@receiver(post_save)
def optimize_public_images(sender, instance, **kwargs):
    if f'{sender._meta.app_label}.{sender._meta.model_name}' not in PUBLIC_IMAGE_MODELS:
        return
    for field in sender._meta.get_fields():
        if getattr(field, 'many_to_many', False) or getattr(field, 'one_to_many', False):
            continue
        if getattr(field, 'get_internal_type', lambda: '')() != 'ImageField':
            continue
        value = getattr(instance, field.name, None)
        if value and getattr(value, 'name', None):
            optimize_file(value.name)
