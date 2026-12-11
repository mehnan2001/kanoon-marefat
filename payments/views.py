from django.conf import settings
import hmac
from django.http import FileResponse, Http404
from drf_spectacular.utils import extend_schema, OpenApiParameter, OpenApiTypes
from rest_framework import mixins, viewsets, status
from rest_framework.decorators import action
from rest_framework.permissions import AllowAny, IsAuthenticated, IsAdminUser
from rest_framework.response import Response
from rest_framework.views import APIView
from core.mixins import PrivateResponseMixin

from registrations.permissions import check_registration_access
from .models import Payment, PaymentConfiguration
from .serializers import (PaymentSerializer, ReceiptSubmitSerializer, ReviewSerializer,
                          PaymentConfigurationSerializer, OnlineStartSerializer, BaleGuestStartSerializer)
from . import services
from . import bale


class PaymentConfigurationView(APIView):
    def get_throttles(self):
        if not self.request.user.is_authenticated:
            from registrations.throttles import PrivateTrackingThrottle, PrivateTrackingHourlyThrottle
            return [PrivateTrackingThrottle(),PrivateTrackingHourlyThrottle()]
        return super().get_throttles()

    permission_classes = [AllowAny]

    def get_permissions(self):
        return [IsAdminUser()] if self.request.method == 'PUT' else [AllowAny()]

    @extend_schema(responses=PaymentConfigurationSerializer)
    def get(self, request):
        configuration = PaymentConfiguration.objects.filter(pk=1).first() or PaymentConfiguration()
        data = dict(PaymentConfigurationSerializer(configuration).data)
        if not configuration.card_enabled and not request.user.is_staff:
            data.update(card_number='', card_holder='', bank_name='', instructions='')
        data['online_enabled'] = bool(settings.PAYMENT_GATEWAY_BACKEND and settings.PAYMENT_CALLBACK_URL)
        data['bale_configured'] = bool(configuration.bale_enabled and configuration.bale_username and settings.BALE_BOT_TOKEN and (settings.BALE_TEST_WALLET_TOKEN if configuration.bale_test_mode else settings.BALE_WALLET_TOKEN) and settings.BALE_WEBHOOK_SECRET)
        data['currency'] = 'IRT'
        return Response(data)

    @extend_schema(request=PaymentConfigurationSerializer, responses=PaymentConfigurationSerializer)
    def put(self, request):
        configuration = PaymentConfiguration.objects.filter(pk=1).first() or PaymentConfiguration()
        serializer = PaymentConfigurationSerializer(configuration, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(serializer.data)


class BaleWebhookView(APIView):
    """Bale's documented setWebhook accepts only a URL, so authenticate in it."""
    permission_classes = [AllowAny]
    authentication_classes = []

    def post(self, request, webhook_secret):
        configured_secret = settings.BALE_WEBHOOK_SECRET
        if not configured_secret or not webhook_secret or not hmac.compare_digest(webhook_secret, configured_secret):
            return Response({'detail': 'invalid webhook'}, status=status.HTTP_403_FORBIDDEN)
        try:
            bale.handle_update(request.data)
        except Exception:
            return Response({'detail': 'webhook processing failed'}, status=status.HTTP_503_SERVICE_UNAVAILABLE)
        return Response({'ok': True})


class PaymentViewSet(PrivateResponseMixin, mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    def get_throttles(self):
        if not self.request.user.is_authenticated:
            from registrations.throttles import PrivateTrackingThrottle, PrivateTrackingHourlyThrottle
            return [PrivateTrackingThrottle(),PrivateTrackingHourlyThrottle()]
        return super().get_throttles()

    serializer_class = PaymentSerializer
    permission_classes = [AllowAny]
    search_fields = ['reference', 'registration__full_name', 'registration__phone', 'registration__program__title']

    def get_permissions(self):
        if self.action == 'list':
            return [IsAuthenticated()]
        return super().get_permissions()

    def get_queryset(self):
        queryset = Payment.objects.select_related('registration__program')
        if self.action == 'list' and not self.request.user.is_staff:
            queryset = queryset.filter(registration__user=self.request.user)
        if self.action == 'list':
            for field in ['status', 'method']:
                if self.request.query_params.get(field):
                    queryset = queryset.filter(**{field: self.request.query_params[field]})
        return queryset

    def get_object(self):
        payment = super().get_object()
        check_registration_access(self.request, payment.registration)
        return payment

    @extend_schema(request=ReceiptSubmitSerializer, responses={201: PaymentSerializer})
    @action(detail=False, methods=['post'], url_path='card-receipts')
    def card_receipts(self, request):
        from rest_framework.authentication import SessionAuthentication
        SessionAuthentication().enforce_csrf(request)
        serializer = ReceiptSubmitSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        registration = data.pop('registration')
        check_registration_access(request, registration)
        if registration.review_state=='needs_correction' and registration.correction_scopes==['receipt']:
            from rest_framework.authentication import SessionAuthentication
            SessionAuthentication().enforce_csrf(request)
            from registrations.review import correct
            from registrations.otp import cookie_name
            correct(registration_id=registration.pk,actor=request.user,receipt=data['receipt'],otp_grant=request.COOKIES.get(cookie_name(registration.pk),''),enforce_access=True)
            payment=registration.payments.order_by('-created_at','-pk').first()
            return Response(self.get_serializer(payment).data,status=status.HTTP_201_CREATED)
        payment = services.submit_receipt(registration_id=registration.pk, **data)
        return Response(self.get_serializer(payment).data, status=status.HTTP_201_CREATED)

    @extend_schema(request=ReviewSerializer, responses=PaymentSerializer)
    @action(detail=True, methods=['post'], permission_classes=[IsAdminUser])
    def review(self, request, pk=None):
        serializer = ReviewSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        payment = services.review_payment(payment_id=self.get_object().pk, reviewer=request.user, **serializer.validated_data)
        return Response(self.get_serializer(payment).data)

    @extend_schema(responses={(200, 'application/octet-stream'): bytes})
    @action(detail=True, methods=['get'])
    def receipt(self, request, pk=None):
        payment = self.get_object()
        if not payment.receipt:
            raise Http404
        return FileResponse(payment.receipt.open('rb'), as_attachment=True, filename='receipt' + payment.receipt.name[payment.receipt.name.rfind('.'):])

    @extend_schema(request=OnlineStartSerializer, responses={201: OpenApiTypes.OBJECT, 503: OpenApiTypes.OBJECT})
    @action(detail=False, methods=['post'], url_path='online-start')
    def online_start(self, request):
        serializer = OnlineStartSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        registration = serializer.validated_data['registration']
        check_registration_access(request, registration)
        payment, url = services.start_online(registration_id=registration.pk)
        return Response({'payment': payment.pk, 'redirect_url': url}, status=status.HTTP_201_CREATED)

    @extend_schema(request=OnlineStartSerializer, responses={201: OpenApiTypes.OBJECT})
    @action(detail=False, methods=['post'], url_path='bale-start')
    def bale_start(self, request):
        guest_mode = bool(request.data.get('guest_grant'))
        serializer = BaleGuestStartSerializer(data=request.data) if guest_mode else OnlineStartSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        guest_grant = serializer.validated_data.get('guest_grant')
        if guest_grant:
            from django.core import signing
            from registrations.models import Registration
            try:
                grant = signing.loads(guest_grant, max_age=settings.BALE_GUEST_GRANT_SECONDS,
                                      salt='payments.bale.guest-start.v1')
            except signing.BadSignature:
                from rest_framework.exceptions import PermissionDenied
                raise PermissionDenied('مجوز شروع پرداخت بله معتبر یا فعال نیست.')
            registration = Registration.objects.filter(pk=grant.get('registration')).first()
            if not registration or grant.get('operation') != 'bale_start' or grant.get('version') != registration.tracking_access_version:
                from rest_framework.exceptions import PermissionDenied
                raise PermissionDenied('مجوز شروع پرداخت بله به این ثبت‌نام مربوط نیست.')
        else:
            registration = serializer.validated_data['registration']
            check_registration_access(request, registration)
        payment, redirect_url = bale.create_request(registration.pk)
        return Response({'payment': payment.pk, 'redirect_url': redirect_url, 'expires_at': payment.expires_at}, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=['post'], url_path='bale-inquire', permission_classes=[IsAdminUser])
    def bale_inquire(self, request, pk=None):
        payment = bale.inquire_payment(self.get_object().pk)
        return Response(self.get_serializer(payment).data)

    @extend_schema(request=None, responses=PaymentSerializer)
    @action(detail=True, methods=['post'], url_path='online-verify')
    def online_verify(self, request, pk=None):
        payment = services.verify_online(payment_id=self.get_object().pk)
        return Response(self.get_serializer(payment).data)
