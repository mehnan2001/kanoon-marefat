from rest_framework import serializers
from django.urls import reverse
from collections.abc import Mapping
from core.validators import validate_upload

from programs.models import Program
from payments.serializers import PaymentSerializer
from .models import Registration, Attachment
from . import services


class RegistrationCreateSerializer(serializers.Serializer):
    submission_key=serializers.UUIDField(required=False)
    registration_group = serializers.ChoiceField(choices=[('women','خانم‌ها'),('men','آقایان')],required=False,allow_blank=True)
    form_revision = serializers.CharField(max_length=64, required=False)
    program = serializers.PrimaryKeyRelatedField(queryset=Program.objects.filter(status=Program.Status.PUBLISHED))
    full_name = serializers.CharField(max_length=200,required=False,allow_blank=True)
    phone = serializers.RegexField(r'^\+?[0-9]{10,15}$', max_length=20,required=False,allow_blank=True)
    email = serializers.EmailField(required=False, allow_blank=True)
    answers = serializers.JSONField(default=dict)

    def to_internal_value(self, data):
        if not isinstance(data, Mapping):
            return super().to_internal_value(data)
        try:
            program = self.fields['program'].run_validation(data.get('program', serializers.empty))
        except serializers.ValidationError as exc:
            raise serializers.ValidationError({'program': exc.detail}) from exc
        if not program.legacy_identity_fields:
            from copy import copy
            data = copy(data)
            for key in ['full_name', 'phone', 'email']:
                data.pop(key, None)
        return super().to_internal_value(data)

    def validate(self, attrs):
        if attrs['program'].legacy_identity_fields:
            errors = {key: 'این فیلد اجباری است.' for key in ['full_name', 'phone'] if not attrs.get(key)}
            if errors:
                raise serializers.ValidationError(errors)
        return attrs

    def create(self, validated_data):
        program = validated_data.pop('program')
        request = self.context['request']
        return services.register(user=request.user, program_id=program.pk, uploads=request.FILES, **validated_data)


class AdminRegistrationCreateSerializer(RegistrationCreateSerializer):
    program = serializers.PrimaryKeyRelatedField(queryset=Program.objects.all())
    manager_state = serializers.ChoiceField(choices=['initial', 'awaiting_payment', 'paid', 'exempt'], default='initial')
    exemption_reason = serializers.CharField(required=False, allow_blank=True, max_length=2000)
    payment_amount = serializers.DecimalField(max_digits=12, decimal_places=0, required=False)
    payment_method = serializers.ChoiceField(choices=[('card', 'کارت‌به‌کارت')], required=False)
    payment_paid_at = serializers.DateTimeField(required=False)
    payment_reference = serializers.CharField(required=False, allow_blank=True, max_length=100)
    payment_note = serializers.CharField(required=False, allow_blank=True, max_length=2000)
    payment_receipt = serializers.FileField(required=False, allow_null=True)

    def to_internal_value(self, data):
        if not isinstance(data,Mapping):
            return super().to_internal_value(data)
        try:
            program=self.fields['program'].run_validation(data.get('program',serializers.empty))
        except serializers.ValidationError as exc:
            raise serializers.ValidationError({'program':exc.detail}) from exc
        if not program.legacy_identity_fields:
            # A shallow copy preserves uploaded file streams in multipart requests.
            from copy import copy
            data=copy(data)
            for key in ['full_name','phone','email']:
                data.pop(key,None)
        return super().to_internal_value(data)

    def validate(self, attrs):
        if attrs['program'].legacy_identity_fields:
            errors={key:'این فیلد اجباری است.' for key in ['full_name','phone'] if not attrs.get(key)}
            if errors: raise serializers.ValidationError(errors)
        return attrs

    def create(self, validated_data):
        program = validated_data.pop('program')
        request = self.context['request']
        return services.register(user=request.user, program_id=program.pk,
                                 uploads=request.FILES, **validated_data)


class AttachmentSerializer(serializers.ModelSerializer):
    download_url = serializers.SerializerMethodField()

    class Meta:
        model = Attachment
        fields = ['id', 'field_key', 'original_name', 'download_url']

    def get_download_url(self, obj) -> str:
        path = reverse('registration-attachment', kwargs={'pk': obj.registration_id, 'attachment_id': obj.pk})
        return self.context['request'].build_absolute_uri(path)


class RegistrationSerializer(serializers.ModelSerializer):
    participant_identity=serializers.SerializerMethodField()
    payment_state=serializers.SerializerMethodField()
    payment_presentation=serializers.SerializerMethodField()
    next_action=serializers.SerializerMethodField()
    management_stat=serializers.SerializerMethodField()
    def get_management_stat(self,obj):
        return getattr(obj,'management_stat',None)
    def get_payment_presentation(self,obj):
        from .participant_filters import management_payment_projection
        return management_payment_projection(obj)
    def get_next_action(self,obj):
        from .participant_filters import management_payment_projection
        projection=management_payment_projection(obj)
        return projection['action']
    def get_participant_identity(self,obj) -> dict:
        request=self.context.get('request')
        if not request or not request.user.is_staff: return {}
        from .participant_filters import participant_identity
        return participant_identity(obj)
    def get_payment_state(self,obj) -> str:
        if hasattr(obj,'management_payment_state'): return obj.management_payment_state
        if obj.amount<=0: return 'free'
        states={payment.status for payment in obj.payments.all()}
        return next((state for state in ['approved','pending','rejected'] if state in states),'awaiting_receipt')

    notifications=serializers.SerializerMethodField()

    def get_notifications(self,obj) -> list:
        request=self.context.get("request")
        if not request or not request.user.is_staff: return []
        return list(obj.notifications.order_by("created_at").values("id","event_key","kind","status","attempts","error_code","created_at","sent_at"))

    sms_tracking_available=serializers.SerializerMethodField()
    otp_tracking_required=serializers.SerializerMethodField()

    def get_sms_tracking_available(self,obj) -> bool:
        from .mobile import mobile_available
        return mobile_available(obj.phone)

    def get_otp_tracking_required(self,obj) -> bool:
        return any(field.get('system_role')=='registrant_mobile' for field in obj.form_snapshot)
    correction_form = serializers.SerializerMethodField()

    def get_correction_form(self,obj) -> dict | None:
        if obj.review_state!='needs_correction': return None
        from programs.serializers import ProgramSerializer
        data=dict(ProgramSerializer(obj.program,context=self.context).data)
        data['fields']=obj.form_snapshot if 'answers' in obj.correction_scopes else []
        data['legacy_identity_fields']=bool(obj.full_name and obj.phone) and not any(item.get('profile_source') for item in obj.form_snapshot) and 'answers' in obj.correction_scopes
        data['registration_enabled']=True
        data['policy_capacity_mode']=data['capacity_mode']
        if 'group' not in obj.correction_scopes: data['capacity_mode']='shared'
        elif obj.registration_group in data['group_capacities']:
            data['group_capacities'][obj.registration_group]['remaining']+=1
        data['selected_group']=obj.registration_group
        data['age_validation_url']=f'registrations/{obj.pk}/validate-age/'
        data['retained_files']={item.field_key:item.original_name for item in obj.attachments.order_by('pk')}
        return data
    review_history = serializers.SerializerMethodField()

    def get_review_history(self,obj) -> list:
        request=self.context.get('request')
        if request and request.user.is_staff: return obj.review_history
        return [{key:item[key] for key in ['action','at','public_message'] if key in item} for item in obj.review_history]
    attachments = AttachmentSerializer(many=True, read_only=True)
    payments = PaymentSerializer(many=True, read_only=True)
    program_title = serializers.CharField(source='program.title', read_only=True)

    class Meta:
        model = Registration
        fields = ['participant_identity','payment_state','payment_presentation','next_action','management_stat','notifications','tracking_code','sms_tracking_available','otp_tracking_required','id', 'program', 'program_title', 'full_name', 'phone', 'email', 'answers', 'registration_group',
                  'form_snapshot', 'amount', 'status', 'attachments', 'payments', 'created_at','review_state','public_message','correction_scopes','review_history','eligibility_snapshot','correction_form','initial_approval_deadline','payment_deadline','initial_approved_at','expired_at']
        read_only_fields = fields


class RegistrationCreatedSerializer(RegistrationSerializer):
    def to_representation(self,instance):
        data=super().to_representation(instance)
        if getattr(instance,'_submission_replay',False):
            # A request nonce is not an OTP ownership grant; do not reveal later
            # answers, corrected contacts, review notes or files on a replay.
            data={key:data[key] for key in ['id','program','program_title','tracking_code','amount','status','review_state']}
        return data


class OwnerRegistrationListSerializer(serializers.ModelSerializer):
    """Account navigation must not bypass OTP for answers or private files."""
    program_title=serializers.CharField(source='program.title',read_only=True)

    class Meta:
        model=Registration
        fields=['id','tracking_code','program','program_title','status','review_state','created_at']
        read_only_fields=fields


class DecisionSerializer(serializers.Serializer):
    action=serializers.ChoiceField(choices=['approve','correct','reject','cancel'])
    reason=serializers.ChoiceField(choices=['invalid_receipt','wrong_information','wrong_group','ineligible','other'],required=False,allow_blank=True)
    public_message=serializers.CharField(required=False,allow_blank=True,max_length=2000)
    internal_note=serializers.CharField(required=False,allow_blank=True,max_length=2000)
    scopes=serializers.ListField(child=serializers.ChoiceField(choices=['receipt','answers','group']),required=False)


class RevivalSerializer(serializers.Serializer):
    hours = serializers.IntegerField(min_value=1, max_value=720, default=24)
    reason = serializers.CharField(max_length=2000)


class ManualPaymentSerializer(serializers.Serializer):
    amount = serializers.DecimalField(max_digits=12, decimal_places=0)
    method = serializers.ChoiceField(choices=[('card', 'کارت‌به‌کارت')], default='card')
    paid_at = serializers.DateTimeField(required=False)
    reference = serializers.CharField(required=False, allow_blank=True, max_length=100)
    receipt = serializers.FileField(required=False, allow_null=True)
    note = serializers.CharField(required=False, allow_blank=True, max_length=2000)


class CorrectionSerializer(serializers.Serializer):
    full_name=serializers.CharField(required=False,max_length=200)
    phone=serializers.RegexField(r'^\+?[0-9]{10,15}$',required=False,max_length=20)
    email=serializers.EmailField(required=False,allow_blank=True)
    answers=serializers.JSONField(required=False)
    registration_group=serializers.ChoiceField(choices=[('women','خانم‌ها'),('men','آقایان')],required=False)
    receipt=serializers.FileField(required=False,validators=[validate_upload])


class OTPRequestSerializer(serializers.Serializer):
    tracking_code=serializers.CharField(max_length=64,allow_blank=True,default='')
    mobile=serializers.CharField(max_length=64,allow_blank=True,default='')


class OTPRequestedSerializer(serializers.Serializer):
    challenge_id=serializers.UUIDField()
    expires_in=serializers.IntegerField()
    resend_after=serializers.IntegerField()
    message=serializers.CharField()


class OTPResendSerializer(OTPRequestSerializer):
    challenge_id=serializers.UUIDField()


class PublicTrackingRequestSerializer(serializers.Serializer):
    tracking_code=serializers.RegexField(r'^[0-9]{10}$',max_length=10,error_messages={'invalid':'کد پیگیری دقیقاً ده‌رقمی را وارد کنید.'})


class PublicTrackingActionSerializer(serializers.Serializer):
    key=serializers.CharField()
    label=serializers.CharField()


class PublicTrackingStatusSerializer(serializers.Serializer):
    tracking_code=serializers.CharField()
    program_title=serializers.CharField()
    amount=serializers.DecimalField(max_digits=12, decimal_places=0)
    state=serializers.CharField()
    status_label=serializers.CharField()
    message=serializers.CharField()
    reason=serializers.CharField()
    details_require_otp=serializers.BooleanField()
    actions=PublicTrackingActionSerializer(many=True)
    deadline=serializers.DateTimeField(allow_null=True)
    expired_at=serializers.DateTimeField(allow_null=True)
    bale_pending_verification=serializers.BooleanField()
    bale_guest_grant=serializers.CharField(allow_blank=True)


class OTPVerifySerializer(serializers.Serializer):
    challenge_id=serializers.UUIDField()
    otp=serializers.RegexField(r'^[0-9]{6}$',error_messages={'invalid':'کد تأیید شش‌رقمی را وارد کنید.'})


class OTPVerifiedSerializer(serializers.Serializer):
    registration=serializers.UUIDField()
    expires_in=serializers.IntegerField()
