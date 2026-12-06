from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from drf_spectacular.utils import extend_schema, OpenApiTypes


@extend_schema(responses=OpenApiTypes.OBJECT)
@api_view(['GET'])
@permission_classes([AllowAny])
def api_home(request):
    return Response({
        'name': 'Kanoon Marefat API', 'version': 'v1',
        'api': '/api/v1/', 'docs': '/api/docs/', 'admin': '/admin/',
    })
