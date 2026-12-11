from django.db import transaction
from django.core.files.storage import default_storage
from pathlib import Path
import re
from uuid import uuid4
from django.http import HttpResponseRedirect
from django.shortcuts import render
from django.views import View
from django.core.exceptions import PermissionDenied
from django.utils.decorators import method_decorator
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import ensure_csrf_cookie
from rest_framework import serializers
from rest_framework.exceptions import NotFound
from rest_framework.permissions import BasePermission
from rest_framework.response import Response
from rest_framework.views import APIView
from core.mixins import PrivateResponseMixin
from .appearance import SECTION_SERIALIZERS, clear_template_settings_cache, template_settings, save_hero_variant, hero_optimized_path
from .models import TemplateSettings
from core.validators import validate_upload


def can_manage_appearance(user):
    return bool(user.is_authenticated and user.is_active and user.is_staff and user.has_perm('sitecontent.change_templatesettings'))


class ManageAppearancePermission(BasePermission):
    message = 'مجوز مدیریت ظاهر سایت را ندارید.'
    def has_permission(self, request, view):
        return can_manage_appearance(request.user)


def save_region(region, value):
    # Region writes never replace another region, including concurrent editors.
    with transaction.atomic():
        settings, _ = TemplateSettings.objects.get_or_create(pk=1)
        setattr(settings, region, value)
        settings.save(update_fields=[region])
        settings.refresh_from_db()
    clear_template_settings_cache()
    return settings


def strip_hero_runtime_urls(sections):
    for section in sections:
        for slide in section.get('slides', []):
            slide.pop('image_url', None)
            slide.pop('mobile_image_url', None)
    return sections


class AppearanceView(PrivateResponseMixin, APIView):
    permission_classes = [ManageAppearancePermission]

    def get(self, request):
        return Response(template_settings(TemplateSettings.objects.filter(pk=1).first()))


class AppearanceRegionView(AppearanceView):
    def patch(self, request, region):
        if region == 'homepage' and isinstance(request.data, dict):
            changes = request.data.get('visibility')
            order = request.data.get('order')
            titles = request.data.get('titles')
            descriptions = request.data.get('descriptions')
            counts = request.data.get('counts')
            hero_buttons = request.data.get('hero_buttons')
            hero_slides = request.data.get('hero_slides')
            hero_slider = request.data.get('hero_slider')
            if (not request.data or set(request.data) - {'visibility', 'order', 'titles', 'descriptions', 'counts', 'hero_buttons', 'hero_slides', 'hero_slider'}
                    or ('visibility' in request.data and (not isinstance(changes, dict)
                        or any(type(value) is not bool for value in changes.values())))
                    or ('order' in request.data and (not isinstance(order, list)
                        or any(not isinstance(value, str) for value in order)))
                    or ('titles' in request.data and (not isinstance(titles, dict) or not titles
                        or any(not isinstance(value, str) or '<' in value or '>' in value for value in titles.values())))
                    or ('descriptions' in request.data and (not isinstance(descriptions, dict) or not descriptions
                        or any(not isinstance(value, str) for value in descriptions.values())))
                    or ('counts' in request.data and (not isinstance(counts, dict) or not counts
                        or not set(counts).issubset({'news', 'programs', 'gallery'})
                        or any(type(value) is not int or not 1 <= value <= 8 for value in counts.values())))
                    or ('hero_buttons' in request.data and not isinstance(hero_buttons, dict))
                    or ('hero_slides' in request.data and not isinstance(hero_slides, list))
                    or ('hero_slider' in request.data and not isinstance(hero_slider, dict))):
                raise serializers.ValidationError('وضعیت نمایش بخش‌ها معتبر نیست.')
            with transaction.atomic():
                obj, _ = TemplateSettings.objects.get_or_create(pk=1)
                obj = TemplateSettings.objects.select_for_update().get(pk=1)
                sections = strip_hero_runtime_urls(template_settings(obj)['homepage'])
                ids = {section['id'] for section in sections}
                if (changes is not None and set(changes) != ids) or (order is not None and (len(order) != len(ids) or set(order) != ids)) or (titles is not None and not set(titles).issubset(ids)) or (descriptions is not None and not set(descriptions).issubset(ids)):
                    raise serializers.ValidationError('فهرست بخش‌ها معتبر نیست؛ صفحه را تازه کنید.')
                if changes is not None:
                    for section in sections:
                        section['enabled'] = changes[section['id']]
                if titles is not None:
                    for section in sections:
                        if section['id'] in titles:
                            section['title'] = titles[section['id']]
                if descriptions is not None:
                    for section in sections:
                        if section['id'] in descriptions:
                            section['description'] = descriptions[section['id']]
                if counts is not None:
                    for section in sections:
                        if section['id'] in counts:
                            section['count'] = counts[section['id']]
                if hero_buttons is not None:
                    next(section for section in sections if section['id'] == 'hero')['buttons'] = hero_buttons
                if hero_slides is not None:
                    next(section for section in sections if section['id'] == 'hero')['slides'] = hero_slides
                if hero_slider is not None:
                    next(section for section in sections if section['id'] == 'hero')['slider'] = hero_slider
                if order is not None:
                    by_id = {section['id']: section for section in sections}
                    sections = [by_id[key] for key in order]
                serializer = SECTION_SERIALIZERS['homepage'](data=sections)
                serializer.is_valid(raise_exception=True)
                obj.homepage = serializer.validated_data
                obj.save(update_fields=['homepage'])
                clear_template_settings_cache()
            clear_template_settings_cache()
            return Response(template_settings(obj))
        serializer = SECTION_SERIALIZERS[region](data=request.data)
        serializer.is_valid(raise_exception=True)
        return Response(template_settings(save_region(region, serializer.validated_data)))


class LogoSerializer(serializers.Serializer):
    image = serializers.ImageField(validators=[validate_upload])


class AppearanceLogoView(AppearanceView):
    def post(self, request, region):
        serializer = LogoSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        return Response(template_settings(save_region(region + '_logo', serializer.validated_data['image'])))

    def delete(self, request, region):
        # Revert to bundled image; never delete shared/previous media files here.
        return Response(template_settings(save_region(region + '_logo', '')))


class HomepageHeroImageView(AppearanceView):
    def update_image(self, image=None):
        path = None
        variant_path = None
        if image is not None:
            path = default_storage.save(f'appearance/hero/{uuid4().hex}{Path(image.name).suffix.lower()}', image)
            try:
                variant_path = save_hero_variant(image, path, 'desktop')
            except Exception:
                default_storage.delete(path)
                raise
        try:
            with transaction.atomic():
                obj, _ = TemplateSettings.objects.get_or_create(pk=1)
                obj = TemplateSettings.objects.select_for_update().get(pk=1)
                sections = strip_hero_runtime_urls(template_settings(obj)['homepage'])
                hero = next(section for section in sections if section['id'] == 'hero')
                if path:
                    hero['image'] = path
                else:
                    hero.pop('image', None)
                serializer = SECTION_SERIALIZERS['homepage'](data=sections)
                serializer.is_valid(raise_exception=True)
                obj.homepage = serializer.validated_data
                obj.save(update_fields=['homepage'])
                clear_template_settings_cache()
        except Exception:
            if path:
                default_storage.delete(path)
            if variant_path:
                default_storage.delete(variant_path)
            raise
        return Response(template_settings(obj))

    def post(self, request):
        serializer = LogoSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        return self.update_image(serializer.validated_data['image'])

    def delete(self, request):
        return self.update_image()


class HeroSlideImageSerializer(serializers.Serializer):
    image = serializers.ImageField(validators=[validate_upload])
    slide_id = serializers.RegexField(r'^[a-z][a-z0-9_-]{0,63}$')
    variant = serializers.ChoiceField(choices=['desktop', 'mobile'])

    def validate_image(self, value):
        if Path(value.name).suffix.lower() not in {'.jpg', '.jpeg', '.png', '.webp'}:
            raise serializers.ValidationError('ØªÙ†Ù‡Ø§ ÙØ§ÛŒÙ„ ØªØµÙˆÛŒØ±ÛŒ JPGØŒ PNG ÛŒØ§ WEBP Ù…Ø¬Ø§Ø² Ø§Ø³Øª.')
        return value


class HomepageHeroSlideImageView(AppearanceView):
    def update_image(self, slide_id, variant, image=None):
        path = None
        variant_path = None
        if image is not None:
            path = default_storage.save(f'appearance/hero/slides/{uuid4().hex}{Path(image.name).suffix.lower()}', image)
            try:
                variant_path = save_hero_variant(image, path, variant)
            except Exception:
                default_storage.delete(path)
                raise
        try:
            with transaction.atomic():
                obj, _ = TemplateSettings.objects.get_or_create(pk=1)
                obj = TemplateSettings.objects.select_for_update().get(pk=1)
                sections = strip_hero_runtime_urls(template_settings(obj)['homepage'])
                hero = next(section for section in sections if section['id'] == 'hero')
                slide = next((item for item in hero.get('slides', []) if item['id'] == slide_id), None)
                if slide is None:
                    raise serializers.ValidationError('Ø§Ø³Ù„Ø§ÛŒØ¯ Ù…ÙˆØ±Ø¯ Ù†Ø¸Ø± Ù¾ÛŒØ¯Ø§ Ù†Ø´Ø¯.')
                slide[variant == 'desktop' and 'image' or 'mobile_image'] = path or ''
                serializer = SECTION_SERIALIZERS['homepage'](data=sections)
                serializer.is_valid(raise_exception=True)
                obj.homepage = serializer.validated_data
                obj.save(update_fields=['homepage'])
        except Exception:
            if path:
                default_storage.delete(path)
            if variant_path:
                default_storage.delete(variant_path)
            raise
        return Response(template_settings(obj))

    def post(self, request):
        serializer = HeroSlideImageSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        return self.update_image(**serializer.validated_data)

    def delete(self, request):
        slide_id = request.query_params.get('slide_id', '')
        variant = request.query_params.get('variant', '')
        if not re.fullmatch(r'^[a-z][a-z0-9_-]{0,63}$', slide_id) or variant not in {'desktop', 'mobile'}:
            raise serializers.ValidationError('Ø´Ù†Ø§Ø³Ù‡ Ø§Ø³Ù„Ø§ÛŒØ¯ Ùˆ Ù†ÙˆØ¹ ØªØµÙˆÛŒØ± Ù…Ø¹ØªØ¨Ø¨Ø± Ù†ÛŒØ³Øª.')
        return self.update_image(slide_id, variant)


class HomepageHeroSlideView(AppearanceView):
    def delete(self, request):
        slide_id = request.query_params.get('slide_id', '')
        if not re.fullmatch(r'^[a-z][a-z0-9_-]{0,63}$', slide_id):
            raise serializers.ValidationError('شناسه اسلاید معتبر نیست.')
        with transaction.atomic():
            obj, _ = TemplateSettings.objects.get_or_create(pk=1)
            obj = TemplateSettings.objects.select_for_update().get(pk=1)
            sections = strip_hero_runtime_urls(template_settings(obj)['homepage'])
            hero = next(section for section in sections if section['id'] == 'hero')
            slides = hero.get('slides', [])
            if not any(item.get('id') == slide_id for item in slides):
                raise NotFound('اسلاید موردنظر پیدا نشد.')
            hero['slides'] = [item for item in slides if item.get('id') != slide_id]
            serializer = SECTION_SERIALIZERS['homepage'](data=sections)
            serializer.is_valid(raise_exception=True)
            obj.homepage = serializer.validated_data
            obj.save(update_fields=['homepage'])
            clear_template_settings_cache()
        # Image files are intentionally retained; they may be shared or referenced elsewhere.
        return Response(template_settings(obj))


@method_decorator([never_cache, ensure_csrf_cookie], name='dispatch')
class HomepageOrderView(View):
    """Small server-rendered ordering fallback, also usable without JavaScript."""
    def dispatch(self, request, *args, **kwargs):
        if not can_manage_appearance(request.user):
            raise PermissionDenied
        return super().dispatch(request, *args, **kwargs)

    def get(self, request, error=''):
        sections = template_settings(TemplateSettings.objects.filter(pk=1).first())['homepage']
        return render(request, 'frontend/appearance_order.html', {'sections': sections, 'error': error})

    def post(self, request):
        with transaction.atomic():
            obj, _ = TemplateSettings.objects.get_or_create(pk=1)
            obj = TemplateSettings.objects.select_for_update().get(pk=1)
            sections = template_settings(obj)['homepage']
            try:
                order = {s['id']: int(request.POST.get(s['id'], '')) for s in sections}
                if set(order.values()) != set(range(1, len(sections)+1)):
                    raise ValueError
            except (TypeError, ValueError):
                return self.get(request, 'برای هر بخش یک شماره متفاوت از ۱ تا ۷ وارد کنید.')
            obj.homepage = sorted(sections, key=lambda s: order[s['id']])
            obj.save(update_fields=['homepage'])
            clear_template_settings_cache()
        return HttpResponseRedirect(request.path + '?saved=1')
