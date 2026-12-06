from rest_framework import serializers
from .models import GalleryImage

class GalleryImageSerializer(serializers.ModelSerializer):
    class Meta:
        model = GalleryImage
        fields = ['id', 'title', 'caption', 'image', 'is_published', 'position', 'created_at']
        read_only_fields = ['created_at']
