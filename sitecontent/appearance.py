"""Small, versionable template settings; no arbitrary markup or page builder."""
from copy import deepcopy
from urllib.parse import urlsplit
import re
import sys

from django.core.validators import URLValidator
from django.core.exceptions import ValidationError
from django.templatetags.static import static
from django.core.files.storage import default_storage
from django.core.cache import cache
from django.conf import settings
from django.core.files.base import ContentFile
from rest_framework import serializers
from PIL import Image
from io import BytesIO
from core.image_optimization import optimized_url


MENU = [
    ('home', 'صفحهٔ اصلی', '/'), ('news', 'اخبار', '/news/'),
    ('programs', 'برنامه‌ها', '/programs/'), ('class', 'کلاس‌ها', '/programs/?kind=class'),
    ('camp', 'اردوها', '/programs/?kind=camp'), ('gallery', 'گالری تصاویر', '/gallery/'),
    ('about', 'درباره ما', '/#about'), ('contact', 'تماس با ما', '/#contact'),
]
HOME = [
    ('hero', 'به کانون معرفت خوش آمدید'), ('prayer', 'اوقات شرعی اصفهان'),
    ('quick', 'دسترسی سریع'), ('news', 'اخبار و اطلاعیه‌ها'),
    ('programs', 'برنامه‌ها و رویدادهای پیش‌رو'), ('gallery', 'گالری تصاویر'),
    ('about', 'معرفی کانون معرفت'),
]
HOME_DESCRIPTIONS = {
    'hero': 'پایگاهی برای فرهنگ، ایمان و همدلی\nدر کنار مسجدالمهدی و همراه اهالی محله',
    'news': 'آخرین اخبار، اطلاعیه‌ها و گزارش فعالیت‌های کانون معرفت',
    'programs': 'همراهی در برنامه‌های فرهنگی و مذهبی کانون',
    'gallery': 'تصاویری از برنامه‌ها و لحظه‌های همراهی کانون',
    'about': 'کانون معرفت، یک مرکز فرهنگی مذهبی وابسته به مسجدالمهدی است؛ فضایی برای همراهی اهالی محله و مشارکت در برنامه‌های فرهنگی، مذهبی و اجتماعی.',
}
HERO_BUTTONS = {
    'primary': {'title': 'مشاهده برنامه‌ها', 'url': '/programs/'},
    'secondary': {'title': 'آشنایی با کانون', 'url': '/#about'},
}

HERO_SLIDER_DEFAULTS = {
    'autoplay': True, 'duration': 6, 'transition': 'fade',
    'arrows': True, 'indicators': True,
}
TEMPLATE_SETTINGS_CACHE_KEY = 'sitecontent:template-settings:v1'
TEMPLATE_SETTINGS_RUNTIME_CACHE_KEY = 'sitecontent:template-settings-runtime:v1'

HERO_VARIANT_LIMITS = {'desktop': (1920, 1080), 'mobile': (780, 1100)}

def hero_optimized_path(path, variant):
    """Return the non-destructive WebP derivative path for an original hero file."""
    if not path:
        return ''
    name = path.rsplit('/', 1)[-1].rsplit('.', 1)[0]
    return f'appearance/hero/optimized/{name}-{variant}.webp'

def save_hero_variant(image, original_path, variant):
    """Create a bounded WebP copy; the uploaded original remains untouched."""
    image.seek(0)
    with Image.open(image) as source:
        source = source.convert('RGB')
        source.thumbnail(HERO_VARIANT_LIMITS[variant], Image.Resampling.LANCZOS)
        output = BytesIO()
        source.save(output, 'WEBP', quality=84, method=6)
    path = hero_optimized_path(original_path, variant)
    default_storage.save(path, ContentFile(output.getvalue()))
    return path

def hero_runtime_url(path, variant):
    optimized = hero_optimized_path(path, variant)
    return default_storage.url(optimized) if optimized and default_storage.exists(optimized) else (default_storage.url(path) if path else '')

def clear_template_settings_cache():
    cache.delete_many([TEMPLATE_SETTINGS_CACHE_KEY, TEMPLATE_SETTINGS_RUNTIME_CACHE_KEY])


def hero_slide_from_legacy(hero):
    buttons = hero.get('buttons', HERO_BUTTONS)
    return {
        'id': 'slide-1',
        **({'image': hero['image']} if hero.get('image') else {}),
        'mobile_image': '', 'image_link': '', 'image_link_target': '_self', 'title': '', 'subtitle': '',
        'description': hero.get('description', ''),
        'buttons': [
            {'id': key, 'title': value.get('title', ''), 'url': value.get('url', ''),
             'style': 'gold' if key == 'primary' else 'outline', 'enabled': True}
            for key, value in buttons.items()
        ],
        'alignment': 'center', 'desktop_focus': 'center', 'mobile_focus': 'center',
        'text_color': '#ffffff', 'overlay': 0.55, 'enabled': True,
    }


def defaults():
    return {
        'header': {
            'title': 'کانون معرفت', 'subtitle': 'وابسته به مسجدالمهدی',
            'menu': [dict(id=key, title=title, url=url, enabled=True, system=True) for key, title, url in MENU],
            'button': {'title': '', 'url': '', 'enabled': False},
        },
        'footer': {
            'description': 'کانون فرهنگی مذهبی معرفت\nدر کنار مسجدالمهدی و همراه اهالی محله.',
            'columns': [
                {'id': 'community', 'title': 'همراه کانون', 'enabled': True, 'links': [
                    {'id': 'classes', 'title': 'کلاس‌ها و دوره‌ها', 'url': '/programs/?kind=class', 'enabled': True},
                    {'id': 'camps', 'title': 'اردوهای کانون', 'url': '/programs/?kind=camp', 'enabled': True},
                    {'id': 'news', 'title': 'خبرهای کانون', 'url': '/news/', 'enabled': True}]},
                {'id': 'account', 'title': 'ثبت‌نام و حساب', 'enabled': True, 'links': [
                    {'id': 'track', 'title': 'پیگیری ثبت‌نام', 'url': '/track/', 'enabled': True},
                    {'id': 'account', 'title': 'ثبت‌نام‌های من', 'url': '/account/', 'enabled': True},
                    {'id': 'login', 'title': 'ورود به حساب', 'url': '/login/', 'enabled': True}]},
            ],
            'contact_title': 'ارتباط با ما',
            'address': 'اصفهان، خیابان قائمیه، کوچه ۱۲۷، مسجدالمهدی (عج)',
            'phone': '۰۹۱۳۳۸۹۹۸۶۵', 'phone_url': 'tel:+989133899865', 'email': '', 'socials': [],
            'copyright': 'تمام حقوق این سایت متعلق به کانون معرفت است.',
        },
        'homepage': [dict(id=key, title=title, enabled=True, **({'buttons': deepcopy(HERO_BUTTONS), 'slider': deepcopy(HERO_SLIDER_DEFAULTS), 'slides': [hero_slide_from_legacy({'description': HOME_DESCRIPTIONS['hero'], 'buttons': HERO_BUTTONS})]} if key == 'hero' else {}), **({'description': HOME_DESCRIPTIONS[key]} if key in HOME_DESCRIPTIONS and key != 'hero' else {}), **({'count': 4 if key == 'gallery' else 2} if key in {'news', 'programs', 'gallery'} else {})) for key, title in HOME],
    }


def template_settings(instance=None, include_runtime_urls=False):
    cache_key = TEMPLATE_SETTINGS_RUNTIME_CACHE_KEY if include_runtime_urls else TEMPLATE_SETTINGS_CACHE_KEY
    cache_enabled = not settings.DEBUG and 'test' not in sys.argv
    if cache_enabled:
        cached = cache.get(cache_key)
        if cached is not None:
            return deepcopy(cached)
    result = defaults()
    if instance:
        for key in result:
            saved = getattr(instance, key)
            if saved is not None:
                result[key] = deepcopy(saved)
        for section in result['homepage']:
            if section['id'] in HOME_DESCRIPTIONS:
                section.setdefault('description', HOME_DESCRIPTIONS[section['id']])
            if section['id'] == 'hero':
                section.setdefault('buttons', deepcopy(HERO_BUTTONS))
                section.setdefault('slider', deepcopy(HERO_SLIDER_DEFAULTS))
                section.setdefault('slides', [hero_slide_from_legacy(section)])
    result['header_logo'] = optimized_url(instance.header_logo.name) if instance and instance.header_logo else static('frontend/brand.svg')
    result['footer_logo'] = optimized_url(instance.footer_logo.name) if instance and instance.footer_logo else static('frontend/brand.svg')
    hero = next((section for section in result['homepage'] if section['id'] == 'hero'), {})
    if include_runtime_urls:
        for slide in hero.get('slides', []):
            slide['image_url'] = hero_runtime_url(slide.get('image'), 'desktop')
            slide['mobile_image_url'] = hero_runtime_url(slide.get('mobile_image'), 'mobile')
    result['default_hero_image'] = static('frontend/mosque-hero.webp')
    result['hero_image'] = hero_runtime_url(hero.get('image'), 'desktop') if hero.get('image') else result['default_hero_image']
    first_slide = next((slide for slide in hero.get('slides', []) if slide.get('enabled')), None)
    result['hero_preload_image'] = (hero_runtime_url(first_slide.get('image'), 'desktop') if first_slide and first_slide.get('image') else result['hero_image'])
    result['hero_preload_mobile_image'] = (hero_runtime_url(first_slide.get('mobile_image'), 'mobile') if first_slide and first_slide.get('mobile_image') else '')
    if cache_enabled:
        cache.set(cache_key, result, 300)
    return result


def safe_url(value, contact=False):
    if not isinstance(value, str) or len(value) > 500 or re.search(r'[\s\\<>"\x00-\x1f\x7f]', value):
        raise serializers.ValidationError('نشانی لینک معتبر نیست.')
    if value.startswith('/') and not value.startswith('//'):
        return value
    if contact and re.fullmatch(r'tel:\+?[0-9]{3,20}', value):
        return value
    try:
        URLValidator(schemes=['https', 'http'])(value)
        parts = urlsplit(value)
        if parts.username or parts.password:
            raise ValidationError('credentials')
    except (ValidationError, ValueError):
        raise serializers.ValidationError('فقط لینک داخلی یا نشانی http و https مجاز است.')
    return value


class StrictSerializer(serializers.Serializer):
    def to_internal_value(self, data):
        if not isinstance(data, dict) or set(data) - set(self.fields):
            raise serializers.ValidationError('ساختار تنظیمات معتبر نیست.')
        return super().to_internal_value(data)


class LinkSerializer(StrictSerializer):
    id = serializers.RegexField(r'^[a-z][a-z0-9_-]{0,63}$')
    title = serializers.CharField(max_length=80)
    url = serializers.CharField(max_length=500)
    enabled = serializers.BooleanField()

    def validate_url(self, value):
        return safe_url(value)


class MenuSerializer(LinkSerializer):
    system = serializers.BooleanField()


def unique_ids(items):
    if len({item['id'] for item in items}) != len(items):
        raise serializers.ValidationError('شناسه‌ها نباید تکراری باشند.')
    return items


class ButtonSerializer(StrictSerializer):
    title = serializers.CharField(max_length=60, allow_blank=True)
    url = serializers.CharField(max_length=500, allow_blank=True)
    enabled = serializers.BooleanField()

    def validate(self, data):
        if data['url']:
            safe_url(data['url'])
        if data['enabled'] and (not data['title'] or not data['url']):
            raise serializers.ValidationError('عنوان و لینک دکمه فعال الزامی است.')
        return data


class HeaderSerializer(StrictSerializer):
    title = serializers.CharField(max_length=80)
    subtitle = serializers.CharField(max_length=120, allow_blank=True)
    menu = MenuSerializer(many=True, max_length=14)
    button = ButtonSerializer()

    def validate(self, data):
        texts = [data['title'], data['subtitle'], data['button']['title']]
        texts.extend(item['title'] for item in data['menu'])
        if any('<' in text or '>' in text for text in texts):
            raise serializers.ValidationError('در متن هدر از کد HTML استفاده نکنید.')
        return data

    def validate_menu(self, items):
        unique_ids(items)
        system_ids = {key for key, *_ in MENU}
        if {item['id'] for item in items if item['system']} != system_ids:
            raise serializers.ValidationError('آیتم‌های سیستمی قابل حذف نیستند؛ آن‌ها را غیرفعال کنید.')
        if any(item['id'] in system_ids and not item['system'] for item in items):
            raise serializers.ValidationError('شناسه سیستمی برای آیتم سفارشی مجاز نیست.')
        return items


class ColumnSerializer(StrictSerializer):
    id = serializers.RegexField(r'^[a-z][a-z0-9_-]{0,63}$')
    title = serializers.CharField(max_length=80)
    enabled = serializers.BooleanField()
    links = LinkSerializer(many=True)

    def validate_links(self, items):
        return unique_ids(items)


class FooterSerializer(StrictSerializer):
    description = serializers.CharField(max_length=800, allow_blank=True)
    columns = ColumnSerializer(many=True)
    contact_title = serializers.CharField(max_length=80)
    address = serializers.CharField(max_length=400, allow_blank=True)
    phone = serializers.CharField(max_length=40, allow_blank=True)
    phone_url = serializers.CharField(max_length=30, allow_blank=True)
    email = serializers.EmailField(allow_blank=True)
    socials = LinkSerializer(many=True)
    copyright = serializers.CharField(max_length=200, allow_blank=True)

    def validate_columns(self, items):
        return unique_ids(items)

    def validate_socials(self, items):
        return unique_ids(items)

    def validate_phone_url(self, value):
        if value:
            safe_url(value, contact=True)
            if not value.startswith('tel:'):
                raise serializers.ValidationError('لینک تماس باید با tel: شروع شود.')
        return value


class HeroButtonSerializer(StrictSerializer):
    title = serializers.CharField(max_length=60)
    url = serializers.CharField(max_length=500)

    def validate_title(self, value):
        if '<' in value or '>' in value:
            raise serializers.ValidationError('متن دکمه معتبر نیست.')
        return value

    def validate_url(self, value):
        return safe_url(value)


class HeroButtonsSerializer(StrictSerializer):
    primary = HeroButtonSerializer()
    secondary = HeroButtonSerializer()


class HeroSlideButtonSerializer(StrictSerializer):
    id = serializers.RegexField(r'^[a-z][a-z0-9_-]{0,31}$')
    title = serializers.CharField(max_length=60, allow_blank=True)
    url = serializers.CharField(max_length=500, allow_blank=True)
    style = serializers.ChoiceField(choices=['gold', 'outline', 'text'])
    target = serializers.ChoiceField(choices=['_self', '_blank'], required=False)
    enabled = serializers.BooleanField()
    # Kept for backward compatibility with already stored slide data; no longer exposed in UI.
    desktop_x = serializers.IntegerField(min_value=0, max_value=100, required=False, allow_null=True)
    desktop_y = serializers.IntegerField(min_value=0, max_value=100, required=False, allow_null=True)
    mobile_x = serializers.IntegerField(min_value=0, max_value=100, required=False, allow_null=True)
    mobile_y = serializers.IntegerField(min_value=0, max_value=100, required=False, allow_null=True)
    size = serializers.ChoiceField(choices=['small', 'medium', 'large'], required=False)
    text_color = serializers.RegexField(r'^#[0-9a-fA-F]{6}$', required=False, allow_null=True)
    background_color = serializers.RegexField(r'^#[0-9a-fA-F]{6}$', required=False, allow_null=True)
    border_color = serializers.RegexField(r'^#[0-9a-fA-F]{6}$', required=False, allow_null=True)
    border_radius = serializers.IntegerField(min_value=0, max_value=32, required=False, allow_null=True)

    def validate(self, data):
        if data['url']:
            safe_url(data['url'])
        if data['enabled'] and (not data['title'] or not data['url']):
            raise serializers.ValidationError('Ù…ØªÙ† Ùˆ Ù„ÛŒÙ†Ú© Ø¯Ú©Ù…Ù‡ ÙØ¹Ø§Ù„ Ø§Ù„Ø²Ø§Ù…ÛŒ Ø§Ø³Øª.')
        if '<' in data['title'] or '>' in data['title']:
            raise serializers.ValidationError('Ù…ØªÙ† Ø¯Ú©Ù…Ù‡ Ù…Ø¹ØªØ¨Ø± Ù†ÛŒØ³Øª.')
        return data


class HeroSlideSerializer(StrictSerializer):
    id = serializers.RegexField(r'^[a-z][a-z0-9_-]{0,63}$')
    image = serializers.RegexField(r'^appearance/hero/(?:slides/)?[a-f0-9]{32}\.(jpg|jpeg|png|webp)$', required=False, allow_blank=True)
    mobile_image = serializers.RegexField(r'^appearance/hero/slides/[a-f0-9]{32}\.(jpg|jpeg|png|webp)$', required=False, allow_blank=True)
    title = serializers.CharField(max_length=160, allow_blank=True)
    subtitle = serializers.CharField(max_length=200, allow_blank=True)
    description = serializers.CharField(max_length=500, allow_blank=True)
    buttons = HeroSlideButtonSerializer(many=True, max_length=4)
    alignment = serializers.ChoiceField(choices=['right', 'center', 'left'])
    desktop_focus = serializers.RegexField(r'^(?:[0-9]{1,3}%|center|left|right|top|bottom)$')
    mobile_focus = serializers.RegexField(r'^(?:[0-9]{1,3}%|center|left|right|top|bottom)$')
    text_color = serializers.RegexField(r'^#[0-9a-fA-F]{6}$')
    overlay = serializers.FloatField(min_value=0, max_value=1)
    enabled = serializers.BooleanField()
    image_link = serializers.CharField(max_length=500, allow_blank=True, required=False)
    image_link_target = serializers.ChoiceField(choices=['_self', '_blank'], required=False)

    def validate(self, data):
        for value in (data['title'], data['subtitle'], data['description']):
            if '<' in value or '>' in value:
                raise serializers.ValidationError('Ù…ØªÙ† Ø§Ø³Ù„Ø§ÛŒØ¯ Ù…Ø¹ØªØ¨Ø¨Ø± Ù†ÛŒØ³Øª.')
        unique_ids(data['buttons'])
        if data.get('image_link'):
            safe_url(data['image_link'])
        return data


class HeroSliderSerializer(StrictSerializer):
    autoplay = serializers.BooleanField()
    duration = serializers.IntegerField(min_value=2, max_value=30)
    transition = serializers.ChoiceField(choices=['fade', 'slide'])
    arrows = serializers.BooleanField()
    indicators = serializers.BooleanField()


class HeroSlidesSerializer(serializers.ListSerializer):
    child = HeroSlideSerializer()

    def validate(self, items):
        if not items:
            raise serializers.ValidationError('Ø­Ø¯Ø§Ù‚Ù„ ÛŒÚ© Ø§Ø³Ù„Ø§ÛŒØ¯ Ù„Ø§Ø²Ù… Ø§Ø³Øª.')
        unique_ids(items)
        return items


class HomeSectionSerializer(StrictSerializer):
    id = serializers.ChoiceField(choices=[key for key, _ in HOME])
    title = serializers.CharField(max_length=100)
    enabled = serializers.BooleanField()
    count = serializers.IntegerField(min_value=1, max_value=8, required=False)
    description = serializers.CharField(max_length=400, allow_blank=True, required=False)
    image = serializers.RegexField(r'^appearance/hero/[a-f0-9]{32}\.(jpg|jpeg|png|webp)$', required=False)
    buttons = HeroButtonsSerializer(required=False)
    slider = HeroSliderSerializer(required=False)
    slides = HeroSlidesSerializer(required=False)

    def validate(self, data):
        if 'image' in data and data['id'] != 'hero':
            raise serializers.ValidationError('تصویر بنر فقط برای بخش اصلی مجاز است.')
        if 'buttons' in data and data['id'] != 'hero':
            raise serializers.ValidationError('دکمه‌های بنر فقط برای بخش اصلی مجاز هستند.')
        if ('slider' in data or 'slides' in data) and data['id'] != 'hero':
            raise serializers.ValidationError('Hero slider settings are only allowed for the hero section.')
        if 'description' in data and (data['id'] not in HOME_DESCRIPTIONS or '<' in data['description'] or '>' in data['description']):
            raise serializers.ValidationError('توضیح بخش معتبر نیست.')
        if data['id'] in {'news', 'programs', 'gallery'}:
            if 'count' not in data:
                raise serializers.ValidationError('تعداد نمایش را مشخص کنید.')
        elif 'count' in data:
            raise serializers.ValidationError('این بخش تنظیم تعداد ندارد.')
        return data


class HomepageSerializer(serializers.ListSerializer):
    child = HomeSectionSerializer()
    def validate(self, items):
        unique_ids(items)
        if {item['id'] for item in items} != {key for key, _ in HOME}:
            raise serializers.ValidationError('تمام بخش‌های موجود باید در تنظیمات باشند؛ برای پنهان کردن، آن‌ها را غیرفعال کنید.')
        return items


SECTION_SERIALIZERS = {'header': HeaderSerializer, 'footer': FooterSerializer, 'homepage': HomepageSerializer}
