from datetime import timedelta

from django.db.models import Count, Sum
from django.db.models.functions import TruncDate
from django.utils import timezone
from drf_spectacular.utils import extend_schema
from rest_framework import serializers
from rest_framework.permissions import IsAdminUser
from rest_framework.response import Response
from rest_framework.views import APIView

from core.mixins import PrivateResponseMixin
from news.models import Article
from payments.models import Payment
from payments.serializers import PaymentSerializer
from programs.models import Program
from registrations.models import Registration


class OverviewCountsSerializer(serializers.Serializer):
    news = serializers.IntegerField()
    published_news = serializers.IntegerField()
    programs = serializers.IntegerField()
    open_programs = serializers.IntegerField()
    registrations = serializers.IntegerField()
    confirmed_registrations = serializers.IntegerField()
    pending_payments = serializers.IntegerField()
    approved_amount = serializers.CharField()


class RegistrationDaySerializer(serializers.Serializer):
    date = serializers.DateField()
    count = serializers.IntegerField()


class RecentRegistrationSerializer(serializers.ModelSerializer):
    program_title = serializers.CharField(source='program.title')

    class Meta:
        model = Registration
        fields = ['id', 'full_name', 'program_title', 'status', 'amount', 'created_at']


class OverviewSerializer(serializers.Serializer):
    counts = OverviewCountsSerializer()
    registration_days = RegistrationDaySerializer(many=True)
    recent_registrations = RecentRegistrationSerializer(many=True)
    pending_payments = PaymentSerializer(many=True)


class ManagementOverviewView(PrivateResponseMixin, APIView):
    permission_classes = [IsAdminUser]

    @extend_schema(responses=OverviewSerializer)
    def get(self, request):
        today = timezone.localdate()
        start = timezone.make_aware(timezone.datetime.combine(today - timedelta(days=6), timezone.datetime.min.time()))
        daily = dict(Registration.objects.filter(created_at__gte=start)
                     .annotate(day=TruncDate('created_at')).values('day').annotate(count=Count('id'))
                     .values_list('day', 'count'))
        pending_receipts = Payment.objects.filter(status=Payment.Status.PENDING,
            method=Payment.Method.CARD, receipt__gt='')
        counts = {
            'news': Article.objects.count(),
            'published_news': Article.objects.filter(status=Article.Status.PUBLISHED, published_at__lte=timezone.now()).count(),
            'programs': Program.objects.count(),
            'open_programs': Program.objects.filter(status=Program.Status.PUBLISHED, registration_enabled=True, registration_open=True)
                .exclude(registration_starts_at__gt=timezone.now()).exclude(registration_ends_at__lte=timezone.now()).count(),
            'registrations': Registration.objects.count(),
            'confirmed_registrations': Registration.objects.filter(status=Registration.Status.CONFIRMED).count(),
            'pending_payments': pending_receipts.count(),
            'approved_amount': str(Payment.objects.filter(status=Payment.Status.APPROVED).aggregate(total=Sum('amount'))['total'] or 0),
        }
        return Response({
            'counts': counts,
            'registration_days': [{'date': today - timedelta(days=offset), 'count': daily.get(today - timedelta(days=offset), 0)} for offset in range(6, -1, -1)],
            'recent_registrations': RecentRegistrationSerializer(Registration.objects.select_related('program')[:5], many=True).data,
            'pending_payments': PaymentSerializer(pending_receipts.select_related('registration')[:5], many=True, context={'request': request}).data,
        })
