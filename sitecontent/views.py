from rest_framework import viewsets
from core.permissions import StaffWritePublicRead
from .models import GalleryImage
from .serializers import GalleryImageSerializer

class GalleryImageViewSet(viewsets.ModelViewSet):
    serializer_class = GalleryImageSerializer
    permission_classes = [StaffWritePublicRead]

    def get_queryset(self):
        qs = GalleryImage.objects.all()
        if not self.request.user.is_staff:
            qs = qs.filter(is_published=True)
        return qs
