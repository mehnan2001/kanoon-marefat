from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import include, path
from drf_spectacular.views import SpectacularAPIView, SpectacularSwaggerView
from frontend.views import ManagementView
from frontend.media_views import public_media
from sitecontent.appearance_views import HomepageOrderView


admin.site.site_header = 'مدیریت کانون معرفت'
admin.site.site_title = 'کانون معرفت'
admin.site.index_title = 'مدیریت محتوا و ثبت‌نام‌ها'

urlpatterns = [
    path('admin/appearance/homepage/order/', HomepageOrderView.as_view(), name='appearance-order'),
    path('admin/', ManagementView.as_view(), name='management-home'),
    path('admin/<path:section>', ManagementView.as_view(), name='management-page'),
    path('django-admin/', admin.site.urls),
    path('api/v1/', include('config.api_urls')),
    path('api-auth/', include('rest_framework.urls')),
    path('api/schema/', SpectacularAPIView.as_view(), name='schema'),
    path('api/docs/', SpectacularSwaggerView.as_view(url_name='schema'), name='swagger-ui'),
    path('media/<path:name>', public_media, name='public-media'),
    path('', include('frontend.urls')),
]
if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
