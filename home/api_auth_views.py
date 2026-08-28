import jwt
from rest_framework import status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework_simplejwt.tokens import RefreshToken
from social_core.exceptions import AuthException
from social_django.utils import load_strategy

from .auth0_mobile import MobileAuth0OAuth2
from .serializers import UserMeSerializer


@api_view(["POST"])
@permission_classes([AllowAny])
def auth0_token_api(request):
    """
    POST { "id_token": "<Auth0 ID token from the mobile app's native login>" }

    Verifies the token against Auth0 (same tenant as the web login) and
    runs it through the standard social-auth pipeline, so a user who has
    already logged in on the web lands on the exact same Django account.
    Returns JWTs for subsequent API calls.
    """
    id_token = request.data.get("id_token")
    if not id_token:
        return Response({"detail": "id_token is required"}, status=status.HTTP_400_BAD_REQUEST)

    strategy = load_strategy(request)
    backend = MobileAuth0OAuth2(strategy=strategy)

    try:
        user = backend.authenticate(
            request._request, backend=backend, strategy=strategy,
            response={"id_token": id_token})
    except jwt.PyJWTError:
        return Response({"detail": "Invalid or expired id_token"},
                         status=status.HTTP_401_UNAUTHORIZED)
    except AuthException as exc:
        return Response({"detail": str(exc)}, status=status.HTTP_401_UNAUTHORIZED)

    if not user:
        return Response({"detail": "Authentication failed"},
                         status=status.HTTP_401_UNAUTHORIZED)

    refresh = RefreshToken.for_user(user)
    return Response({
        "refresh": str(refresh),
        "access": str(refresh.access_token),
        "user": UserMeSerializer(user).data,
    })
