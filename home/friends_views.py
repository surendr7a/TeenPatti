"""Friends (shareable friend codes, not a search directory) + in-app room
invites. Ordinary CRUD-with-authorization-checks, not the pure betting
math game_logic.py is for -- validation lives inline here rather than
being forced into that module. Mirrors the web/API split used everywhere
else in this app; see home/api_friends_views.py for the JSON side."""

import uuid

from django.contrib.auth.decorators import login_required
from django.contrib.auth.models import User
from django.db import IntegrityError
from django.db.models import Q
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render

from .achievements import unlock as unlock_achievement
from .avatars import avatar_for
from .models import FriendCode, FriendRequest, GameRoom, PlayerProfile, RoomInvite


def get_or_create_friend_code(user):
    code_obj, _ = FriendCode.objects.get_or_create(
        user=user, defaults={"code": str(uuid.uuid4())[:8]})
    return code_obj.code


def friend_display(user):
    """Same nickname/avatar a player sees at the table, falling back to
    username/default avatar for a user who hasn't picked a profile yet."""
    profile = PlayerProfile.objects.filter(user=user, is_active=True).first()
    if profile:
        emoji, color = avatar_for(profile.avatar_model_id)
        return {"nickname": profile.nickname, "avatar_emoji": emoji, "avatar_color": color}
    emoji, color = avatar_for(None)
    return {"nickname": user.username, "avatar_emoji": emoji, "avatar_color": color}


def accepted_friend_ids(user):
    """User ids of everyone with an accepted friend request in either
    direction with `user`."""
    sent = FriendRequest.objects.filter(
        from_user=user, status=FriendRequest.ACCEPTED).values_list("to_user_id", flat=True)
    received = FriendRequest.objects.filter(
        to_user=user, status=FriendRequest.ACCEPTED).values_list("from_user_id", flat=True)
    return set(sent) | set(received)


def are_friends(user_a, user_b):
    return FriendRequest.objects.filter(status=FriendRequest.ACCEPTED).filter(
        Q(from_user=user_a, to_user=user_b) | Q(from_user=user_b, to_user=user_a)
    ).exists()


def pending_invites_for(user):
    return list(
        RoomInvite.objects.filter(to_user=user, consumed=False)
        .select_related("room", "from_user").order_by("-created_at"))


def resolve_friend_request(fr, action):
    """Apply accept/decline to a pending FriendRequest, unlocking the
    social_butterfly achievement for both sides on an accept. Shared by
    the web and API respond-to-request views."""
    fr.status = FriendRequest.ACCEPTED if action == "accept" else FriendRequest.DECLINED
    fr.save(update_fields=["status"])
    if action == "accept":
        unlock_achievement(fr.from_user, "social_butterfly")
        unlock_achievement(fr.to_user, "social_butterfly")


@login_required
def friends(request):
    error = None
    if request.method == "POST" and "add_by_code" in request.POST:
        code = request.POST.get("code", "").strip()
        target_code = FriendCode.objects.filter(code=code).first()
        if not target_code:
            error = "No account found with that code."
        elif target_code.user_id == request.user.id:
            error = "That's your own code."
        else:
            try:
                FriendRequest.objects.create(from_user=request.user, to_user=target_code.user)
            except IntegrityError:
                error = "You've already sent a request to this person."

    my_code = get_or_create_friend_code(request.user)
    friend_ids = accepted_friend_ids(request.user)
    friends_list = [
        {"user_id": u.id, **friend_display(u)}
        for u in User.objects.filter(pk__in=friend_ids)
    ]
    incoming = FriendRequest.objects.filter(
        to_user=request.user, status=FriendRequest.PENDING).select_related("from_user")
    incoming_list = [
        {"id": r.id, **friend_display(r.from_user)}
        for r in incoming
    ]

    return render(request, "home/friends.html", {
        "my_code": my_code,
        "friends": friends_list,
        "incoming_requests": incoming_list,
        "error": error,
    })


@login_required
def respond_to_friend_request(request, request_id, action):
    if request.method != "POST" or action not in ("accept", "decline"):
        return HttpResponse(status=405)
    fr = get_object_or_404(
        FriendRequest, id=request_id, to_user=request.user, status=FriendRequest.PENDING)
    resolve_friend_request(fr, action)
    return redirect('friends')


@login_required
def invite_to_room(request, room_code):
    if request.method != "POST":
        return HttpResponse(status=405)
    room = get_object_or_404(GameRoom, room_code=room_code)
    to_user = get_object_or_404(User, pk=request.POST.get("to_user_id"))
    if not are_friends(request.user, to_user):
        return HttpResponse(status=403)
    RoomInvite.objects.create(room=room, from_user=request.user, to_user=to_user)
    return redirect('room', room_code=room_code)


@login_required
def accept_invite(request, invite_id):
    if request.method != "POST":
        return HttpResponse(status=405)
    invite = get_object_or_404(RoomInvite, id=invite_id, to_user=request.user, consumed=False)
    invite.consumed = True
    invite.save(update_fields=["consumed"])
    return redirect('start_game', room_code=invite.room.room_code)
