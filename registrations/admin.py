from django.contrib import admin, messages
from django import forms
from django.contrib.admin.helpers import ActionForm
from django.utils.html import format_html
from django.urls import reverse
from rest_framework.exceptions import ValidationError

from .models import Registration, Attachment
from .services import cancel


class AttachmentInline(admin.TabularInline):
    model = Attachment
    extra = 0
    fields = ['field_key', 'original_name', 'download']
    readonly_fields = fields
    can_delete = False

    def has_add_permission(self, request, obj=None):
        return False

    @admin.display(description='دریافت فایل')
    def download(self, obj):
        return format_html('<a href="{}">دانلود</a>', reverse('registration-attachment', kwargs={'pk': obj.registration_id, 'attachment_id': obj.pk}))


class ReasonActionForm(ActionForm):
    reason=forms.CharField(label='دلیل قابل نمایش لغو',required=False,max_length=2000)


@admin.register(Registration)
class RegistrationAdmin(admin.ModelAdmin):
    action_form=ReasonActionForm
    list_display = ['tracking_code','full_name', 'program', 'phone', 'status', 'amount', 'created_at']
    list_filter = ['status', 'program']
    search_fields = ['tracking_code','full_name', 'phone', 'email']
    readonly_fields = ['tracking_code','registration_group','review_state','public_message','correction_scopes','review_history','eligibility_snapshot','id', 'program', 'user', 'full_name', 'phone', 'email', 'answers', 'form_snapshot',
                       'amount', 'status', 'created_at', 'updated_at']
    fields = readonly_fields
    inlines = [AttachmentInline]
    actions = ['cancel_registrations']

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False

    @admin.action(description='لغو ثبت‌نام‌های انتخاب‌شده (بدون پرداخت تأییدشده)')
    def cancel_registrations(self, request, queryset):
        for registration in queryset:
            try:
                cancel(registration.pk,actor=request.user,reason=request.POST.get('reason',''))
            except ValidationError as exc:
                self.message_user(request, str(exc.detail), level=messages.ERROR)
