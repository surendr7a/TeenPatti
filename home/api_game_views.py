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

from django.db import transaction
from django.shortcuts import get_object_or_404
from rest_framework import status
from rest_framework.decorators import api_view
from rest_framework.response import Response

from .game_logic import required_amount
from .models import GameHistory, GameRoom, Player
from .serializers import PlayerSerializer
from .utils import deal_cards, evaluate_hand
from .views import (
    MAX_PLAYERS,
    MIN_BET,
    _active_players,
    _advance_turn,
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
    if not current_player and players.count() < MAX_PLAYERS:
        current_player = Player.objects.create(
            room=room, user=user, is_bot=False, card=[],
            balance=_latest_balance(user, exclude_room=room))
        _notify_room(room.room_code, "player_joined")
        players = Player.objects.filter(room=room)
    return players, current_player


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
    if room.game_started or players.count() < MAX_PLAYERS:
        return False

    dealt = False
    with transaction.atomic():
        room_locked = GameRoom.objects.select_for_update().get(pk=room.pk)
        if not room_locked.game_started:
            hands = deal_cards(players.count())
            ordered_players = list(players.order_by('id'))
            for i, player in enumerate(ordered_players):
                player.card = hands[i]
                player.has_seen = False
                player.is_folded = False
                player.bet_amount = 0
                player.save(update_fields=[
                    "card", "has_seen", "is_folded", "bet_amount"])
            room_locked.game_started = True
            room_locked.current_stake = MIN_BET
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
    viewer_id = current_player.id if current_player else None
    return {
        "room_code": room.room_code,
        "phase": _room_phase(room),
        "current_player_id": viewer_id,
        "waiting_for_more_players": len(players) < MAX_PLAYERS,
        "player_count": len(players),
        "players": PlayerSerializer(
            players, many=True, context={"viewer_player_id": viewer_id}).data,
    }


@api_view(["POST"])
def create_room_api(request):
    room = GameRoom.objects.create(
        room_code=str(uuid.uuid4())[:8], game_started=False)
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
    if Player.objects.filter(room=room).count() < MAX_PLAYERS:
        Player.objects.create(room=room, is_bot=True, card=[])
        _notify_room(room_code, "player_joined")
    players, current_player = _ensure_player(room, request.user)
    _maybe_deal(room, players)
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
        p.bet_amount = 0
        p.save()

    room.game_started = False
    room.current_stake = MIN_BET
    room.turn_player = None
    room.save(update_fields=["game_started", "current_stake", "turn_player"])
    _notify_room(room_code, "reset")

    players, current_player = _start_game_side_effects(room, request.user)
    _maybe_deal(room, players)
    return Response(_room_payload(room, current_player, request.user))


# ---- Betting round ----

def _betting_payload(room, user):
    room.refresh_from_db()
    players = Player.objects.filter(room=room).order_by('id')
    current_player = players.filter(user=user).first()
    if not current_player:
        return None

    if not room.game_started:
        return {"phase": "reveal", "room_code": room.room_code}

    active = _active_players(room)
    if len(active) <= 1:
        return {"phase": "reveal", "room_code": room.room_code}

    is_my_turn = room.turn_player_id == current_player.id and not current_player.is_folded
    my_required = required_amount(room.current_stake, current_player.has_seen)
    can_show = is_my_turn and len(active) == 2

    players_list = _attach_avatars(list(players), user)
    viewer = next(p for p in players_list if p.id == current_player.id)
    turn_player = next((p for p in players_list if p.id == room.turn_player_id), None)
    opponents = [p for p in players_list if p.id != current_player.id]
    ctx = {"viewer_player_id": current_player.id}

    return {
        "phase": "betting",
        "room_code": room.room_code,
        "current_stake": room.current_stake,
        "is_my_turn": is_my_turn,
        "my_required": my_required,
        "can_show": can_show,
        "pot": sum(p.bet_amount for p in players_list),
        "current_player": PlayerSerializer(viewer, context=ctx).data,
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
            if (player and not player.is_folded
                    and room_locked.turn_player_id == player.id):
                required = required_amount(room_locked.current_stake, player.has_seen)
                pay = min(required, player.balance)
                player.balance -= pay
                player.bet_amount += pay
                player.save(update_fields=["balance", "bet_amount"])
                _notify_room(room_code, "chaal")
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
            if (player and not player.is_folded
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
            if (player and not player.is_folded and len(active) == 2
                    and room_locked.turn_player_id == player.id):
                required = required_amount(room_locked.current_stake, player.has_seen)
                pay = min(required, player.balance)
                player.balance -= pay
                player.bet_amount += pay
                player.save(update_fields=["balance", "bet_amount"])
                _notify_room(room_code, "show")
                revealed = True
    if revealed:
        return Response({"phase": "reveal", "room_code": room.room_code})
    return _betting_response(room, request.user)


# ---- Reveal ----

@api_view(["GET"])
def reveal_api(request, room_code):
    room = _get_room_or_404(room_code)
    players = list(Player.objects.filter(room=room).order_by('id'))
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

    winner_player, *_ = max(evaluated, key=lambda x: (-x[1], x[2]))

    # Settle exactly once per round — same double-checked locking as
    # views.final_reveal, so revisiting/refetching this endpoint after
    # settlement doesn't re-award the pot.
    if room.game_started:
        with transaction.atomic():
            room_locked = GameRoom.objects.select_for_update().get(pk=room.pk)
            if room_locked.game_started:
                pot = sum(p.bet_amount for p in players)
                for p, rank_num, card_vals in evaluated:
                    p.score = sum(card_vals)
                    p.total_score += p.score
                winner_player.balance += pot

                GameHistory.objects.create(room=room, winner=winner_player)

                for p in players:
                    p.bet_amount = 0
                    p.has_seen = False
                    p.is_folded = False
                    p.save()

                room_locked.game_started = False
                room_locked.current_stake = MIN_BET
                room_locked.turn_player = None
                room_locked.save(update_fields=[
                    "game_started", "current_stake", "turn_player"])
                room.game_started = False
        _notify_room(room.room_code, "settled")

    current_player = next((p for p in players if p.user_id == request.user.id), None)
    ctx = {"reveal_all": True}
    return Response({
        "room_code": room.room_code,
        "phase": "reveal",
        "winner": PlayerSerializer(winner_player, context=ctx).data,
        "players": PlayerSerializer(players, many=True, context=ctx).data,
        "folded_ids": folded_ids,
        "current_player_id": current_player.id if current_player else None,
        "evaluated": [
            {"player_id": p.id, "rank": rank_num, "score": sum(card_vals)}
            for p, rank_num, card_vals in evaluated
        ],
    })
