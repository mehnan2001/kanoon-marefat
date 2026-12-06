from django.contrib import admin
from django.db import models
from tinymce.widgets import AdminTinyMCE

from .models import Article, ArticleImage
from core.persian_admin import PersianDateTimeAdminMixin


class ArticleImageInline(admin.TabularInline):
    model = ArticleImage
    extra = 1


@admin.register(Article)
class ArticleAdmin(PersianDateTimeAdminMixin, admin.ModelAdmin):
    list_display = ['title', 'status', 'published_at']
    list_filter = ['status']
    search_fields = ['title', 'body']
    inlines = [ArticleImageInline]
    formfield_overrides = {models.TextField: {'widget': AdminTinyMCE}}
