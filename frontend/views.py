from django.views.generic import TemplateView
from django.utils.decorators import method_decorator
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import ensure_csrf_cookie


@method_decorator(ensure_csrf_cookie, name='dispatch')
class FrontendView(TemplateView):
    template_name = 'frontend/index.html'

    def get_context_data(self, **kwargs):
        from sitecontent.appearance import template_settings
        from sitecontent.models import TemplateSettings
        context = super().get_context_data(**kwargs)
        context['appearance'] = template_settings(TemplateSettings.objects.filter(pk=1).first(), include_runtime_urls=True)
        return context

    def dispatch(self,request,*args,**kwargs):
        response=super().dispatch(request,*args,**kwargs)
        if request.path == '/':
            response['Cache-Control'] = 'no-cache'
        if request.path.startswith(('/track/','/registrations/')):
            response['Cache-Control']='private, no-store'
            response['Referrer-Policy']='no-referrer'
        return response


@method_decorator([never_cache, ensure_csrf_cookie], name='dispatch')
class ManagementView(TemplateView):
    template_name = 'frontend/management.html'
