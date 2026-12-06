from django.db import models
from django.utils import timezone

from core.models import TimestampedModel
from core.validators import validate_upload
from .content import sanitize_article_html


class Article(TimestampedModel):
    class Status(models.TextChoices):
        DRAFT = 'draft', 'پیش‌نویس'
        PUBLISHED = 'published', 'منتشرشده'

    title = models.CharField('عنوان', max_length=250)
    body = models.TextField('متن خبر')
    cover = models.ImageField('تصویر اصلی', upload_to='news/covers/', blank=True, validators=[validate_upload])
    status = models.CharField('وضعیت', max_length=12, choices=Status.choices, default=Status.DRAFT)
    published_at = models.DateTimeField('زمان انتشار', default=timezone.now)

    class Meta:
        ordering = ['-published_at', '-id']
        verbose_name = 'خبر'
        verbose_name_plural = 'خبرها'

    def __str__(self):
        return self.title

    def save(self, *args, **kwargs):
        self.body = sanitize_article_html(self.body)
        super().save(*args, **kwargs)


class ArticleImage(models.Model):
    article = models.ForeignKey(Article, on_delete=models.CASCADE, related_name='images')
    image = models.ImageField('عکس', upload_to='news/images/', validators=[validate_upload])
    caption = models.CharField('توضیح عکس', max_length=250, blank=True)
    position = models.PositiveIntegerField('ترتیب', default=0)

    class Meta:
        ordering = ['position', 'id']
        verbose_name = 'عکس خبر'
        verbose_name_plural = 'عکس‌های خبر'


class InlineImage(TimestampedModel):
    image = models.ImageField('عکس داخل متن', upload_to='news/inline/', validators=[validate_upload])

    class Meta:
        verbose_name = 'تصویر داخل متن خبر'
        verbose_name_plural = 'تصاویر داخل متن خبر'
