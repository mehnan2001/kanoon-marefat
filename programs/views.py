from django.db.models import Count, Q, F, Case, When, Value, CharField, IntegerField
from django.utils import timezone
from django.db.models.deletion import ProtectedError
from drf_spectacular.utils import extend_schema
from rest_framework import viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import ValidationError
from rest_framework.permissions import IsAdminUser, AllowAny
from rest_framework.response import Response

from core.permissions import StaffWritePublicRead
from .models import Program
from .serializers import ProgramSerializer, FormFieldSerializer, FormDefinitionWriteSerializer, AgeCheckSerializer, AgeCheckResultSerializer
from .form_fields import save_form_fields
from rest_framework import serializers
from rest_framework.pagination import PageNumberPagination


class ProgramPagination(PageNumberPagination):
    page_size = 20
    page_size_query_param = 'page_size'
    max_page_size = 20


class CatalogFacetsSerializer(serializers.Serializer):
    categories = serializers.ListField(child=serializers.CharField())


class ProgramViewSet(viewsets.ModelViewSet):
    @extend_schema(request=AgeCheckSerializer,responses=AgeCheckResultSerializer)
    @action(detail=True,methods=['post'],url_path='validate-age',permission_classes=[AllowAny])
    def validate_age(self,request,pk=None):
        from .eligibility import check_birth_date
        program=self.get_object()
        serializer=AgeCheckSerializer(data=request.data); serializer.is_valid(raise_exception=True)
        group=serializer.validated_data.get('registration_group','')
        if program.capacity_mode=='segmented':
            allowed=[key for key in ['women','men'] if getattr(program,key+'_enabled')]
            group=group or (allowed[0] if len(allowed)==1 else '')
            if group not in allowed:
                raise ValidationError({'birth_date':'ابتدا گروه ثبت‌نام را انتخاب کنید.'})
        try:
            return Response({'date':check_birth_date(program,serializer.validated_data['birth_date'],group)})
        except (ValueError,OverflowError) as exc:
            raise ValidationError({'birth_date':str(exc)})

    pagination_class = ProgramPagination
    serializer_class = ProgramSerializer
    permission_classes = [StaffWritePublicRead]
    search_fields = ['title', 'description', 'category']

    def get_queryset(self):
        now = timezone.now()
        queryset = Program.objects.prefetch_related('fields').annotate(
            women_count=Count('registrations',filter=~Q(registrations__status='cancelled') & Q(registrations__registration_group='women')),
            men_count=Count('registrations',filter=~Q(registrations__status='cancelled') & Q(registrations__registration_group='men')),
            active_registration_count=Count('registrations', filter=~Q(registrations__status='cancelled'))).order_by('-created_at', '-id')
        if not self.request.user.is_staff:
            queryset = queryset.filter(status=Program.Status.PUBLISHED)
        kind = self.request.query_params.get('kind')
        if kind:
            queryset = queryset.filter(kind=kind)
        past = Q(kind__in=['camp', 'event'], starts_at__lte=now)
        queryset = queryset.annotate(registration_state_code=Case(
            When(registration_enabled=False,then=Value('informational')),
            When(past, then=Value('past')),
            When(~Q(status='published') | Q(registration_open=False), then=Value('closed')),
            When(registration_starts_at__gt=now, then=Value('not_started')),
            When(registration_ends_at__lte=now, then=Value('ended')),
            When(capacity_mode='shared',capacity__isnull=False, active_registration_count__gte=F('capacity'), then=Value('full')),
            When(Q(capacity_mode='segmented') & (Q(women_enabled=False)|Q(women_capacity__isnull=True)|Q(women_count__gte=F('women_capacity'))) & (Q(men_enabled=False)|Q(men_capacity__isnull=True)|Q(men_count__gte=F('men_capacity'))),then=Value('full')),
            default=Value('open'), output_field=CharField()))
        if self.request.query_params.get('upcoming') == 'true':
            queryset = queryset.filter(status=Program.Status.PUBLISHED, starts_at__gt=timezone.now()).order_by('starts_at', 'id')
        if self.request.query_params.get('status'):
            queryset = queryset.filter(status=self.request.query_params['status'])
        category = self.request.query_params.get('category')
        if category:
            queryset = queryset.filter(category=category)
        state = self.request.query_params.get('registration')
        if state:
            if state not in ['open','closed','full','ended','not_started','past','informational']:
                raise ValidationError({'registration': 'وضعیت ثبت‌نام معتبر نیست.'})
            queryset = queryset.filter(registration_state_code=state)
        period = self.request.query_params.get('period')
        if period == 'upcoming':
            queryset = queryset.filter(starts_at__gt=now)
        elif period == 'past':
            queryset = queryset.filter(starts_at__lte=now)
        elif period == 'unscheduled':
            queryset = queryset.filter(starts_at__isnull=True)
        elif period:
            raise ValidationError({'period': 'بازه زمانی معتبر نیست.'})
        sort = self.request.query_params.get('sort')
        if sort == 'soonest':
            # Future events first, then undated items, then most recent past.
            queryset = queryset.annotate(time_bucket=Case(
                When(starts_at__gt=now,then=Value(0)),When(starts_at__isnull=True,then=Value(1)),
                default=Value(2),output_field=IntegerField()),
                future_time=Case(When(starts_at__gt=now,then=F('starts_at'))),
                past_time=Case(When(starts_at__lte=now,then=F('starts_at')))
            ).order_by('time_bucket','future_time','-past_time','id')
        elif sort == 'newest':
            queryset = queryset.order_by('-created_at','-id')
        elif sort == 'price':
            queryset = queryset.order_by('price','id')
        elif sort:
            raise ValidationError({'sort': 'ترتیب نمایش معتبر نیست.'})
        return queryset

    def get_serializer_context(self):
        context = super().get_serializer_context()
        if self.action == 'list':
            context['nearest_program_id'] = self.filter_queryset(self.get_queryset()).filter(
                status='published', starts_at__gt=timezone.now()).order_by('starts_at','id').values_list('id',flat=True).first()
        return context

    @extend_schema(responses=CatalogFacetsSerializer)
    @action(detail=False, methods=['get'])
    def facets(self, request):
        queryset = Program.objects.filter(status='published')
        if request.query_params.get('kind'):
            queryset = queryset.filter(kind=request.query_params['kind'])
        return Response({'categories':list(queryset.exclude(category='').order_by('category').values_list('category',flat=True).distinct())})

    def perform_destroy(self, instance):
        try:
            instance.delete()
        except ProtectedError:
            raise ValidationError('این برنامه ثبت‌نام دارد؛ آن را بایگانی کنید.')

    @extend_schema(request=FormDefinitionWriteSerializer, responses=FormFieldSerializer(many=True))
    @action(detail=True, methods=['put'], permission_classes=[IsAdminUser], url_path='form-fields')
    def form_fields(self, request, pk=None):
        # Accept the old array shape for non-deleting saves. Existing fields
        # still require their IDs; omission can never delete a field.
        payload = {'fields': request.data} if isinstance(request.data, list) else request.data
        serializer = FormDefinitionWriteSerializer(data=payload)
        serializer.is_valid(raise_exception=True)
        program = self.get_object()
        fields = save_form_fields(program_id=program.pk, **serializer.validated_data)
        return Response(FormFieldSerializer(fields, many=True).data)
