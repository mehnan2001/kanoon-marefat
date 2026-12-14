from datetime import timedelta

from django.db.models import Count, Sum, Q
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
from registrations.participant_filters import with_states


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


class RegistrationProgramCardSerializer(serializers.ModelSerializer):
    registration_state = serializers.SerializerMethodField()
    remaining_capacity = serializers.SerializerMethodField()
    group_capacities = serializers.SerializerMethodField()
    class Meta:
        model = Program
        fields = ['id','title','poster','starts_at','status','registration_enabled','registration_open','capacity','capacity_mode','registration_state','remaining_capacity','group_capacities']
    def get_registration_state(self,obj):
        from programs.serializers import ProgramSerializer
        return ProgramSerializer(obj,context=self.context).get_registration_state(obj)
    def get_remaining_capacity(self,obj):
        from programs.serializers import ProgramSerializer
        return ProgramSerializer(obj,context=self.context).get_remaining_capacity(obj)
    def get_group_capacities(self,obj):
        from programs.capacity import group_capacities
        return group_capacities(obj) if obj.registration_enabled and obj.capacity_mode=='segmented' else {}


class RegistrationProgramsView(PrivateResponseMixin, APIView):
    permission_classes = [IsAdminUser]
    def get(self, request):
        scope=with_states(Registration.objects.all())
        grouped=scope.values('program_id').annotate(
            total=Count('pk'), initial=Count('pk',filter=Q(management_stat='initial')),
            awaiting_payment=Count('pk',filter=Q(management_stat='awaiting_payment')),
            receipt_review=Count('pk',filter=Q(management_stat='receipt_review')),
            approved=Count('pk',filter=Q(management_stat='approved')),
            needs_correction=Count('pk',filter=Q(management_stat='needs_correction')),
            closed=Count('pk',filter=Q(management_stat='closed')),
            other=Count('pk',filter=Q(management_stat='other')))
        stats={row['program_id']:row for row in grouped}
        programs=Program.objects.all().annotate(active_registration_count=Count('registrations',filter=~Q(registrations__status='cancelled'))).order_by('-created_at','-id')
        query=request.query_params.get('search','').strip()
        if query: programs=programs.filter(title__icontains=query)
        data=[]
        for program in programs:
            row=stats.get(program.pk,{'total':0,'initial':0,'awaiting_payment':0,'receipt_review':0,'approved':0,'needs_correction':0,'closed':0,'other':0})
            row={key:int(value or 0) for key,value in row.items() if key != 'program_id'}
            row['action_required']=row['initial']+row['receipt_review']+row['needs_correction']+row['other']
            data.append({'program':RegistrationProgramCardSerializer(program,context={'request':request}).data,'stats':row})
        return Response({'results':data,'count':len(data)})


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
