import mimetypes
from pathlib import Path

from django.conf import settings
from django.http import FileResponse, Http404
from django.views.decorators.cache import cache_control


def _public_media_path(name):
    if not name or '\\' in name or name.startswith('/'):
        raise Http404
    root = Path(settings.MEDIA_ROOT).resolve()
    candidate = (root / Path(name)).resolve()
    try:
        candidate.relative_to(root)
    except ValueError:
        raise Http404 from None
    if not candidate.is_file():
        raise Http404
    return candidate


@cache_control(public=True, max_age=3600)
def public_media(request, name):
    path = _public_media_path(name)
    content_type = mimetypes.guess_type(path.name)[0] or 'application/octet-stream'
    response = FileResponse(path.open('rb'), content_type=content_type)
    response['Content-Disposition'] = f'inline; filename="{path.name}"'
    return response
