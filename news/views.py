from django.utils import timezone
from rest_framework import generics, viewsets
from rest_framework.permissions import IsAdminUser
from rest_framework.response import Response
from drf_spectacular.utils import extend_schema

from core.permissions import StaffWritePublicRead
from core.image_optimization import optimized_url
from .models import Article, ArticleImage
from .serializers import ArticleSerializer, ArticleImageSerializer, InlineImageSerializer, InlineImageResponseSerializer


class ArticleViewSet(viewsets.ModelViewSet):
    serializer_class = ArticleSerializer
    permission_classes = [StaffWritePublicRead]
    search_fields = ['title', 'body']

    def get_queryset(self):
        queryset = Article.objects.prefetch_related('images')
        if not self.request.user.is_staff:
            queryset = queryset.filter(status=Article.Status.PUBLISHED, published_at__lte=timezone.now())
        if self.request.query_params.get('status'):
            queryset = queryset.filter(status=self.request.query_params['status'])
        return queryset


class ArticleImageViewSet(viewsets.ModelViewSet):
    queryset = ArticleImage.objects.select_related('article').all()
    serializer_class = ArticleImageSerializer
    permission_classes = [IsAdminUser]


class InlineImageUploadView(generics.CreateAPIView):
    serializer_class = InlineImageSerializer
    permission_classes = [IsAdminUser]

    @extend_schema(request=InlineImageSerializer, responses={201: InlineImageResponseSerializer})
    def post(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        image = serializer.save()
        return Response({'location': request.build_absolute_uri(optimized_url(image.image.name))}, status=201)
