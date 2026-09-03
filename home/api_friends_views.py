"""JSON API for friends/invites, mirroring home/friends_views.py
endpoint-for-endpoint (see that module for the shared helpers this reuses:
get_or_create_friend_code, friend_display, accepted_friend_ids,
are_friends, pending_invites_for)."""

from django.contrib.auth.models import User
from django.db import IntegrityError
from rest_framework import status
from rest_framework.decorators import api_view
from rest_framework.response import Response

from .friends_views import (
    accepted_friend_ids,
    are_friends,
    friend_display,
    get_or_create_friend_code,
    pending_invites_for,
)
from .models import FriendCode, FriendRequest, GameRoom, RoomInvite


@api_view(["GET"])
def my_friend_code_api(request):
    return Response({"code": get_or_create_friend_code(request.user)})


@api_view(["POST"])
def add_friend_api(request):
    code = (request.data.get("code") or "").strip()
    target_code = FriendCode.objects.filter(code=code).first()
    if not target_code:
        return Response({"detail": "No account found with that code."},
                         status=status.HTTP_404_NOT_FOUND)
    if target_code.user_id == request.user.id:
        return Response({"detail": "That's your own code."},
                         status=status.HTTP_400_BAD_REQUEST)
    try:
        FriendRequest.objects.create(from_user=request.user, to_user=target_code.user)
    except IntegrityError:
        return Response({"detail": "You've already sent a request to this person."},
                         status=status.HTTP_400_BAD_REQUEST)
    return Response(status=status.HTTP_201_CREATED)


@api_view(["GET"])
def friend_requests_api(request):
    incoming = FriendRequest.objects.filter(
        to_user=request.user, status=FriendRequest.PENDING).select_related("from_user")
    return Response([
        {"id": r.id, "user_id": r.from_user_id, **friend_display(r.from_user)}
        for r in incoming
    ])


@api_view(["POST"])
def respond_to_friend_request_api(request, request_id, action):
    if action not in ("accept", "decline"):
        return Response({"detail": "invalid action"}, status=status.HTTP_400_BAD_REQUEST)
    fr = FriendRequest.objects.filter(
        id=request_id, to_user=request.user, status=FriendRequest.PENDING).first()
    if not fr:
        return Response({"detail": "request not found"}, status=status.HTTP_404_NOT_FOUND)
    fr.status = FriendRequest.ACCEPTED if action == "accept" else FriendRequest.DECLINED
    fr.save(update_fields=["status"])
    return Response({"ok": True})


@api_view(["GET"])
def friends_api(request):
    friend_ids = accepted_friend_ids(request.user)
    return Response([
        {"user_id": u.id, **friend_display(u)}
        for u in User.objects.filter(pk__in=friend_ids)
    ])


@api_view(["POST"])
def invite_to_room_api(request, room_code):
    room = GameRoom.objects.filter(room_code=room_code).first()
    if not room:
        return Response({"detail": "Room not found"}, status=status.HTTP_404_NOT_FOUND)
    to_user = User.objects.filter(pk=request.data.get("to_user_id")).first()
    if not to_user:
        return Response({"detail": "user not found"}, status=status.HTTP_404_NOT_FOUND)
    if not are_friends(request.user, to_user):
        return Response({"detail": "not friends with this user"},
                         status=status.HTTP_403_FORBIDDEN)
    RoomInvite.objects.create(room=room, from_user=request.user, to_user=to_user)
    return Response(status=status.HTTP_201_CREATED)


@api_view(["GET"])
def invites_api(request):
    return Response([
        {"id": inv.id, "room_code": inv.room.room_code, **friend_display(inv.from_user)}
        for inv in pending_invites_for(request.user)
    ])


@api_view(["POST"])
def accept_invite_api(request, invite_id):
    invite = RoomInvite.objects.filter(
        id=invite_id, to_user=request.user, consumed=False).select_related("room").first()
    if not invite:
        return Response({"detail": "invite not found"}, status=status.HTTP_404_NOT_FOUND)
    invite.consumed = True
    invite.save(update_fields=["consumed"])
    return Response({"room_code": invite.room.room_code})
