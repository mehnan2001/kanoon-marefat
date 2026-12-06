from django.core.exceptions import ValidationError
from django.core.validators import MinValueValidator, RegexValidator
from django.db import models
from django.db.models import Q

from core.models import TimestampedModel
from core.validators import validate_upload


class Program(TimestampedModel):
    prevent_duplicate_national_id=models.BooleanField("جلوگیری از ثبت‌نام تکراری با کد ملی",default=False)
    min_age = models.PositiveSmallIntegerField('حداقل سن', null=True, blank=True)
    max_age = models.PositiveSmallIntegerField('حداکثر سن', null=True, blank=True)
    women_min_age = models.PositiveSmallIntegerField('حداقل سن خانم‌ها', null=True, blank=True)
    women_max_age = models.PositiveSmallIntegerField('حداکثر سن خانم‌ها', null=True, blank=True)
    men_min_age = models.PositiveSmallIntegerField('حداقل سن آقایان', null=True, blank=True)
    men_max_age = models.PositiveSmallIntegerField('حداکثر سن آقایان', null=True, blank=True)
    registration_enabled = models.BooleanField('دارای ثبت‌نام', default=True)
    capacity_mode = models.CharField('نوع ظرفیت', max_length=10, default='shared', choices=[('shared','عمومی'),('segmented','تفکیک‌شده')])
    women_enabled = models.BooleanField('گروه خانم‌ها فعال', default=False)
    men_enabled = models.BooleanField('گروه آقایان فعال', default=False)
    women_capacity = models.PositiveIntegerField('ظرفیت خانم‌ها', null=True, blank=True)
    men_capacity = models.PositiveIntegerField('ظرفیت آقایان', null=True, blank=True)
    class Kind(models.TextChoices):
        CLASS = 'class', 'کلاس'
        CAMP = 'camp', 'اردو'
        EVENT = 'event', 'رویداد'

    class Status(models.TextChoices):
        DRAFT = 'draft', 'پیش‌نویس'
        PUBLISHED = 'published', 'منتشرشده'
        ARCHIVED = 'archived', 'بایگانی'

    title = models.CharField('عنوان', max_length=200)
    kind = models.CharField('نوع', max_length=10, choices=Kind.choices, default=Kind.CLASS)
    description = models.TextField('توضیحات')
    category = models.CharField('دسته‌بندی', max_length=200, blank=True)
    poster = models.ImageField('پوستر', upload_to='programs/', blank=True, validators=[validate_upload])
    number_of_sessions = models.PositiveIntegerField('تعداد جلسات', null=True, blank=True)
    age_group = models.CharField('گروه سنی', max_length=50, blank=True)
    starts_at = models.DateTimeField('زمان برگزاری', null=True, blank=True)
    venue = models.CharField('محل برگزاری', max_length=250, blank=True)
    instructor = models.CharField('مربی', max_length=150, blank=True)
    schedule = models.CharField('برنامه هفتگی', max_length=250, blank=True)
    status = models.CharField('وضعیت', max_length=12, choices=Status.choices, default=Status.DRAFT)
    registration_open = models.BooleanField('ثبت‌نام باز است', default=False)
    login_required = models.BooleanField('ورود برای ثبت‌نام اجباری است', default=True)
    legacy_identity_fields = models.BooleanField('ورودی‌های ثابت فرم قدیمی', default=False, editable=False)
    registration_starts_at = models.DateTimeField('شروع ثبت‌نام', null=True, blank=True)
    registration_ends_at = models.DateTimeField('پایان ثبت‌نام', null=True, blank=True)
    capacity = models.PositiveIntegerField('ظرفیت (خالی یعنی نامحدود)', null=True, blank=True, validators=[MinValueValidator(1)])
    price = models.DecimalField('مبلغ به تومان (صفر یعنی رایگان)', max_digits=12, decimal_places=0, default=0, validators=[MinValueValidator(0)])
    requires_initial_approval = models.BooleanField('پرداخت پس از تأیید اولیه مدیر', default=False)
    legacy_course_id = models.PositiveBigIntegerField(null=True, blank=True, unique=True, editable=False)

    class Meta:
        ordering = ['-created_at', '-id']
        verbose_name = 'کلاس یا اردو'
        verbose_name_plural = 'کلاس‌ها و اردوها'
        constraints = [models.CheckConstraint(condition=Q(price__gte=0), name='program_price_nonnegative')]

    def clean(self):
        from registrations.identity import validate_identity_configuration
        from rest_framework.exceptions import ValidationError as IdentityError
        try: validate_identity_configuration(self)
        except IdentityError as exc: raise ValidationError(exc.detail)
        from registrations.mobile import validate_mobile_configuration
        from rest_framework.exceptions import ValidationError as MobileError
        try: validate_mobile_configuration(self,require_mobile=True)
        except MobileError as exc: raise ValidationError(exc.detail)
        from .eligibility import validate_age_configuration
        from rest_framework.exceptions import ValidationError as AgeError
        try:
            validate_age_configuration(self)
        except AgeError as exc:
            raise ValidationError(exc.detail)
        from .capacity import validate_capacity_settings
        from rest_framework.exceptions import ValidationError as CapacityError
        try:
            validate_capacity_settings(self)
        except CapacityError as exc:
            raise ValidationError(exc.detail)
        if self.registration_starts_at and self.registration_ends_at and self.registration_starts_at >= self.registration_ends_at:
            raise ValidationError({'registration_ends_at': 'پایان ثبت‌نام باید پس از شروع باشد.'})

    def __str__(self):
        return self.title


class ActiveFormFieldManager(models.Manager):
    def get_queryset(self):
        return super().get_queryset().filter(is_active=True)


class FormField(models.Model):
    system_role = models.CharField('کاربرد سیستمی',max_length=20,blank=True,default='',choices=[('','بدون کاربرد'),('birth_date','تاریخ تولد شرکت‌کننده'),('registrant_mobile','شماره موبایل ثبت‌نام‌کننده'),('national_id','کد ملی شرکت‌کننده')])
    class Kind(models.TextChoices):
        TEXT = 'text', 'متن کوتاه'
        TEXTAREA = 'textarea', 'متن بلند'
        INTEGER = 'integer', 'عدد صحیح'
        DECIMAL = 'decimal', 'عدد اعشاری'
        DATE = 'date', 'تاریخ میلادی'
        BOOLEAN = 'boolean', 'بله یا خیر'
        EMAIL = 'email', 'ایمیل'
        PHONE = 'phone', 'شماره تماس'
        SELECT = 'select', 'تک‌گزینه‌ای'
        MULTISELECT = 'multiselect', 'چندگزینه‌ای'
        FILE = 'file', 'بارگذاری فایل'
        PAGE_BREAK = 'page_break', 'صفحه جدید'
        SECTION_HEADING = 'section_heading', 'عنوان بخش'
        STATIC_TEXT = 'static_text', 'متن ثابت'
        RULES = 'rules', 'متن قوانین'
        DIVIDER = 'divider', 'جداکننده'
        ACCEPTANCE = 'acceptance', 'پذیرش قوانین'

    program = models.ForeignKey(Program, on_delete=models.CASCADE, related_name='fields')
    key = models.CharField('کلید انگلیسی', max_length=50, validators=[RegexValidator(r'^[a-z][a-z0-9_]*$', 'کلید باید با حرف کوچک انگلیسی شروع شود و فقط شامل حروف کوچک، عدد و زیرخط باشد.')])
    label = models.CharField('عنوان فیلد', max_length=200)
    kind = models.CharField('نوع فیلد', max_length=15, choices=Kind.choices, default=Kind.TEXT)
    required = models.BooleanField('اجباری', default=True)
    help_text = models.CharField('راهنما', max_length=500, blank=True)
    choices = models.JSONField('گزینه‌ها (آرایه‌ای از متن‌ها)', default=list, blank=True)
    position = models.PositiveIntegerField('ترتیب', default=0)
    is_active = models.BooleanField('فعال در فرم', default=True, editable=False)
    content = models.TextField('متن بلوک', blank=True, default='')
    rules_key = models.CharField('کلید قوانین مرتبط', max_length=50, blank=True, default='')
    validation = models.JSONField('محدودیت‌های اعتبارسنجی', default=dict, blank=True)
    profile_source = models.CharField('پیش‌پرکردن از پروفایل', max_length=20, blank=True, default='', choices=[
        ('','بدون اتصال'),('first_name','نام'),('last_name','نام خانوادگی'),('full_name','نام و نام خانوادگی'),
        ('phone_number','شماره موبایل'),('email','ایمیل')])

    objects = ActiveFormFieldManager()
    all_objects = models.Manager()

    class Meta:
        base_manager_name = 'all_objects'
        default_manager_name = 'objects'
        ordering = ['position', 'id']
        constraints = [models.UniqueConstraint(fields=['program', 'key'], name='unique_program_field_key')]
        verbose_name = 'فیلد فرم'
        verbose_name_plural = 'فیلدهای فرم اختصاصی'

    def clean(self):
        from .form_schema import validate_definition_field
        try:
            validate_definition_field(self)
        except (ValueError, TypeError, ArithmeticError) as exc:
            raise ValidationError({'validation': str(exc)})
        if not isinstance(self.choices, list) or any(not isinstance(item, str) or not item.strip() for item in self.choices):
            raise ValidationError({'choices': 'گزینه‌ها باید آرایه‌ای از متن‌های غیرخالی باشند.'})
        if len(set(self.choices)) != len(self.choices):
            raise ValidationError({'choices': 'گزینهٔ تکراری مجاز نیست.'})
        if self.kind in {self.Kind.SELECT, self.Kind.MULTISELECT} and not self.choices:
            raise ValidationError({'choices': 'حداقل یک گزینه وارد کنید.'})
        if self.kind not in {self.Kind.SELECT, self.Kind.MULTISELECT} and self.choices:
            raise ValidationError({'choices': 'این نوع فیلد گزینه ندارد.'})

    def __str__(self):
        return self.label
