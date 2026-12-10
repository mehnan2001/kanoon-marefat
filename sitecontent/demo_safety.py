import hashlib
import json
from pathlib import Path

from django.apps import apps
from django.conf import settings
from django.core import serializers
from django.core.management.base import CommandError
from django.db import connection, models


def database_identity():
    if not settings.DEBUG or not settings.ALLOW_DEMO_SEEDING or settings.DJANGO_ENV != 'development':
        raise CommandError('Demo seeding requires DEBUG=True, DJANGO_ENV=development and ALLOW_DEMO_SEEDING=True.')
    expected = Path(settings.DEMO_DATABASE_PATH).resolve()
    config = connection.settings_dict
    if config['ENGINE'] != 'django.db.backends.sqlite3' or expected.name != 'db.demo.sqlite3':
        raise CommandError('Only the dedicated local db.demo.sqlite3 database is accepted.')
    if Path(str(config['NAME'])).resolve() != expected or expected == (settings.BASE_DIR / 'db.sqlite3').resolve():
        raise CommandError('Database identity mismatch. Select db.demo.sqlite3 explicitly using DATABASE_URL.')
    connection.ensure_connection()
    with connection.cursor() as cursor:
        cursor.execute('PRAGMA database_list')
        actual = next(row[2] for row in cursor.fetchall() if row[1] == 'main')
    if not actual or Path(actual).resolve() != expected:
        raise CommandError('The connected database does not match the approved development file.')
    return hashlib.sha256(str(expected).casefold().encode()).hexdigest()


def fingerprint(obj):
    payload = json.loads(serializers.serialize('json', [obj]))
    return hashlib.sha256(json.dumps(payload, sort_keys=True, ensure_ascii=True).encode()).hexdigest()


def file_path(dataset, name):
    root = Path(settings.MEDIA_ROOT).resolve()
    prefix = f'demo/{dataset.pk}/'
    if not name.startswith(prefix) or '\\' in name or '..' in Path(name).parts:
        raise CommandError('Ambiguous demo media ownership.')
    path = (root / name).resolve()
    if not path.is_relative_to(root / 'demo' / str(dataset.pk)):
        raise CommandError('Demo media path escapes its owned directory.')
    return path


def preflight(dataset, *, clearing=False):
    owned = {}
    objects = []
    allowed = {'accounts.customuser', 'news.article', 'programs.program', 'programs.formfield',
               'sitecontent.galleryimage', 'registrations.registration'}
    for record in dataset.records.all():
        if record.model_label not in allowed:
            raise CommandError('Unexpected model in ownership ledger.')
        model = apps.get_model(record.model_label)
        obj = model.objects.filter(pk=record.object_id).first()
        if obj is None or fingerprint(obj) != record.fingerprint:
            raise CommandError(f'Demo record {record.key} was edited or removed; refusing to overwrite or delete it.')
        objects.append(obj)
        owned.setdefault(record.model_label, set()).add(str(obj.pk))
    for name, digest in dataset.files.items():
        path = file_path(dataset, name)
        if not path.exists() and dataset.state == 'clearing':
            continue
        if not path.is_file() or hashlib.sha256(path.read_bytes()).hexdigest() != digest:
            raise CommandError('A demo file is missing or was modified; refusing file changes.')
    if not clearing:
        return objects
    # Refuse cascades, PROTECT and SET_NULL into any unowned records.
    for obj in objects:
        for relation in obj._meta.related_objects:
            model = relation.related_model
            # Child records with CASCADE ownership (attachments, OTP challenges,
            # and notification outbox rows) are removed with their owned parent.
            # They are not independent records that can block a safe clear.
            if relation.on_delete is models.CASCADE:
                continue
            related = model._default_manager.filter(**{relation.field.name: obj})
            for pk in related.values_list('pk', flat=True):
                if str(pk) not in owned.get(model._meta.label_lower, set()):
                    raise CommandError(f'Unowned data references {obj._meta.label_lower}:{obj.pk}; clear aborted.')
        for field in obj._meta.many_to_many:
            if getattr(obj, field.name).exists():
                raise CommandError('A demo record has externally assigned relations; clear aborted.')
    for model in apps.get_models():
        for field in model._meta.fields:
            if isinstance(field, models.FileField):
                for pk in model.objects.filter(**{field.name+'__in': list(dataset.files)}).values_list('pk', flat=True):
                    if str(pk) not in owned.get(model._meta.label_lower, set()):
                        raise CommandError('A demo file is referenced by unowned data; clear aborted.')
    return objects
