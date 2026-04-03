from django.contrib.auth import authenticate
from rest_framework import status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework_simplejwt.tokens import RefreshToken

from .models import PlayerProfile
from .serializers import PlayerProfileSerializer, UserMeSerializer


@api_view(["POST"])
@permission_classes([AllowAny])
def login_api(request):
    """
    POST { "username": "", "password": "" }
    Returns JWT for React Native.
    """
    username = request.data.get("username")
    password = request.data.get("password")

    user = authenticate(username=username, password=password)
    if not user:
        return Response({"detail": "Invalid credentials"}, status=status.HTTP_401_UNAUTHORIZED)

    refresh = RefreshToken.for_user(user)
    return Response({"refresh": str(refresh), "access": str(refresh.access_token)})


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def me_api(request):
    return Response(UserMeSerializer(request.user).data)


@api_view(["GET", "POST"])
@permission_classes([IsAuthenticated])
def profiles_api(request):
    """
    GET -> list profiles
    POST -> create profile
    """
    if request.method == "GET":
        qs = PlayerProfile.objects.filter(user=request.user).order_by("-created_at")
        return Response(PlayerProfileSerializer(qs, many=True).data)

    nickname = (request.data.get("nickname") or "").strip()
    if not nickname:
        return Response({"detail": "nickname is required"}, status=400)

    avatar_model_id = request.data.get("avatar_model_id", "default_avatar_1")
    cosmetics = request.data.get("cosmetics", {})

    has_any = PlayerProfile.objects.filter(user=request.user).exists()

    profile = PlayerProfile.objects.create(
        user=request.user,
        nickname=nickname,
        avatar_model_id=avatar_model_id,
        cosmetics=cosmetics,
        is_active=(not has_any),
    )
    return Response(PlayerProfileSerializer(profile).data, status=201)


@api_view(["POST"])
@permission_classes([IsAuthenticated])
def set_active_profile_api(request):
    """
    POST { "profile_id": 1 }
    """
    pid = request.data.get("profile_id")
    if not pid:
        return Response({"detail": "profile_id is required"}, status=400)

    profile = PlayerProfile.objects.filter(id=pid, user=request.user).first()
    if not profile:
        return Response({"detail": "profile not found"}, status=404)

    PlayerProfile.objects.filter(user=request.user, is_active=True).update(is_active=False)
    profile.is_active = True
    profile.save(update_fields=["is_active"])

    return Response({"ok": True, "active_profile": PlayerProfileSerializer(profile).data})
