from rest_framework import serializers

from .models import Article, ArticleImage, InlineImage
from core.validators import validate_upload
from core.image_optimization import OptimizedImageField


class ArticleImageSerializer(serializers.ModelSerializer):
    image = OptimizedImageField()
    class Meta:
        model = ArticleImage
        fields = ['id', 'article', 'image', 'caption', 'position']


class ArticleSerializer(serializers.ModelSerializer):
    cover = OptimizedImageField(required=False, allow_null=True, validators=[validate_upload])
    images = ArticleImageSerializer(many=True, read_only=True)

    def validate_cover(self, value):
        return value or ''

    class Meta:
        model = Article
        fields = ['id', 'title', 'body', 'cover', 'images', 'status', 'published_at', 'created_at', 'updated_at']
        read_only_fields = ['created_at', 'updated_at']


class InlineImageSerializer(serializers.ModelSerializer):
    image = OptimizedImageField()
    class Meta:
        model = InlineImage
        fields = ['image']


class InlineImageResponseSerializer(serializers.Serializer):
    location = serializers.URLField()
