from rest_framework import status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response

from .achievements import achievements_for
from .avatars import AVATAR_CHOICES
from .daily_bonus import claim_daily_bonus
from .emotes import EMOTE_CHOICES
from .hand_history import hand_history_for
from .leaderboard import compute_leaderboard
from .models import Player, PlayerProfile
from .push import register_device_token, unregister_device_token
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


@api_view(["GET"])
def leaderboard_api(request):
    return Response(compute_leaderboard())


@api_view(["GET"])
def achievements_api(request):
    return Response(achievements_for(request.user))


@api_view(["GET"])
def hand_history_api(request):
    return Response(hand_history_for(request.user))


@api_view(["POST"])
def register_device_token_api(request):
    """Mobile-only: register an Expo push token so home.push.notify_turn
    can reach this device. See home/push.py."""
    token = (request.data.get("token") or "").strip()
    if not token:
        return Response({"detail": "token is required"}, status=status.HTTP_400_BAD_REQUEST)
    register_device_token(request.user, token)
    return Response({"ok": True})


@api_view(["POST"])
def unregister_device_token_api(request):
    token = (request.data.get("token") or "").strip()
    if token:
        unregister_device_token(request.user, token)
    return Response({"ok": True})


@api_view(["POST"])
def daily_bonus_api(request):
    """Mirrors views.add_coins -- see home/daily_bonus.py for the shared
    streak logic."""
    profile = PlayerProfile.objects.filter(user=request.user, is_active=True).first()
    if not profile:
        return Response({"detail": "No active profile"}, status=status.HTTP_400_BAD_REQUEST)

    player = Player.objects.filter(user=request.user).order_by('-id').first()
    bonus, streak_count, already_claimed = claim_daily_bonus(profile, player)
    return Response({
        "bonus": bonus,
        "streak_count": streak_count,
        "already_claimed": already_claimed,
        "balance": player.balance if player else None,
    })
