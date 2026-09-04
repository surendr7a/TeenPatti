import urllib.parse
import uuid

from asgiref.sync import async_to_sync
from channels.layers import get_channel_layer
from django.conf import settings
from django.contrib.auth import logout as django_logout
from django.contrib.auth.decorators import login_required
from django.contrib.auth.models import User
from django.db import transaction
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from social_django.utils import psa

from .achievements import achievements_for, unlock as unlock_achievement
from .avatars import AVATAR_CHOICES, avatar_for
from .daily_bonus import claim_daily_bonus
from .emotes import EMOTE_CHOICES, EMOTE_IDS
from .hand_history import hand_history_for
from .leaderboard import compute_leaderboard
from .friends_views import accepted_friend_ids, friend_display, pending_invites_for
from .push import notify_turn
from .game_logic import (
    bot_decision,
    compute_side_pots,
    next_active_player_id,
    required_amount,
    resolve_raise,
    InvalidRaiseError,
    validate_boot_amount,
)
from .models import GameHistory, GameRoom, Player, PlayerProfile
from .utils import deal_cards, evaluate_hand

STARTING_BALANCE = 200
MAX_PLAYERS = 3


def _attach_avatars(players, request_user):
    """Annotate each Player with .display_name/.avatar_emoji/.avatar_color
    from their owner's active PlayerProfile, falling back to the default
    avatar and username/'Bot N' when no profile has been chosen yet."""
    user_ids = [p.user_id for p in players if p.user_id]
    profiles = {
        pr.user_id: pr for pr in
        PlayerProfile.objects.filter(user_id__in=user_ids, is_active=True)
    }
    for i, p in enumerate(players):
        profile = profiles.get(p.user_id)
        if p.is_bot:
            p.avatar_emoji, p.avatar_color = "🤖", "#475569"
            p.display_name = f"Bot {i + 1}"
        elif profile:
            p.avatar_emoji, p.avatar_color = avatar_for(profile.avatar_model_id)
            p.display_name = profile.nickname
        else:
            p.avatar_emoji, p.avatar_color = avatar_for(None)
            p.display_name = p.user.username if p.user else "Guest"
    return players


@login_required
def choose_avatar(request):
    profile = PlayerProfile.objects.filter(user=request.user, is_active=True).first()

    if request.method == "POST":
        nickname = (request.POST.get("nickname") or "").strip()[:30]
        avatar_model_id = request.POST.get("avatar_model_id", AVATAR_CHOICES[0][0])
        if nickname and any(a[0] == avatar_model_id for a in AVATAR_CHOICES):
            PlayerProfile.objects.filter(user=request.user, is_active=True).update(is_active=False)
            PlayerProfile.objects.update_or_create(
                user=request.user, nickname=nickname,
                defaults={"avatar_model_id": avatar_model_id, "is_active": True},
            )
            return redirect('lobby')

    return render(request, "home/choose_avatar.html", {
        "avatars": AVATAR_CHOICES,
        "current_profile": profile,
    })


def _notify_room(room_code, event="update", data=None):
    """Push a lightweight event to everyone connected to this room via
    WebSocket (see home/consumers.py) so other players see changes without
    polling. `data` is optional small extra payload (e.g. a reaction's
    emote/player) — most events still just carry a bare event name, which
    clients treat as "something changed, go refetch"."""
    layer = get_channel_layer()
    if layer is None:
        return
    async_to_sync(layer.group_send)(
        f"room_{room_code}", {"type": "room.update", "event": event, "data": data or {}})


def home(request):
    return render(request, "home/index.html")


def dashboard(request):
    return render(request, "home/dashboard.html")


@login_required
def leaderboard(request):
    return render(request, "home/leaderboard.html", {
        "rows": compute_leaderboard(),
        "achievements": achievements_for(request.user),
    })


@login_required
def hand_history(request):
    return render(request, "home/hand_history.html", {
        "hands": hand_history_for(request.user),
    })


@login_required
def add_coins(request):
    """Claim today's daily login bonus (was an unconditional +100 dev
    button; see home/daily_bonus.py for the streak logic)."""
    profile = PlayerProfile.objects.filter(user=request.user, is_active=True).first()
    if profile:
        player = Player.objects.filter(user=request.user).order_by('-id').first()
        claim_daily_bonus(profile, player)
    return redirect('lobby')


def lobby(request):
    boot_amount_error = None
    if request.method == "POST":
        if 'create' in request.POST:
            try:
                boot_amount = validate_boot_amount(request.POST.get("boot_amount"))
            except ValueError as exc:
                boot_amount_error = str(exc)
            else:
                room = GameRoom.objects.create(
                    room_code=str(uuid.uuid4())[:8], game_started=False,
                    boot_amount=boot_amount, current_stake=boot_amount)
                if request.user.is_authenticated:
                    unlock_achievement(request.user, "host")
                return redirect('start_game', room_code=room.room_code)
        elif 'join' in request.POST:
            code = request.POST.get("room_code", "").strip()
            if code and GameRoom.objects.filter(room_code=code).exists():
                return redirect('start_game', room_code=code)
        elif 'spectate' in request.POST:
            code = request.POST.get("spectate_room_code", "").strip()
            if code and GameRoom.objects.filter(room_code=code).exists():
                return redirect('spectate', room_code=code)

    current_profile = None
    invites = []
    can_claim_daily_bonus = False
    streak_count = 0
    if request.user.is_authenticated:
        current_profile = PlayerProfile.objects.filter(
            user=request.user, is_active=True).first()
        if current_profile:
            current_profile.avatar_emoji, _ = avatar_for(current_profile.avatar_model_id)
            can_claim_daily_bonus = current_profile.last_claimed_at != timezone.localdate()
            streak_count = current_profile.streak_count
        invites = [
            {"id": inv.id, "room_code": inv.room.room_code, **friend_display(inv.from_user)}
            for inv in pending_invites_for(request.user)
        ]

    return render(request, "home/lobby.html", {
        "current_profile": current_profile,
        "boot_amount_error": boot_amount_error,
        "invites": invites,
        "can_claim_daily_bonus": can_claim_daily_bonus,
        "streak_count": streak_count,
    })


def _latest_balance(user, exclude_room=None):
    """Carry a user's balance over from their most recent Player row."""
    qs = Player.objects.filter(user=user)
    if exclude_room is not None:
        qs = qs.exclude(room=exclude_room)
    old_player = qs.order_by('-id').first()
    return old_player.balance if old_player else STARTING_BALANCE


@login_required
def start_game(request, room_code):
    room = get_object_or_404(GameRoom, room_code=room_code)

    # Never reset a game that is already in progress — previously any
    # visitor hitting /start/<code>/ could wipe bots mid-game.
    if not room.game_started:
        Player.objects.filter(room=room, is_bot=True).delete()
        Player.objects.filter(room=room, user=None).delete()

    if not Player.objects.filter(room=room, user=request.user).exists():
        Player.objects.create(
            room=room,
            user=request.user,
            is_bot=False,
            card=[],
            balance=_latest_balance(request.user, exclude_room=room),
        )
        _notify_room(room.room_code, "player_joined")

    return redirect('room', room_code=room.room_code)


@login_required
def spectate(request, room_code):
    room = get_object_or_404(GameRoom, room_code=room_code)
    if not Player.objects.filter(room=room, user=request.user).exists():
        Player.objects.create(
            room=room, user=request.user, is_bot=False, is_spectator=True, card=[])
        _notify_room(room.room_code, "player_joined")
    return redirect('room', room_code=room.room_code)


@login_required
def room(request, room_code):
    room = get_object_or_404(GameRoom, room_code=room_code)
    players = Player.objects.filter(room=room)

    current_player = players.filter(user=request.user).first()

    seated = players.filter(is_spectator=False)
    if not current_player and seated.count() < MAX_PLAYERS:
        current_player = Player.objects.create(
            room=room,
            user=request.user,
            is_bot=False,
            card=[],
            balance=_latest_balance(request.user, exclude_room=room),
        )
        players = Player.objects.filter(room=room)
        seated = players.filter(is_spectator=False)
        _notify_room(room.room_code, "player_joined")

    waiting_for_more_players = seated.count() < MAX_PLAYERS

    if room.game_started:
        return redirect('betting_round', room_code=room.room_code)

    if not waiting_for_more_players:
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
            _run_bot_turns(room_code)
            return redirect('betting_round', room_code=room.room_code)

    already_in_room = {p.user_id for p in players if p.user_id}
    invitable_friends = [
        {"user_id": u.id, **friend_display(u)}
        for u in User.objects.filter(pk__in=accepted_friend_ids(request.user))
        if u.id not in already_in_room
    ]

    seated_display = _attach_avatars(list(seated), request.user)
    spectators_display = _attach_avatars(
        list(players.filter(is_spectator=True)), request.user)

    return render(request, "home/room.html", {
        "room_code": room.room_code,
        "players": seated_display,
        "spectators": spectators_display,
        "current_player": current_player,
        "waiting_for_more_players": waiting_for_more_players,
        "player_count": len(seated_display),
        "emotes": EMOTE_CHOICES,
        "invitable_friends": invitable_friends,
    })


def _active_players(room):
    return list(Player.objects.filter(
        room=room, is_folded=False, is_spectator=False).order_by('id'))


def _apply_settlement_stats(player, payout):
    """Update lifetime hands_played/hands_won + unlock achievements for one
    player. Called once per player inside the settle-exactly-once lock in
    final_reveal/reveal_api, so it runs exactly once per hand per player."""
    player.hands_played += 1
    if payout > 0:
        player.hands_won += 1
        if player.user_id:
            unlock_achievement(player.user, "first_win")
            if payout >= 100:
                unlock_achievement(player.user, "high_roller")


def _advance_turn(room):
    """Move the turn to the next player who can still act. Returns True if
    the round is over: either fold-out (<=1 non-folded player left, who
    may still need a showdown against all-in players) or nobody remains
    who can take another action (everyone left is folded or all-in)."""
    ordered_ids = list(
        Player.objects.filter(room=room, is_spectator=False)
        .order_by('id').values_list('id', flat=True))
    folded_ids = set(
        Player.objects.filter(room=room, is_folded=True, is_spectator=False)
        .values_list('id', flat=True))

    active_count = len(ordered_ids) - len(folded_ids)
    if active_count <= 1:
        return True

    all_in_ids = set(
        Player.objects.filter(room=room, is_all_in=True, is_spectator=False)
        .values_list('id', flat=True))
    actionable_skip = folded_ids | all_in_ids
    actionable_count = len(ordered_ids) - len(actionable_skip)
    if actionable_count <= 1:
        return True

    next_id = next_active_player_id(ordered_ids, actionable_skip, room.turn_player_id)
    room.turn_player_id = next_id
    room.save(update_fields=["turn_player"])

    next_player = Player.objects.filter(id=next_id, is_bot=False).first()
    if next_player and next_player.user_id:
        notify_turn(next_player.user, room.room_code)

    return False


def _run_bot_turns(room_code):
    """Advance the turn through any consecutive bot players, having each
    one act automatically. Returns True if the round ended (settled)."""
    while True:
        room = GameRoom.objects.select_related('turn_player').get(room_code=room_code)
        if not room.game_started or room.turn_player is None or not room.turn_player.is_bot:
            return False

        bot = room.turn_player
        if not bot.has_seen:
            bot.has_seen = True

        rank_num, _ = evaluate_hand(bot.card)
        required = required_amount(room.current_stake, has_seen=True)
        decision = bot_decision(rank_num, bot.balance, required)

        if decision == "fold":
            bot.is_folded = True
            bot.save(update_fields=["has_seen", "is_folded"])
        else:
            pay = min(required, bot.balance)
            bot.balance -= pay
            bot.bet_amount += pay
            bot.is_all_in = bot.balance == 0
            bot.save(update_fields=["has_seen", "balance", "bet_amount", "is_all_in"])

        _notify_room(room_code, "bot_acted")

        if _advance_turn(room):
            _notify_room(room_code, "reveal")
            return True


@login_required
def betting_round(request, room_code):
    room = get_object_or_404(GameRoom, room_code=room_code)
    all_players = Player.objects.filter(room=room).order_by('id')
    viewer_row = all_players.filter(user=request.user).first()

    if not viewer_row:
        return redirect('lobby')

    if not room.game_started:
        return redirect('final_reveal', room_code=room_code)

    active = _active_players(room)
    actionable = [p for p in active if not p.is_all_in]
    if len(active) <= 1 or len(actionable) <= 1:
        # The round already ended (fold-out, or everyone left is all-in)
        # but hasn't been settled yet — settlement only happens inside
        # final_reveal itself. Without this, a client that reloads here
        # (e.g. via the WebSocket "reveal" push racing ahead of the acting
        # request's own redirect) gets stuck staring at a dead turn_player
        # that will never act again.
        return redirect('final_reveal', room_code=room_code)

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

    seated_display = _attach_avatars(seated, request.user)
    current_player = None if is_spectator else next(
        p for p in seated_display if p.id == viewer_row.id)
    turn_player = next((p for p in seated_display if p.id == room.turn_player_id), None)
    opponents = seated_display if is_spectator else [
        p for p in seated_display if p.id != viewer_row.id]

    return render(request, "home/betting_round.html", {
        "room_code": room.room_code,
        "room": room,
        "is_spectator": is_spectator,
        "opponents": opponents,
        "current_player": current_player,
        "turn_player": turn_player,
        "is_my_turn": is_my_turn,
        "my_required": my_required,
        "can_show": can_show,
        "min_raise_to": min_raise_to,
        "can_raise": can_raise,
        "pot": sum(p.bet_amount for p in seated_display),
        "emotes": EMOTE_CHOICES,
    })


@login_required
def react(request, room_code):
    """Send an ephemeral emote reaction to everyone else in the room.
    Not persisted -- just relayed over the WebSocket (see _notify_room /
    home/consumers.py). Called via fetch() from the template's emote
    picker, not a <form> submit, so the sender's own page doesn't reload
    for what's meant to be a lightweight, no-navigation action."""
    if request.method != "POST":
        return HttpResponse(status=405)

    room = get_object_or_404(GameRoom, room_code=room_code)
    emote_id = request.POST.get("emote_id")
    if emote_id not in EMOTE_IDS:
        return HttpResponse(status=400)

    player = Player.objects.filter(room=room, user=request.user).first()
    if not player:
        return HttpResponse(status=403)

    _notify_room(room_code, "reaction", data={"player_id": player.id, "emote_id": emote_id})
    return HttpResponse(status=204)


@login_required
def see_cards(request, room_code):
    room = get_object_or_404(GameRoom, room_code=room_code)
    player = Player.objects.filter(room=room, user=request.user).first()

    if room.game_started and player and not player.is_folded and not player.has_seen:
        player.has_seen = True
        player.save(update_fields=["has_seen"])
        _notify_room(room_code, "player_saw_cards")

    return redirect('betting_round', room_code=room_code)


@login_required
def chaal(request, room_code):
    room = get_object_or_404(GameRoom, room_code=room_code)

    if request.method == "POST" and room.game_started:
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

                round_over = _advance_turn(room_locked)
                if round_over:
                    _notify_room(room_code, "reveal")
                    return redirect('final_reveal', room_code=room_code)

        if _run_bot_turns(room_code):
            return redirect('final_reveal', room_code=room_code)

    return redirect('betting_round', room_code=room_code)


@login_required
def raise_bet(request, room_code):
    """Bet more than the minimum required to stay in -- new_stake becomes
    the new room.current_stake, so it also raises what everyone else has
    to pay from now on. See game_logic.resolve_raise. Same control flow
    as chaal, just with a different amount-resolution function; bots never
    raise (see _run_bot_turns), only chaal/fold."""
    room = get_object_or_404(GameRoom, room_code=room_code)

    if request.method == "POST" and room.game_started:
        try:
            new_stake = int(request.POST.get("new_stake", ""))
        except (TypeError, ValueError):
            return redirect('betting_round', room_code=room_code)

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
                except InvalidRaiseError:
                    return redirect('betting_round', room_code=room_code)

                player.balance -= pay
                player.bet_amount += pay
                player.is_all_in = is_all_in
                player.save(update_fields=["balance", "bet_amount", "is_all_in"])
                room_locked.current_stake = resulting_stake
                room_locked.save(update_fields=["current_stake"])
                _notify_room(room_code, "raise")

                round_over = _advance_turn(room_locked)
                if round_over:
                    _notify_room(room_code, "reveal")
                    return redirect('final_reveal', room_code=room_code)

        if _run_bot_turns(room_code):
            return redirect('final_reveal', room_code=room_code)

    return redirect('betting_round', room_code=room_code)


@login_required
def fold(request, room_code):
    room = get_object_or_404(GameRoom, room_code=room_code)

    if request.method == "POST" and room.game_started:
        with transaction.atomic():
            room_locked = GameRoom.objects.select_for_update().get(pk=room.pk)
            player = (Player.objects.select_for_update()
                      .filter(room=room, user=request.user).first())

            if (player and not player.is_folded and not player.is_all_in
                    and room_locked.turn_player_id == player.id):
                player.is_folded = True
                player.save(update_fields=["is_folded"])
                _notify_room(room_code, "fold")

                round_over = _advance_turn(room_locked)
                if round_over:
                    _notify_room(room_code, "reveal")
                    return redirect('final_reveal', room_code=room_code)

        if _run_bot_turns(room_code):
            return redirect('final_reveal', room_code=room_code)

    return redirect('betting_round', room_code=room_code)


@login_required
def show(request, room_code):
    room = get_object_or_404(GameRoom, room_code=room_code)

    if request.method == "POST" and room.game_started:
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
                return redirect('final_reveal', room_code=room_code)

    return redirect('betting_round', room_code=room_code)


@login_required
def reset_score(request, room_code):
    room = get_object_or_404(GameRoom, room_code=room_code)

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

    return redirect('start_game', room_code=room_code)


@login_required
def add_bot(request, room_code):
    room = get_object_or_404(GameRoom, room_code=room_code)

    if Player.objects.filter(room=room, is_spectator=False).count() < MAX_PLAYERS:
        Player.objects.create(room=room, is_bot=True, card=[])
        _notify_room(room_code, "player_joined")

    return redirect('room', room_code=room_code)


@login_required
def final_reveal(request, room_code):
    room = get_object_or_404(GameRoom, room_code=room_code)
    players = list(Player.objects.filter(room=room, is_spectator=False).order_by('id'))
    players = _attach_avatars(players, request.user)
    folded_ids = {p.id for p in players if p.is_folded}

    # Winner is whoever's left standing: everyone who folded is excluded,
    # so this covers both a fold-out (one player left) and a show
    # (compare the hands of whoever called it).
    evaluated = []
    for p in players:
        if p.card and len(p.card) == 3 and not p.is_folded:
            rank_num, card_vals = evaluate_hand(p.card)
            evaluated.append((p, rank_num, card_vals))

    if not evaluated:
        return redirect('lobby')

    # Split the pot into layers so a player who went all-in for less than
    # others staked can only win the portion they actually funded (see
    # game_logic.compute_side_pots). rank_key mirrors the tuple the old
    # single-winner max() used: (-category_rank, tiebreak_list), higher
    # wins; folded players get None since they're never eligible.
    rank_by_id = {p.id: (-rank_num, card_vals) for p, rank_num, card_vals in evaluated}
    entries = [(p.id, p.bet_amount, p.is_folded, rank_by_id.get(p.id)) for p in players]
    payouts = compute_side_pots(entries)
    all_in_ids = {p.id for p in players if p.is_all_in}

    # Kept for backward compat with anything reading GameHistory.winner —
    # whoever won the largest single payout, ties to the lowest player id.
    # No longer authoritative once a hand has side pots; see payouts.
    max_payout = max(payouts.values())
    winner_player = min(
        (p for p in players if payouts.get(p.id, 0) == max_payout),
        key=lambda p: p.id)

    # Settle exactly once per round. Previously this ran on every page
    # refresh, re-adding scores each time.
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
                # is_all_in here -- the next deal (see room()/_maybe_deal)
                # already resets all of that when a new hand actually
                # starts. Doing it here too would make a second fetch of
                # this same page (e.g. a slow client, or someone hitting
                # refresh) recompute payouts from already-zeroed data and
                # show an empty/wrong result even though the real payout
                # already happened correctly.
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

    # Annotate each player with their payout for easy template access,
    # same pattern _attach_avatars already uses for display_name etc.
    for p in players:
        p.payout_amount = payouts.get(p.id, 0)
    winner_ids = {p.id for p in players if p.payout_amount > 0}

    payout_list = sorted(
        ({"player": p, "amount": p.payout_amount} for p in players
         if p.payout_amount > 0),
        key=lambda x: -x["amount"])

    return render(request, "home/final_reveal.html", {
        "players": players,
        "winner": winner_player,
        "winner_ids": winner_ids,
        "payouts": payout_list,
        "room_code": room.room_code,
        "evaluated": evaluated,
        "folded_ids": folded_ids,
        "all_in_ids": all_in_ids,
        "current_player": next(
            (p for p in players if p.user_id == request.user.id), None),
    })


# ---- Auth ----

def auth_login(request):
    return redirect('social:begin', backend='auth0')


@psa('social:complete')
def auth_callback(request, backend):
    return redirect('lobby')


def auth_logout(request):
    django_logout(request)
    return_to = request.build_absolute_uri('/')
    logout_url = (f"https://{settings.SOCIAL_AUTH_AUTH0_DOMAIN}/v2/logout?"
                  + urllib.parse.urlencode({
                      'returnTo': return_to,
                      'client_id': settings.SOCIAL_AUTH_AUTH0_KEY,
                  }))
    return redirect(logout_url)
