from datetime import date
from django.utils import timezone
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework.permissions import AllowAny
from rest_framework import serializers
from drf_spectacular.utils import extend_schema
from .prayer import times_for

class PrayerEventSerializer(serializers.Serializer):
    key = serializers.CharField()
    label = serializers.CharField()
    time = serializers.CharField()
    at = serializers.DateTimeField()

class PrayerDaySerializer(serializers.Serializer):
    date = serializers.DateField()
    city = serializers.CharField()
    timezone = serializers.CharField()
    method = serializers.CharField()
    latitude = serializers.FloatField()
    longitude = serializers.FloatField()
    events = PrayerEventSerializer(many=True)
    next_fajr = PrayerEventSerializer()

class PrayerTimesView(APIView):
    permission_classes = [AllowAny]
    @extend_schema(responses=PrayerDaySerializer)
    def get(self, request):
        value = request.query_params.get('date')
        try:
            day = date.fromisoformat(value) if value else timezone.localdate()
            if not 1900 <= day.year <= 2100:
                raise ValueError
        except ValueError:
            return Response({'detail': 'تاریخ نامعتبر است.'}, status=400)
        return Response(times_for(day))
