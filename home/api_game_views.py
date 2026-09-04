"""JSON API for the mobile client, mirroring home/views.py's server-rendered
game flow (room lifecycle, betting round, reveal) endpoint-for-endpoint.

Deliberately reuses the same orchestration helpers and locking as the web
views (imported from .views) rather than reimplementing them, so both
clients share one source of truth for turn order, settlement, and
concurrency safety. See home/views.py for the HTML-rendering originals this
mirrors.

Where the web flow uses HTTP redirects as its state machine
(room -> betting_round -> final_reveal), these endpoints return a "phase"
field ("waiting" | "betting" | "reveal") computed from the same booleans,
so a JSON client can switch screens off data instead of redirects.
"""

import uuid

from django.contrib.auth.models import User
from django.db import transaction
from django.shortcuts import get_object_or_404
from rest_framework import status
from rest_framework.decorators import api_view
from rest_framework.response import Response

from .achievements import unlock as unlock_achievement
from .emotes import EMOTE_IDS
from .friends_views import accepted_friend_ids, friend_display
from .game_logic import (
    InvalidRaiseError,
    compute_side_pots,
    required_amount,
    resolve_raise,
    validate_boot_amount,
)
from .models import GameHistory, GameRoom, Player
from .serializers import PlayerSerializer
from .utils import deal_cards, evaluate_hand
from .views import (
    MAX_PLAYERS,
    _active_players,
    _advance_turn,
    _apply_settlement_stats,
    _attach_avatars,
    _latest_balance,
    _notify_room,
    _run_bot_turns,
)


def _get_room_or_404(room_code):
    return get_object_or_404(GameRoom, room_code=room_code)


def _ensure_player(room, user):
    """Create a Player for `user` in `room` if they don't have one and
    there's space. Mirrors the auto-join-on-visit in views.room()."""
    players = Player.objects.filter(room=room)
    current_player = players.filter(user=user).first()
    if not current_player and players.filter(is_spectator=False).count() < MAX_PLAYERS:
        current_player = Player.objects.create(
            room=room, user=user, is_bot=False, card=[],
            balance=_latest_balance(user, exclude_room=room))
        _notify_room(room.room_code, "player_joined")
        players = Player.objects.filter(room=room)
    return players, current_player


def _ensure_spectator(room, user):
    """Create a spectator Player for `user` in `room` if they don't have a
    Player row of any kind yet. Mirrors views.spectate."""
    current_player = Player.objects.filter(room=room, user=user).first()
    if not current_player:
        current_player = Player.objects.create(
            room=room, user=user, is_bot=False, is_spectator=True, card=[])
        _notify_room(room.room_code, "player_joined")
    return Player.objects.filter(room=room), current_player


def _start_game_side_effects(room, user):
    """Mirrors views.start_game: clears stale bots/anonymous players if the
    room isn't mid-round, then ensures `user` has a Player here."""
    if not room.game_started:
        Player.objects.filter(room=room, is_bot=True).delete()
        Player.objects.filter(room=room, user=None).delete()
    return _ensure_player(room, user)


def _maybe_deal(room, players):
    """If the room just filled up and hasn't started, deal a hand. Mirrors
    the transaction in views.room(). Returns True if it dealt this call."""
    seated = players.filter(is_spectator=False)
    if room.game_started or seated.count() < MAX_PLAYERS:
        return False

    dealt = False
    with transaction.atomic():
        room_locked = GameRoom.objects.select_for_update().get(pk=room.pk)
        if not room_locked.game_started:
            ordered_players = list(seated.order_by('id'))
            hands = deal_cards(len(ordered_players))
            for i, player in enumerate(ordered_players):
                player.card = hands[i]
                player.has_seen = False
                player.is_folded = False
                player.is_all_in = False
                player.bet_amount = 0
                player.save(update_fields=[
                    "card", "has_seen", "is_folded", "is_all_in", "bet_amount"])
            room_locked.game_started = True
            room_locked.current_stake = room_locked.boot_amount
            room_locked.turn_player = ordered_players[0]
            room_locked.save(update_fields=[
                "game_started", "current_stake", "turn_player"])
            dealt = True
    if dealt:
        _notify_room(room.room_code, "game_started")
        _run_bot_turns(room.room_code)
    return dealt


def _room_phase(room):
    room.refresh_from_db(fields=["game_started"])
    if not room.game_started:
        return "waiting"
    active = _active_players(room)
    return "reveal" if len(active) <= 1 else "betting"


def _room_payload(room, current_player, user):
    players = _attach_avatars(
        list(Player.objects.filter(room=room).order_by('id')), user)
    seated_count = sum(1 for p in players if not p.is_spectator)
    viewer_id = current_player.id if current_player else None
    already_in_room = {p.user_id for p in players if p.user_id}
    invitable_friends = [
        {"user_id": u.id, **friend_display(u)}
        for u in User.objects.filter(pk__in=accepted_friend_ids(user))
        if u.id not in already_in_room
    ]
    return {
        "room_code": room.room_code,
        "phase": _room_phase(room),
        "current_player_id": viewer_id,
        "waiting_for_more_players": seated_count < MAX_PLAYERS,
        "player_count": seated_count,
        "boot_amount": room.boot_amount,
        "players": PlayerSerializer(
            players, many=True, context={"viewer_player_id": viewer_id}).data,
        "invitable_friends": invitable_friends,
    }


@api_view(["POST"])
def create_room_api(request):
    try:
        boot_amount = validate_boot_amount(request.data.get("boot_amount"))
    except ValueError as exc:
        return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)

    room = GameRoom.objects.create(
        room_code=str(uuid.uuid4())[:8], game_started=False,
        boot_amount=boot_amount, current_stake=boot_amount)
    unlock_achievement(request.user, "host")
    players, current_player = _start_game_side_effects(room, request.user)
    _maybe_deal(room, players)
    return Response(
        _room_payload(room, current_player, request.user),
        status=status.HTTP_201_CREATED)


@api_view(["POST"])
def join_room_api(request):
    room_code = (request.data.get("room_code") or "").strip()
    room = GameRoom.objects.filter(room_code=room_code).first()
    if not room:
        return Response({"detail": "Room not found"}, status=status.HTTP_404_NOT_FOUND)

    players, current_player = _start_game_side_effects(room, request.user)
    _maybe_deal(room, players)
    return Response(_room_payload(room, current_player, request.user))


@api_view(["GET"])
def room_state_api(request, room_code):
    room = _get_room_or_404(room_code)
    players, current_player = _ensure_player(room, request.user)
    _maybe_deal(room, players)
    return Response(_room_payload(room, current_player, request.user))


@api_view(["POST"])
def add_bot_api(request, room_code):
    room = _get_room_or_404(room_code)
    if Player.objects.filter(room=room, is_spectator=False).count() < MAX_PLAYERS:
        Player.objects.create(room=room, is_bot=True, card=[])
        _notify_room(room_code, "player_joined")
    players, current_player = _ensure_player(room, request.user)
    _maybe_deal(room, players)
    return Response(_room_payload(room, current_player, request.user))


@api_view(["POST"])
def spectate_api(request):
    room_code = (request.data.get("room_code") or "").strip()
    room = GameRoom.objects.filter(room_code=room_code).first()
    if not room:
        return Response({"detail": "Room not found"}, status=status.HTTP_404_NOT_FOUND)

    _, current_player = _ensure_spectator(room, request.user)
    return Response(_room_payload(room, current_player, request.user))


@api_view(["POST"])
def reset_room_api(request, room_code):
    room = _get_room_or_404(room_code)
    for p in Player.objects.filter(room=room):
        p.total_score = 0
        p.score = 0
        p.card = []
        p.has_seen = False
        p.is_folded = False
        p.is_all_in = False
        p.bet_amount = 0
        p.save()

    room.game_started = False
    room.current_stake = room.boot_amount
    room.turn_player = None
    room.save(update_fields=["game_started", "current_stake", "turn_player"])
    _notify_room(room_code, "reset")

    players, current_player = _start_game_side_effects(room, request.user)
    _maybe_deal(room, players)
    return Response(_room_payload(room, current_player, request.user))


# ---- Betting round ----

def _betting_payload(room, user):
    room.refresh_from_db()
    all_players = list(Player.objects.filter(room=room).order_by('id'))
    viewer_row = next((p for p in all_players if p.user_id == user.id), None)
    if not viewer_row:
        return None

    if not room.game_started:
        return {"phase": "reveal", "room_code": room.room_code}

    active = _active_players(room)
    actionable = [p for p in active if not p.is_all_in]
    if len(active) <= 1 or len(actionable) <= 1:
        return {"phase": "reveal", "room_code": room.room_code}

    is_spectator = viewer_row.is_spectator
    seated = [p for p in all_players if not p.is_spectator]

    if is_spectator:
        is_my_turn = False
        my_required = 0
        can_show = False
        can_raise = False
    else:
        is_my_turn = (room.turn_player_id == viewer_row.id
                      and not viewer_row.is_folded and not viewer_row.is_all_in)
        my_required = required_amount(room.current_stake, viewer_row.has_seen)
        can_show = is_my_turn and len(active) == 2
        can_raise = is_my_turn and viewer_row.balance > my_required
    min_raise_to = room.current_stake * 2

    seated_display = _attach_avatars(seated, user)
    ctx = {"viewer_player_id": None if is_spectator else viewer_row.id}
    current_player = None if is_spectator else next(
        p for p in seated_display if p.id == viewer_row.id)
    turn_player = next((p for p in seated_display if p.id == room.turn_player_id), None)
    opponents = seated_display if is_spectator else [
        p for p in seated_display if p.id != viewer_row.id]

    return {
        "phase": "betting",
        "room_code": room.room_code,
        "current_stake": room.current_stake,
        "is_spectator": is_spectator,
        "is_my_turn": is_my_turn,
        "my_required": my_required,
        "can_show": can_show,
        "min_raise_to": min_raise_to,
        "can_raise": can_raise,
        "pot": sum(p.bet_amount for p in seated_display),
        "current_player": PlayerSerializer(current_player, context=ctx).data if current_player else None,
        "turn_player": PlayerSerializer(turn_player, context=ctx).data if turn_player else None,
        "opponents": PlayerSerializer(opponents, many=True, context=ctx).data,
    }


def _betting_response(room, user):
    payload = _betting_payload(room, user)
    if payload is None:
        return Response({"detail": "Not a player in this room"}, status=status.HTTP_403_FORBIDDEN)
    return Response(payload)


@api_view(["GET"])
def betting_state_api(request, room_code):
    room = _get_room_or_404(room_code)
    return _betting_response(room, request.user)


@api_view(["POST"])
def react_api(request, room_code):
    """Mirrors views.react -- see its docstring."""
    room = _get_room_or_404(room_code)
    emote_id = request.data.get("emote_id")
    if emote_id not in EMOTE_IDS:
        return Response({"detail": "unknown emote_id"}, status=status.HTTP_400_BAD_REQUEST)

    player = Player.objects.filter(room=room, user=request.user).first()
    if not player:
        return Response({"detail": "Not a player in this room"}, status=status.HTTP_403_FORBIDDEN)

    _notify_room(room_code, "reaction", data={"player_id": player.id, "emote_id": emote_id})
    return Response(status=status.HTTP_204_NO_CONTENT)


@api_view(["POST"])
def see_cards_api(request, room_code):
    room = _get_room_or_404(room_code)
    player = Player.objects.filter(room=room, user=request.user).first()
    if room.game_started and player and not player.is_folded and not player.has_seen:
        player.has_seen = True
        player.save(update_fields=["has_seen"])
        _notify_room(room_code, "player_saw_cards")
    return _betting_response(room, request.user)


@api_view(["POST"])
def chaal_api(request, room_code):
    room = _get_room_or_404(room_code)
    if room.game_started:
        ended_by_me = False
        with transaction.atomic():
            room_locked = GameRoom.objects.select_for_update().get(pk=room.pk)
            player = (Player.objects.select_for_update()
                      .filter(room=room, user=request.user).first())
            if (player and not player.is_folded and not player.is_all_in
                    and room_locked.turn_player_id == player.id):
                required = required_amount(room_locked.current_stake, player.has_seen)
                pay = min(required, player.balance)
                player.balance -= pay
                player.bet_amount += pay
                player.is_all_in = player.balance == 0
                player.save(update_fields=["balance", "bet_amount", "is_all_in"])
                _notify_room(room_code, "chaal")
                if _advance_turn(room_locked):
                    _notify_room(room_code, "reveal")
                    ended_by_me = True
        if not ended_by_me:
            _run_bot_turns(room_code)
    return _betting_response(room, request.user)


@api_view(["POST"])
def raise_api(request, room_code):
    """Mirrors views.raise_bet exactly -- see its docstring."""
    room = _get_room_or_404(room_code)
    if room.game_started:
        try:
            new_stake = int(request.data.get("new_stake"))
        except (TypeError, ValueError):
            return Response({"detail": "new_stake must be an integer"},
                             status=status.HTTP_400_BAD_REQUEST)

        ended_by_me = False
        with transaction.atomic():
            room_locked = GameRoom.objects.select_for_update().get(pk=room.pk)
            player = (Player.objects.select_for_update()
                      .filter(room=room, user=request.user).first())
            if (player and not player.is_folded and not player.is_all_in
                    and room_locked.turn_player_id == player.id):
                try:
                    pay, resulting_stake, is_all_in = resolve_raise(
                        room_locked.current_stake, player.has_seen,
                        new_stake, player.balance)
                except InvalidRaiseError as exc:
                    return Response({"detail": str(exc)},
                                     status=status.HTTP_400_BAD_REQUEST)

                player.balance -= pay
                player.bet_amount += pay
                player.is_all_in = is_all_in
                player.save(update_fields=["balance", "bet_amount", "is_all_in"])
                room_locked.current_stake = resulting_stake
                room_locked.save(update_fields=["current_stake"])
                _notify_room(room_code, "raise")
                if _advance_turn(room_locked):
                    _notify_room(room_code, "reveal")
                    ended_by_me = True
        if not ended_by_me:
            _run_bot_turns(room_code)
    return _betting_response(room, request.user)


@api_view(["POST"])
def fold_api(request, room_code):
    room = _get_room_or_404(room_code)
    if room.game_started:
        ended_by_me = False
        with transaction.atomic():
            room_locked = GameRoom.objects.select_for_update().get(pk=room.pk)
            player = (Player.objects.select_for_update()
                      .filter(room=room, user=request.user).first())
            if (player and not player.is_folded and not player.is_all_in
                    and room_locked.turn_player_id == player.id):
                player.is_folded = True
                player.save(update_fields=["is_folded"])
                _notify_room(room_code, "fold")
                if _advance_turn(room_locked):
                    _notify_room(room_code, "reveal")
                    ended_by_me = True
        if not ended_by_me:
            _run_bot_turns(room_code)
    return _betting_response(room, request.user)


@api_view(["POST"])
def show_api(request, room_code):
    room = _get_room_or_404(room_code)
    revealed = False
    if room.game_started:
        with transaction.atomic():
            room_locked = GameRoom.objects.select_for_update().get(pk=room.pk)
            player = (Player.objects.select_for_update()
                      .filter(room=room, user=request.user).first())
            active = _active_players(room_locked)
            if (player and not player.is_folded and not player.is_all_in
                    and len(active) == 2
                    and room_locked.turn_player_id == player.id):
                required = required_amount(room_locked.current_stake, player.has_seen)
                pay = min(required, player.balance)
                player.balance -= pay
                player.bet_amount += pay
                player.is_all_in = player.balance == 0
                player.save(update_fields=["balance", "bet_amount", "is_all_in"])
                _notify_room(room_code, "show")
                revealed = True
    if revealed:
        return Response({"phase": "reveal", "room_code": room.room_code})
    return _betting_response(room, request.user)


# ---- Reveal ----

@api_view(["GET"])
def reveal_api(request, room_code):
    room = _get_room_or_404(room_code)
    players = list(Player.objects.filter(room=room, is_spectator=False).order_by('id'))
    players = _attach_avatars(players, request.user)
    folded_ids = [p.id for p in players if p.is_folded]

    evaluated = []
    for p in players:
        if p.card and len(p.card) == 3 and not p.is_folded:
            rank_num, card_vals = evaluate_hand(p.card)
            evaluated.append((p, rank_num, card_vals))

    if not evaluated:
        return Response({"detail": "No completed round to reveal"},
                         status=status.HTTP_404_NOT_FOUND)

    # Split the pot into layers so a player who went all-in for less than
    # others staked can only win the portion they actually funded (see
    # game_logic.compute_side_pots) — mirrors views.final_reveal exactly.
    rank_by_id = {p.id: (-rank_num, card_vals) for p, rank_num, card_vals in evaluated}
    entries = [(p.id, p.bet_amount, p.is_folded, rank_by_id.get(p.id)) for p in players]
    payouts = compute_side_pots(entries)

    max_payout = max(payouts.values())
    winner_player = min(
        (p for p in players if payouts.get(p.id, 0) == max_payout),
        key=lambda p: p.id)

    # Settle exactly once per round — same double-checked locking as
    # views.final_reveal, so revisiting/refetching this endpoint after
    # settlement doesn't re-award the pot.
    if room.game_started:
        with transaction.atomic():
            room_locked = GameRoom.objects.select_for_update().get(pk=room.pk)
            if room_locked.game_started:
                for p, rank_num, card_vals in evaluated:
                    p.score = sum(card_vals)
                    p.total_score += p.score

                GameHistory.objects.create(
                    room=room, winner=winner_player, payouts=payouts)

                # Deliberately NOT resetting bet_amount/has_seen/is_folded/
                # is_all_in here -- see the matching comment in
                # views.final_reveal for why (the next deal already resets
                # them; doing it here too breaks repeat fetches of reveal).
                for p in players:
                    payout = payouts.get(p.id, 0)
                    p.balance += payout
                    _apply_settlement_stats(p, payout)
                    p.save(update_fields=[
                        "balance", "score", "total_score", "hands_played", "hands_won"])

                room_locked.game_started = False
                room_locked.current_stake = room_locked.boot_amount
                room_locked.turn_player = None
                room_locked.save(update_fields=[
                    "game_started", "current_stake", "turn_player"])
                room.game_started = False
        _notify_room(room.room_code, "settled")

    current_player = next((p for p in players if p.user_id == request.user.id), None)
    ctx = {"reveal_all": True}
    payout_list = sorted(
        ({"player_id": p.id, "amount": payouts.get(p.id, 0)} for p in players
         if payouts.get(p.id, 0) > 0),
        key=lambda x: -x["amount"])
    return Response({
        "room_code": room.room_code,
        "phase": "reveal",
        "winner": PlayerSerializer(winner_player, context=ctx).data,
        "payouts": payout_list,
        "players": PlayerSerializer(players, many=True, context=ctx).data,
        "folded_ids": folded_ids,
        "current_player_id": current_player.id if current_player else None,
        "evaluated": [
            {"player_id": p.id, "rank": rank_num, "score": sum(card_vals)}
            for p, rank_num, card_vals in evaluated
        ],
    })
