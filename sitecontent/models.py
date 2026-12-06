from django.db import models
from core.validators import validate_upload
import uuid

class TemplateSettings(models.Model):
    """One template, independently saved regions; NULL preserves shipped defaults."""
    id = models.PositiveSmallIntegerField(primary_key=True, default=1, editable=False)
    header = models.JSONField(null=True, blank=True)
    footer = models.JSONField(null=True, blank=True)
    homepage = models.JSONField(null=True, blank=True)
    header_logo = models.ImageField(upload_to='appearance/', blank=True, validators=[validate_upload])
    footer_logo = models.ImageField(upload_to='appearance/', blank=True, validators=[validate_upload])

    class Meta:
        constraints = [models.CheckConstraint(condition=models.Q(id=1), name='single_template_settings')]

class GalleryImage(models.Model):
    title = models.CharField(max_length=180, blank=True)
    caption = models.CharField(max_length=400, blank=True)
    image = models.ImageField(upload_to='gallery/', validators=[validate_upload])
    is_published = models.BooleanField(default=False)
    position = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['position', '-created_at', '-id']

    def __str__(self):
        return self.title or f'تصویر {self.pk}'


class DemoDataset(models.Model):
    """Ownership ledger, never inferred from titles or ordinary content fields."""
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    key = models.CharField(max_length=80, unique=True)
    database_identity = models.CharField(max_length=64)
    files = models.JSONField(default=dict)
    state = models.CharField(max_length=12, default='active')
    created_at = models.DateTimeField(auto_now_add=True)


class DemoRecord(models.Model):
    dataset = models.ForeignKey(DemoDataset, on_delete=models.CASCADE, related_name='records')
    key = models.CharField(max_length=100)
    model_label = models.CharField(max_length=100)
    object_id = models.CharField(max_length=64)
    fingerprint = models.CharField(max_length=64)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=['dataset', 'key'], name='demo_dataset_record_key'),
            models.UniqueConstraint(fields=['model_label', 'object_id'], name='demo_record_owner'),
        ]
