from rest_framework import status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response

from .avatars import AVATAR_CHOICES
from .emotes import EMOTE_CHOICES
from .models import PlayerProfile
from .serializers import PlayerProfileSerializer, UserMeSerializer

# Mobile login is handled by auth0_token_api (home/api_auth_views.py) —
# Auth0-created users have no usable Django password, so a username/password
# login here would never work for them.


@api_view(["GET"])
@permission_classes([AllowAny])
def avatars_api(request):
    """List the avatar choices (id/emoji/color) for the profile picker."""
    return Response([
        {"id": avatar_id, "emoji": emoji, "color": color}
        for avatar_id, emoji, color in AVATAR_CHOICES
    ])


@api_view(["GET"])
@permission_classes([AllowAny])
def emotes_api(request):
    """List the reaction emote choices for the in-room emote picker."""
    return Response([
        {"id": emote_id, "emoji": emoji}
        for emote_id, emoji in EMOTE_CHOICES
    ])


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
