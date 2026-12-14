from django.urls import include, path, re_path
from rest_framework.routers import APIRootView, DefaultRouter
from rest_framework.permissions import AllowAny

from news.views import ArticleViewSet, ArticleImageViewSet, InlineImageUploadView
from programs.views import ProgramViewSet
from registrations.views import RegistrationViewSet
from payments.views import PaymentViewSet, PaymentConfigurationView, BaleWebhookView
from frontend.management_api import ManagementOverviewView, RegistrationProgramsView
from sitecontent.views import GalleryImageViewSet
from sitecontent.prayer_views import PrayerTimesView
from sitecontent.appearance_views import AppearanceView, AppearanceRegionView, AppearanceLogoView, HomepageHeroImageView, HomepageHeroSlideImageView, HomepageHeroSlideView

class PublicAPIRootView(APIRootView):
    permission_classes = [AllowAny]


router = DefaultRouter()
router.APIRootView = PublicAPIRootView
router.register('news', ArticleViewSet, basename='news')
router.register('news-images', ArticleImageViewSet, basename='news-image')
router.register('programs', ProgramViewSet, basename='program')
router.register('registrations', RegistrationViewSet, basename='registration')
router.register('payments', PaymentViewSet, basename='payment')
router.register('gallery', GalleryImageViewSet, basename='gallery')

urlpatterns = [
    path('appearance/', AppearanceView.as_view(), name='appearance'),
    re_path(r'^appearance/(?P<region>header|footer|homepage)/$', AppearanceRegionView.as_view(), name='appearance-region'),
    re_path(r'^appearance/(?P<region>header|footer)/logo/$', AppearanceLogoView.as_view(), name='appearance-logo'),
    path('appearance/homepage/hero-image/', HomepageHeroImageView.as_view(), name='appearance-hero-image'),
    path('appearance/homepage/hero-slide-image/', HomepageHeroSlideImageView.as_view(), name='appearance-hero-slide-image'),
    path('appearance/homepage/hero-slide/', HomepageHeroSlideView.as_view(), name='appearance-hero-slide'),
    path('management/overview/', ManagementOverviewView.as_view(), name='management-overview'),
    path('management/registrations/programs/', RegistrationProgramsView.as_view(), name='management-registration-programs'),
    path('auth/', include('accounts.api.urls')),
    path('payment-settings/', PaymentConfigurationView.as_view(), name='payment-settings'),
    path('payments/bale-webhook/<str:webhook_secret>/', BaleWebhookView.as_view(), name='payment-bale-webhook'),
    path('news-inline-images/', InlineImageUploadView.as_view(), name='news-inline-image-upload'),
    path('prayer-times/', PrayerTimesView.as_view(), name='prayer-times'),
    path('', include(router.urls)),
]
