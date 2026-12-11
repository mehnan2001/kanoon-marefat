from django.core.exceptions import ValidationError as DjangoValidationError
from rest_framework import serializers
from django.utils import timezone

from .models import Program, FormField
from core.validators import validate_upload
from core.image_optimization import OptimizedImageField


class AgeCheckSerializer(serializers.Serializer):
    birth_date=serializers.CharField(max_length=32)
    registration_group=serializers.ChoiceField(choices=[('women','خانم‌ها'),('men','آقایان')],required=False,allow_blank=True)


class AgeCheckResultSerializer(serializers.Serializer):
    date=serializers.DateField()


class FormFieldSerializer(serializers.ModelSerializer):
    # IDs identify existing fields; the atomic save service enforces identity.
    id = serializers.IntegerField(required=False, min_value=1)
    class Meta:
        model = FormField
        fields = ['id', 'key', 'label', 'kind', 'required', 'help_text', 'choices', 'position', 'content', 'rules_key', 'validation','profile_source','system_role']

    def validate(self, attrs):
        instance = FormField(**attrs)
        try:
            instance.clean()
        except DjangoValidationError as exc:
            raise serializers.ValidationError(exc.message_dict)
        return attrs


class FormDefinitionWriteSerializer(serializers.Serializer):
    convert_legacy = serializers.BooleanField(default=False)
    fields = FormFieldSerializer(many=True)
    deleted_ids = serializers.ListField(child=serializers.IntegerField(min_value=1), default=list)


class ProgramSerializer(serializers.ModelSerializer):
    group_capacities = serializers.SerializerMethodField()
    description_html = serializers.SerializerMethodField()

    def get_description_html(self, obj) -> str:
        from .description import render_description
        return render_description(obj.description)

    def get_group_capacities(self,obj) -> dict:
        from .capacity import group_capacities
        return group_capacities(obj) if obj.registration_enabled and obj.capacity_mode=='segmented' else {}

    def create(self,validated_data):
        from registrations.mobile import validate_mobile_configuration
        from .eligibility import validate_age_configuration
        from .capacity import validate_capacity_settings
        candidate=Program(**validated_data)
        from registrations.identity import validate_identity_configuration
        validate_identity_configuration(candidate)
        validate_capacity_settings(candidate)
        validate_age_configuration(candidate)
        validate_mobile_configuration(candidate,require_mobile=True)
        return super().create(validated_data)

    def update(self,instance,validated_data):
        from registrations.mobile import validate_mobile_configuration
        from .eligibility import validate_age_configuration
        from django.db import transaction
        from .capacity import lock_program,validate_capacity_settings
        with transaction.atomic():
            locked=lock_program(instance.pk)
            for key,value in validated_data.items():
                setattr(locked,key,value)
            from registrations.identity import validate_identity_configuration,sync_identity_policy
            validate_identity_configuration(locked)
            if "prevent_duplicate_national_id" in validated_data: sync_identity_policy(locked)
            validate_capacity_settings(locked)
            validate_age_configuration(locked)
            validate_mobile_configuration(locked,require_mobile=bool({'registration_open','registration_enabled','status'} & validated_data.keys()))
            return super().update(locked,validated_data)
    form_constraints = serializers.SerializerMethodField()
    form_revision = serializers.SerializerMethodField()
    active_registration_count = serializers.SerializerMethodField()
    remaining_capacity = serializers.SerializerMethodField()
    registration_state = serializers.SerializerMethodField()
    is_nearest_upcoming = serializers.SerializerMethodField()
    poster = OptimizedImageField(required=False, allow_null=True, validators=[validate_upload])
    fields = FormFieldSerializer(many=True, read_only=True)

    def get_active_registration_count(self, obj) -> int:
        count = getattr(obj, 'active_registration_count', None)
        return count if count is not None else obj.registrations.exclude(status='cancelled').count()

    def get_form_constraints(self, obj) -> dict:
        from .form_schema import LIMITS
        return LIMITS

    def get_form_revision(self, obj) -> str:
        from .form_schema import form_revision
        return form_revision(list(obj.fields.all()),legacy_identity_fields=obj.legacy_identity_fields)

    def get_remaining_capacity(self, obj) -> int | None:
        if not obj.registration_enabled or obj.capacity_mode=='segmented':
            return None
        return None if obj.capacity is None else max(0, obj.capacity - self.get_active_registration_count(obj))

    def get_registration_state(self, obj) -> str:
        if not obj.registration_enabled:
            return 'informational'
        now = timezone.now()
        if obj.kind in ['camp','event'] and obj.starts_at and obj.starts_at <= now:
            return 'past'
        if obj.status != 'published' or not obj.registration_open:
            return 'closed'
        if obj.registration_starts_at and now < obj.registration_starts_at:
            return 'not_started'
        if obj.registration_ends_at and now >= obj.registration_ends_at:
            return 'ended'
        if obj.capacity_mode=='segmented' and not any(group['enabled'] and group['remaining']>0 for group in self.get_group_capacities(obj).values()):
            return 'full'
        if obj.capacity_mode=='shared' and obj.capacity is not None and self.get_active_registration_count(obj) >= obj.capacity:
            return 'full'
        return 'open'

    def get_is_nearest_upcoming(self, obj) -> bool:
        return self.context.get('nearest_program_id') == obj.pk

    def validate_poster(self, value):
        return value or ''

    class Meta:
        model = Program
        fields = ['prevent_duplicate_national_id','min_age','max_age','women_min_age','women_max_age','men_min_age','men_max_age','registration_enabled','capacity_mode','women_enabled','men_enabled','women_capacity','men_capacity','group_capacities','id', 'title', 'kind', 'description', 'category', 'poster', 'number_of_sessions',
                  'age_group', 'status', 'registration_open', 'login_required', 'registration_starts_at',
                  'registration_ends_at', 'capacity', 'price', 'requires_initial_approval', 'fields', 'created_at', 'updated_at',
                  'starts_at', 'venue', 'instructor', 'schedule', 'description_html', 'active_registration_count', 'remaining_capacity', 'registration_state', 'is_nearest_upcoming','form_constraints','form_revision','legacy_identity_fields']
        read_only_fields = ['created_at', 'updated_at','legacy_identity_fields']

    def validate(self, attrs):
        start = attrs.get('registration_starts_at', getattr(self.instance, 'registration_starts_at', None))
        end = attrs.get('registration_ends_at', getattr(self.instance, 'registration_ends_at', None))
        if start and end and start >= end:
            raise serializers.ValidationError({'registration_ends_at': 'پایان باید پس از شروع باشد.'})
        return attrs
