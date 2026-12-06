from pathlib import Path
from uuid import uuid4

from django.conf import settings
from django.core.files.storage import FileSystemStorage
from django.utils.deconstruct import deconstructible


@deconstructible
class PrivateStorage(FileSystemStorage):
    def __init__(self):
        super().__init__()

    @property
    def base_location(self):
        return settings.PRIVATE_MEDIA_ROOT

    def url(self, name):
        raise ValueError('Private files are accessible through authorized API endpoints only.')


private_storage = PrivateStorage()


def private_upload_path(instance, filename):
    return f'{instance._meta.app_label}/{uuid4().hex}{Path(filename).suffix.lower()}'
