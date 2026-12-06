from django.urls import path

from .views import FrontendView

urlpatterns = [
    path('', FrontendView.as_view(), name='home'),
    path('programs/', FrontendView.as_view(), name='web-programs'),
    path('programs/<int:program_id>/', FrontendView.as_view(), name='web-program'),
    path('programs/<int:program_id>/register/', FrontendView.as_view(), name='web-register'),
    path('news/', FrontendView.as_view(), name='web-news'),
    path('gallery/', FrontendView.as_view(), name='web-gallery'),
    path('news/<int:article_id>/', FrontendView.as_view(), name='web-article'),
    path('login/', FrontendView.as_view(), name='web-login'),
    path('signup/', FrontendView.as_view(), name='web-signup'),
    path('track/', FrontendView.as_view(), name='web-track'),
    path('account/', FrontendView.as_view(), name='web-account'),
    path('registrations/<uuid:registration_id>/', FrontendView.as_view(), name='web-registration'),
]
