"""Persian calendar input for editable datetimes in the built-in admin."""
import re
from datetime import datetime
from zoneinfo import ZoneInfo

import jdatetime
from django import forms
from django.core.exceptions import ValidationError
from django.utils import timezone


class PersianDateTimeWidget(forms.TextInput):
    class Media:
        css = {'all': ('frontend/persian-picker.css',)}
        js = ('frontend/persian-picker-loader.js',)


class PersianDateTimeField(forms.DateTimeField):
    widget = PersianDateTimeWidget(attrs={'dir': 'ltr', 'readonly': True, 'data-persian-picker': 'datetime', 'placeholder': 'انتخاب تاریخ و ساعت'})
    default_error_messages = {'invalid': 'تاریخ و ساعت شمسی معتبر مانند ۱۴۰۵/۰۱/۱۵ ۱۴:۳۰ وارد کنید.'}

    def prepare_value(self, value):
        if isinstance(value, datetime):
            if timezone.is_aware(value):
                value = timezone.localtime(value, ZoneInfo('Asia/Tehran'))
            date = jdatetime.date.fromgregorian(date=value.date())
            return f'{date.year:04d}/{date.month:02d}/{date.day:02d} {value.hour:02d}:{value.minute:02d}'
        return value

    def to_python(self, value):
        if value in self.empty_values:
            return None
        if isinstance(value, datetime):
            return super().to_python(value)
        text = str(value).translate(str.maketrans('۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩', '01234567890123456789')).strip()
        match = re.fullmatch(r'(\d{4})[/-](\d{1,2})[/-](\d{1,2})\s+(\d{1,2}):(\d{2})', text)
        if not match:
            raise ValidationError(self.error_messages['invalid'], code='invalid')
        try:
            year, month, day, hour, minute = map(int, match.groups())
            if not 1100 <= year <= 1699:
                raise ValueError
            day = jdatetime.date(year, month, day).togregorian()
            local = datetime(day.year, day.month, day.day, hour, minute)
        except (ValueError, OverflowError):
            raise ValidationError(self.error_messages['invalid'], code='invalid')
        return timezone.make_aware(local, ZoneInfo('Asia/Tehran'))


class PersianDateTimeAdminMixin:
    def formfield_for_dbfield(self, db_field, request, **kwargs):
        from django.db import models
        if isinstance(db_field, models.DateTimeField) and db_field.editable:
            kwargs['form_class'] = PersianDateTimeField
            kwargs['widget'] = PersianDateTimeField.widget
        return super().formfield_for_dbfield(db_field, request, **kwargs)
