from django.http import FileResponse
from django.shortcuts import get_object_or_404
from drf_spectacular.utils import extend_schema, OpenApiParameter
from rest_framework import mixins, viewsets, status, serializers
from rest_framework.decorators import action
from rest_framework.permissions import AllowAny, IsAuthenticated, IsAdminUser
from rest_framework.response import Response
from rest_framework.pagination import PageNumberPagination
from core.mixins import PrivateResponseMixin
from django.utils.decorators import method_decorator
from django.views.decorators.debug import sensitive_post_parameters
from django.db import transaction
from django.db.models import Q
from programs.serializers import AgeCheckSerializer, AgeCheckResultSerializer

from .models import Registration
from .permissions import check_registration_access
from .serializers import RegistrationSerializer, RegistrationCreateSerializer, RegistrationCreatedSerializer, AdminRegistrationCreateSerializer, DecisionSerializer, CorrectionSerializer, RevivalSerializer, ManualPaymentSerializer
from .services import cancel
from .serializers import OTPRequestSerializer, OTPRequestedSerializer, OTPVerifySerializer, OTPVerifiedSerializer, OTPResendSerializer, PublicTrackingRequestSerializer, PublicTrackingStatusSerializer


class RegistrationManagementPagination(PageNumberPagination):
    page_size = 20
    page_size_query_param = 'page_size'
    max_page_size = 100


@method_decorator(sensitive_post_parameters('otp','mobile','answers','submission_key'),name='dispatch')
@method_decorator(transaction.non_atomic_requests,name='dispatch')
class RegistrationViewSet(PrivateResponseMixin, mixins.ListModelMixin, mixins.CreateModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    pagination_class = RegistrationManagementPagination
    @extend_schema(request=PublicTrackingRequestSerializer,responses=PublicTrackingStatusSerializer)
    @action(detail=False,methods=['post'],url_path='public-status',authentication_classes=[])
    def public_status(self,request):
        serializer=PublicTrackingRequestSerializer(data=request.data); serializer.is_valid(raise_exception=True)
        registration=get_object_or_404(Registration.objects.select_related('program'),tracking_code=serializer.validated_data['tracking_code'])
        from .public_tracking import public_status
        return Response(PublicTrackingStatusSerializer(public_status(registration)).data)

    @extend_schema(request=OTPRequestSerializer,responses=OTPRequestedSerializer)
    @action(detail=False,methods=['post'],url_path='otp-request')
    def otp_request(self,request):
        return self._issue_otp(request,OTPRequestSerializer)

    @extend_schema(request=OTPResendSerializer,responses=OTPRequestedSerializer)
    @action(detail=False,methods=['post'],url_path='otp-resend')
    def otp_resend(self,request):
        return self._issue_otp(request,OTPResendSerializer)

    def _issue_otp(self,request,serializer_class):
        from rest_framework.authentication import SessionAuthentication
        from rest_framework.throttling import BaseThrottle
        from .otp import request_otp,TTL,RESEND
        SessionAuthentication().enforce_csrf(request)
        serializer=serializer_class(data=request.data); serializer.is_valid(raise_exception=True)
        data=dict(serializer.validated_data)
        previous=data.pop('challenge_id',None)
        challenge=request_otp(ip=BaseThrottle().get_ident(request),previous_challenge=previous,**data)
        return Response({'challenge_id':str(challenge.pk),'expires_in':TTL,'resend_after':RESEND,
                         'message':'کد تأیید ارسال شد. آن را در کادر زیر وارد کنید.'})

    @extend_schema(request=OTPVerifySerializer,responses=OTPVerifiedSerializer)
    @action(detail=False,methods=['post'],url_path='otp-verify')
    def otp_verify(self,request):
        from django.conf import settings
        from rest_framework.authentication import SessionAuthentication
        from .otp import verify_otp,cookie_name
        SessionAuthentication().enforce_csrf(request)
        serializer=OTPVerifySerializer(data=request.data); serializer.is_valid(raise_exception=True)
        try:
            registration,grant=verify_otp(challenge_id=serializer.validated_data['challenge_id'],code=serializer.validated_data['otp'])
        except serializers.ValidationError as exc:
            return Response(exc.detail,status=400)
        response=Response({'registration':str(registration.pk),'expires_in':settings.OTP_ACCESS_SECONDS})
        response.set_cookie(cookie_name(registration.pk),grant,max_age=settings.OTP_ACCESS_SECONDS,
                            httponly=True,secure=not settings.DEBUG,samesite='Strict',path='/api/v1/')
        return response

    def get_throttles(self):
        from .throttles import PrivateTrackingThrottle, PrivateTrackingHourlyThrottle, PublicStatusThrottle, PublicStatusHourlyThrottle, OTPSendThrottle, OTPResendThrottle, OTPVerifyThrottle
        dedicated={'public_status':[PublicStatusThrottle,PublicStatusHourlyThrottle],
                   'otp_request':[OTPSendThrottle],'otp_resend':[OTPResendThrottle],'otp_verify':[OTPVerifyThrottle]}
        if self.action in dedicated:
            # These flows have their own budgets; browsing or verifying a code
            # must never exhaust the quota for issuing the first OTP.
            return [throttle() for throttle in dedicated[self.action]]
        if self.action in ['retrieve','correction','attachment','validate_age'] and not self.request.user.is_authenticated:
            return [PrivateTrackingThrottle(),PrivateTrackingHourlyThrottle()]
        return [*super().get_throttles(),*([PrivateTrackingThrottle()] if self.action in ['track','retrieve','correction','attachment','validate_age'] else [])]

    def throttled(self,request,wait):
        from .otp import OTPRateLimited
        messages={'public_status':('تعداد جست‌وجوی کد پیگیری زیاد است؛ پس از پایان مهلت دوباره تلاش کنید.','status_lookup_rate'),
                  'otp_request':('تعداد درخواست ارسال کد تأیید زیاد است؛ کمی بعد دوباره درخواست کنید.','otp_send_rate'),
                  'otp_resend':('تعداد درخواست ارسال مجدد زیاد است؛ کمی بعد دوباره تلاش کنید.','otp_resend_rate'),
                  'otp_verify':('تعداد بررسی کد تأیید زیاد است؛ کمی بعد کد را دوباره وارد کنید.','otp_verify_rate')}
        if self.action in messages:
            message,code=messages[self.action]
            raise OTPRateLimited(wait or 60,message,code)
        return super().throttled(request,wait)

    @extend_schema(request=AgeCheckSerializer,responses=AgeCheckResultSerializer)
    @action(detail=True,methods=['post'],url_path='validate-age')
    def validate_age(self,request,pk=None):
        from programs.eligibility import check_birth_date
        from rest_framework.exceptions import ValidationError
        registration=self.get_object()
        serializer=AgeCheckSerializer(data=request.data); serializer.is_valid(raise_exception=True)
        group=serializer.validated_data.get('registration_group',registration.registration_group) if 'group' in registration.correction_scopes else registration.registration_group
        if registration.program.capacity_mode=='segmented' and (group not in ['women','men'] or not getattr(registration.program,group+'_enabled')):
            raise ValidationError({'birth_date':'گروه ثبت‌نام مجاز نیست.'})
        try: return Response({'date':check_birth_date(registration.program,serializer.validated_data['birth_date'],group)})
        except (ValueError,OverflowError) as exc: raise ValidationError({'birth_date':str(exc)})
    serializer_class = RegistrationSerializer
    permission_classes = [AllowAny]
    lookup_value_regex = '[0-9a-f-]{36}'
    search_fields = ['tracking_code','full_name', 'phone', 'email', 'program__title']

    def get_serializer_class(self):
        if self.action=='list' and not self.request.user.is_staff:
            from .serializers import OwnerRegistrationListSerializer
            return OwnerRegistrationListSerializer
        return super().get_serializer_class()

    def get_permissions(self):
        if self.action == 'list':
            return [IsAuthenticated()]
        return super().get_permissions()

    def get_queryset(self):
        queryset = Registration.objects.select_related('program').prefetch_related('attachments', 'payments')
        if self.action == 'list' and (not self.request.user.is_staff or self.request.query_params.get('mine') == '1'):
            queryset = queryset.filter(user=self.request.user)
        if self.action=='list' and self.request.user.is_staff:
            from .participant_filters import ParticipantFilters,with_states,filter_participants
            params={key:value for key,value in self.request.query_params.items() if value!=''}
            filters=ParticipantFilters(data=params);filters.is_valid(raise_exception=True)
            data=filters.validated_data
            queryset=with_states(queryset)
            if 'program' in data: queryset=queryset.filter(program_id=data['program'])
            self.management_scope=queryset
            return filter_participants(queryset,data)
        if self.action == 'list':
            for field in ['status', 'program','registration_group','review_state']:
                value = self.request.query_params.get(field)
                if value:
                    if field=='registration_group' and value not in ['women','men']:
                        from rest_framework.exceptions import ValidationError
                        raise ValidationError({'registration_group':'گروه معتبر نیست.'})
                    if field == 'program' and not value.isdecimal():
                        from rest_framework.exceptions import ValidationError
                        raise ValidationError({'program': 'شناسهٔ برنامه معتبر نیست.'})
                    queryset = queryset.filter(**{field: value})
        return queryset

    def filter_queryset(self,queryset):
        if self.action=='list' and self.request.user.is_staff: return queryset
        return super().filter_queryset(queryset)

    def list(self,request,*args,**kwargs):
        response=super().list(request,*args,**kwargs)
        if request.user.is_staff:
            from .participant_filters import participant_summary,NAME_SOURCES
            response.data['summary']=participant_summary(self.management_scope)
            present=set()
            if self.management_scope.exclude(phone='').exists() or self.management_scope.filter(Q(answers__phone__isnull=False)|Q(answers__mobile__isnull=False)|Q(answers__phone_number__isnull=False)).exists(): present.add('mobile')
            for snapshot in self.management_scope.prefetch_related(None).values_list('form_snapshot',flat=True).iterator(chunk_size=200):
                for field in snapshot:
                    if not isinstance(field,dict): continue
                    if field.get('system_role')=='registrant_mobile' or field.get('profile_source')=='phone_number' or field.get('kind')=='phone': present.add('mobile')
                    if field.get('system_role')=='national_id': present.add('national_id')
                    if field.get('profile_source') in NAME_SOURCES: present.add('name')
            response.data['identity_fields']=[key for key in ['name','mobile','national_id'] if key in present]
        return response

    def get_object(self):
        registration = super().get_object()
        check_registration_access(self.request, registration)
        return registration

    @extend_schema(
        request=RegistrationCreateSerializer, responses={201: RegistrationCreatedSerializer},
        description='Submit JSON answers keyed by the program field key. For file fields use multipart/form-data: '
                    'answers is a JSON-encoded object and each file is sent as file_<field_key>. '
                    'Amounts and status are always determined by the server. Save the returned tracking_code.',
    )
    def create(self, request, *args, **kwargs):
        serializer = RegistrationCreateSerializer(data=request.data, context=self.get_serializer_context())
        serializer.is_valid(raise_exception=True)
        registration = serializer.save()
        return Response(RegistrationCreatedSerializer(registration, context=self.get_serializer_context()).data,
                        status=status.HTTP_201_CREATED)

    @extend_schema(request=AdminRegistrationCreateSerializer, responses={201: RegistrationSerializer})
    @action(detail=False, methods=['post'], permission_classes=[IsAdminUser], url_path='admin-create')
    def admin_create(self, request):
        serializer = AdminRegistrationCreateSerializer(data=request.data, context=self.get_serializer_context())
        serializer.is_valid(raise_exception=True)
        data = dict(serializer.validated_data)
        state = data.pop('manager_state'); exemption = data.pop('exemption_reason', '').strip()
        payment_data = {
            'amount': data.pop('payment_amount', None),
            'method': data.pop('payment_method', 'card'),
            'paid_at': data.pop('payment_paid_at', None),
            'reference': data.pop('payment_reference', ''),
            'note': data.pop('payment_note', ''),
            'receipt': data.pop('payment_receipt', None),
        }
        from .services import register, record_manual_payment
        from .review import event
        from django.db import transaction
        if state == 'exempt' and not exemption:
            raise serializers.ValidationError({'exemption_reason': 'دلیل معافیت الزامی است.'})
        # Keep an explicitly supplied revision: the service must reject a
        # genuinely stale manager form.  If it is absent, register() resolves
        # the current revision for this privileged path.
        program = data.pop('program')
        if program.price <= 0 and state in {'paid', 'awaiting_payment'}:
            raise serializers.ValidationError({'manager_state': 'برای برنامه رایگان وضعیت مالی انتخاب نکنید.'})
        uploads = request.FILES
        registration = register(user=request.user, program_id=program.pk, uploads=uploads, admin_mode=True, **data)
        if state == 'initial':
            if registration.amount > 0:
                registration.review_state = 'awaiting_initial_approval' if program.requires_initial_approval else 'awaiting_receipt'
                registration.status = Registration.Status.AWAITING_PAYMENT
                registration.save(update_fields=['review_state','status','updated_at'])
        elif state == 'awaiting_payment':
            registration.review_state = 'awaiting_receipt'; registration.status = Registration.Status.AWAITING_PAYMENT
            registration.save(update_fields=['review_state','status','updated_at'])
        elif state == 'exempt':
            registration.status = Registration.Status.CONFIRMED; registration.review_state = 'approved'; registration.payment_deadline = None
            event(registration, 'admin_exempt', request.user, reason=exemption, amount=str(registration.amount))
            registration.save(update_fields=['status','review_state','payment_deadline','review_history','updated_at'])
        elif state == 'paid':
            record_manual_payment(registration_id=registration.pk, actor=request.user,
                                  amount=payment_data['amount'] or registration.amount,
                                  method=payment_data['method'], paid_at=payment_data['paid_at'],
                                  reference=payment_data['reference'], receipt=payment_data['receipt'],
                                  note=payment_data['note'] or 'ثبت‌نام مستقیم مدیر')
        return Response(self.get_serializer(registration).data, status=status.HTTP_201_CREATED)

    @extend_schema(request=DecisionSerializer,responses=RegistrationSerializer)
    @action(detail=True,methods=['post'],permission_classes=[IsAdminUser])
    def decision(self,request,pk=None):
        from .serializers import DecisionSerializer
        from .review import decide
        serializer=DecisionSerializer(data=request.data); serializer.is_valid(raise_exception=True)
        registration=decide(registration_id=self.get_object().pk,actor=request.user,**serializer.validated_data)
        return Response(self.get_serializer(registration).data)

    @extend_schema(request=RevivalSerializer, responses=RegistrationSerializer)
    @action(detail=True, methods=['post'], permission_classes=[IsAdminUser], url_path='revive')
    def revive(self, request, pk=None):
        from .serializers import RevivalSerializer
        from .services import revive_expired
        serializer = RevivalSerializer(data=request.data); serializer.is_valid(raise_exception=True)
        registration = revive_expired(registration_id=self.get_object().pk, actor=request.user, **serializer.validated_data)
        return Response(self.get_serializer(registration).data)

    @extend_schema(request=ManualPaymentSerializer, responses=RegistrationSerializer)
    @action(detail=True, methods=['post'], permission_classes=[IsAdminUser], url_path='manual-payment')
    def manual_payment(self, request, pk=None):
        from .serializers import ManualPaymentSerializer
        from .services import record_manual_payment
        serializer = ManualPaymentSerializer(data=request.data); serializer.is_valid(raise_exception=True)
        data = dict(serializer.validated_data); data['receipt'] = request.FILES.get('receipt')
        record_manual_payment(registration_id=self.get_object().pk, actor=request.user, **data)
        return Response(self.get_serializer(self.get_object()).data)

    @extend_schema(request=CorrectionSerializer,responses=RegistrationSerializer)
    @action(detail=True,methods=['post'])
    def correction(self,request,pk=None):
        from rest_framework.authentication import SessionAuthentication
        SessionAuthentication().enforce_csrf(request)
        from .serializers import CorrectionSerializer
        from .review import correct
        registration=self.get_object()
        serializer=CorrectionSerializer(data=request.data)
        if set(request.data)-set(serializer.fields)-set(request.FILES):
            from rest_framework.exceptions import ValidationError
            raise ValidationError('فیلد ناشناخته برای اصلاح ارسال شده است.')
        serializer.is_valid(raise_exception=True)
        uploads={key:request.FILES[key] for key in request.FILES if key.startswith('file_')}
        unknown=set(request.FILES)-set(uploads)-{'receipt'}
        if unknown:
            from rest_framework.exceptions import ValidationError
            raise ValidationError({'files':'فایل ناشناخته ارسال شده است.'})
        from .otp import cookie_name
        registration=correct(registration_id=registration.pk,actor=request.user,uploads=uploads,otp_grant=request.COOKIES.get(cookie_name(registration.pk),''),enforce_access=True,**serializer.validated_data)
        return Response(self.get_serializer(registration).data)

    @extend_schema(request=None, responses=RegistrationSerializer)
    @action(detail=True, methods=['post'], permission_classes=[IsAdminUser])
    def cancel(self, request, pk=None):
        reason=serializers.CharField(max_length=2000).run_validation(request.data.get('reason',''))
        registration = cancel(self.get_object().pk,actor=request.user,reason=reason)
        return Response(self.get_serializer(registration).data)

    @extend_schema(responses={(200, 'application/octet-stream'): bytes})
    @action(detail=True, methods=['get'], url_path=r'attachments/(?P<attachment_id>[0-9]+)')
    def attachment(self, request, pk=None, attachment_id=None):
        attachment = get_object_or_404(self.get_object().attachments, pk=attachment_id)
        return FileResponse(attachment.file.open('rb'), as_attachment=True, filename=attachment.original_name)
