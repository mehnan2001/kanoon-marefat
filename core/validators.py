from pathlib import Path

from django.core.exceptions import ValidationError
from PIL import Image, UnidentifiedImageError


def validate_upload(value):
    if value.size > 5 * 1024 * 1024:
        raise ValidationError('حجم فایل باید حداکثر ۵ مگابایت باشد.')
    extension = Path(value.name).suffix.lower()
    if extension not in {'.jpg', '.jpeg', '.png', '.webp', '.pdf'}:
        raise ValidationError('فقط تصویر JPG، PNG، WEBP یا PDF مجاز است.')
    try:
        if extension == '.pdf':
            if not value.read(5) == b'%PDF-':
                raise ValidationError('فایل PDF معتبر نیست.')
        else:
            image = Image.open(value)
            image.verify()
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError, SyntaxError):
        raise ValidationError('تصویر معتبر نیست.')
    finally:
        value.seek(0)
