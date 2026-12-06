from django.contrib import admin
from django.forms.models import BaseInlineFormSet
from django.core.exceptions import ValidationError as FormError

from .models import Program, FormField
from core.persian_admin import PersianDateTimeAdminMixin


class ValidatedFieldSet(BaseInlineFormSet):
    def clean(self):
        super().clean()
        if any(self.errors): return
        from .eligibility import validate_age_configuration
        from rest_framework.exceptions import ValidationError
        fields=[form.instance for form in self.forms if form.cleaned_data and not form.cleaned_data.get('DELETE')]
        from registrations.identity import validate_identity_configuration
        try: validate_identity_configuration(self.instance,fields)
        except ValidationError as exc: raise FormError(str(exc.detail))
        try: validate_age_configuration(self.instance,fields)
        except ValidationError as exc: raise FormError(str(exc.detail))
        from registrations.mobile import validate_mobile_configuration
        try: validate_mobile_configuration(self.instance,fields,require_mobile=True)
        except ValidationError as exc: raise FormError(str(exc.detail))


class FormFieldInline(admin.TabularInline):
    model = FormField
    formset = ValidatedFieldSet
    extra = 1


@admin.register(Program)
class ProgramAdmin(PersianDateTimeAdminMixin, admin.ModelAdmin):
    def get_object(self,request,object_id,from_field=None):
        if request.method=='POST' and from_field is None and object_id.isdecimal():
            from .capacity import lock_program
            try:
                return lock_program(int(object_id))
            except Program.DoesNotExist:
                return None
        return super().get_object(request,object_id,from_field)
    list_display = ['title', 'kind', 'status', 'starts_at', 'venue', 'registration_open', 'login_required', 'price']
    list_filter = ['kind', 'status', 'login_required', 'registration_open']
    search_fields = ['title', 'description']
    readonly_fields = ['prevent_duplicate_national_id','legacy_course_id', 'created_at', 'updated_at']
    inlines = [FormFieldInline]
