import urllib.parse
import uuid

from asgiref.sync import async_to_sync
from channels.layers import get_channel_layer
from django.conf import settings
from django.contrib.auth import logout as django_logout
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from social_django.utils import psa

from .models import GameHistory, GameRoom, Player
from .utils import deal_cards, evaluate_hand

MIN_BET = 20
STARTING_BALANCE = 200
MAX_PLAYERS = 3


def _notify_room(room_code, event="update"):
    """Push a lightweight event to everyone connected to this room via
    WebSocket (see home/consumers.py) so other players see changes without
    polling."""
    layer = get_channel_layer()
    if layer is None:
        return
    async_to_sync(layer.group_send)(
        f"room_{room_code}", {"type": "room.update", "event": event})


def home(request):
    return render(request, "home/index.html")


def dashboard(request):
    return render(request, "home/dashboard.html")


@login_required
def add_coins(request):
    # NOTE: demo/dev feature. For production, gate this behind a daily
    # limit or remove it entirely — as-is it lets players mint coins.
    player = Player.objects.filter(user=request.user).order_by('-id').first()
    if player:
        player.balance += 100
        player.save(update_fields=["balance"])
    return redirect('lobby')


def lobby(request):
    if request.method == "POST":
        if 'create' in request.POST:
            room = GameRoom.objects.create(
                room_code=str(uuid.uuid4())[:8], game_started=False)
            return redirect('start_game', room_code=room.room_code)
        elif 'join' in request.POST:
            code = request.POST.get("room_code", "").strip()
            if code and GameRoom.objects.filter(room_code=code).exists():
                return redirect('start_game', room_code=code)
    return render(request, "home/lobby.html")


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
            has_played=False,
            balance=_latest_balance(request.user, exclude_room=room),
        )
        _notify_room(room.room_code, "player_joined")

    return redirect('room', room_code=room.room_code)


@login_required
def room(request, room_code):
    room = get_object_or_404(GameRoom, room_code=room_code)
    players = Player.objects.filter(room=room)

    current_player = players.filter(user=request.user).first()

    if not current_player and players.count() < MAX_PLAYERS:
        current_player = Player.objects.create(
            room=room,
            user=request.user,
            is_bot=False,
            card=[],
            has_played=False,
            balance=_latest_balance(request.user, exclude_room=room),
        )
        players = Player.objects.filter(room=room)
        _notify_room(room.room_code, "player_joined")

    waiting_for_more_players = players.count() < MAX_PLAYERS

    if not room.game_started and not waiting_for_more_players:
        dealt = False
        with transaction.atomic():
            room_locked = GameRoom.objects.select_for_update().get(pk=room.pk)
            if not room_locked.game_started:
                hands = deal_cards(players.count())
                for i, player in enumerate(players):
                    player.card = hands[i]
                    player.has_played = False
                    player.save(update_fields=["card", "has_played"])
                room_locked.game_started = True
                room_locked.save(update_fields=["game_started"])
                room.game_started = True
                dealt = True
        if dealt:
            _notify_room(room.room_code, "game_started")

    if room.game_started and all(p.has_played for p in players):
        return redirect('reveal_game', room_code=room.room_code)

    evaluated = []
    for p in players:
        if p.card and len(p.card) == 3:
            evaluated.append((p, evaluate_hand(p.card)))

    winner_player = None
    if evaluated:
        winner_player, _ = max(evaluated, key=lambda x: (-x[1][0], x[1][1]))

    return render(request, "home/room.html", {
        "room_code": room.room_code,
        "players": players,
        "current_player": current_player,
        "evaluated": evaluated,
        "winner": winner_player,
        "waiting_for_more_players": waiting_for_more_players,
        "player_count": players.count(),
    })


@login_required
def play_card(request, room_code):
    room = get_object_or_404(GameRoom, room_code=room_code)
    players = Player.objects.filter(room=room)

    player = players.filter(user=request.user).first()
    if player and not player.has_played:
        player.has_played = True
        player.save(update_fields=["has_played"])
        _notify_room(room_code, "player_played")

    for bot in players.filter(is_bot=True, has_played=False):
        bot.has_played = True
        bot.save(update_fields=["has_played"])

    if room.game_started and all(p.has_played for p in players):
        _notify_room(room_code, "reveal")
        return redirect('reveal_game', room_code=room_code)

    return redirect('room', room_code=room_code)


@login_required
def reveal_game(request, room_code):
    room = get_object_or_404(GameRoom, room_code=room_code)
    players = Player.objects.filter(room=room)
    current_player = players.filter(user=request.user).first()

    if not current_player:
        return redirect('lobby')

    return render(request, "home/reveal.html", {
        "room_code": room.room_code,
        "players": players,
        "current_player": current_player,
    })


@login_required
def reset_score(request, room_code):
    room = get_object_or_404(GameRoom, room_code=room_code)

    for p in Player.objects.filter(room=room):
        p.total_score = 0
        p.score = 0
        p.card = []
        p.has_played = False
        p.has_bet = False
        p.bet_amount = 0
        p.save()

    room.game_started = False
    room.save(update_fields=["game_started"])
    _notify_room(room_code, "reset")

    return redirect('start_game', room_code=room_code)


@login_required
def add_bot(request, room_code):
    room = get_object_or_404(GameRoom, room_code=room_code)

    if Player.objects.filter(room=room).count() < MAX_PLAYERS:
        Player.objects.create(room=room, is_bot=True, card=[],
                              has_played=False)
        _notify_room(room_code, "player_joined")

    return redirect('room', room_code=room_code)


def _bot_bet_amount(bot):
    """Bots bet proportionally to hand strength."""
    rank_num, _ = evaluate_hand(bot.card)
    by_rank = {1: 100, 2: 90, 3: 70, 4: 50, 5: 30, 6: MIN_BET}
    return min(bot.balance, by_rank[rank_num])


@login_required  # csrf_exempt removed — betting must be CSRF-protected
def bet_phase(request, room_code):
    room = get_object_or_404(GameRoom, room_code=room_code)

    if request.method == "POST":
        try:
            requested = int(request.POST.get("bet", MIN_BET))
        except ValueError:
            return HttpResponse("Invalid bet", status=400)

        with transaction.atomic():
            player = (Player.objects.select_for_update()
                      .filter(room=room, user=request.user).first())
            if player and not player.has_bet:
                if player.balance < MIN_BET:
                    bet = player.balance  # all-in
                else:
                    bet = max(MIN_BET, min(requested, player.balance))
                player.balance -= bet
                player.bet_amount = bet
                player.has_bet = True
                player.save(update_fields=["balance", "bet_amount",
                                           "has_bet"])
                _notify_room(room_code, "bet_placed")

    with transaction.atomic():
        for bot in (Player.objects.select_for_update()
                    .filter(room=room, is_bot=True, has_bet=False)):
            bot_bet = _bot_bet_amount(bot)
            bot.balance -= bot_bet
            bot.bet_amount = bot_bet
            bot.has_bet = True
            bot.save(update_fields=["balance", "bet_amount", "has_bet"])

    players = Player.objects.filter(room=room)
    if players.exists() and all(p.has_bet for p in players):
        _notify_room(room_code, "reveal")
        return redirect('final_reveal', room_code=room_code)

    return render(request, "home/reveal.html", {
        "players": players,
        "room_code": room_code,
        "current_player": players.filter(user=request.user).first(),
    })


@login_required
def final_reveal(request, room_code):
    room = get_object_or_404(GameRoom, room_code=room_code)
    players = list(Player.objects.filter(room=room))

    evaluated = []
    for p in players:
        if p.card and len(p.card) == 3:
            rank_num, card_vals = evaluate_hand(p.card)
            evaluated.append((p, rank_num, card_vals))

    if not evaluated:
        return redirect('lobby')

    winner_player, *_ = max(evaluated, key=lambda x: (-x[1], x[2]))

    # Settle exactly once per round. Previously this ran on every page
    # refresh, re-adding scores each time.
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
                    p.has_played = False
                    p.has_bet = False
                    p.save()

                room_locked.game_started = False
                room_locked.save(update_fields=["game_started"])
                room.game_started = False
        _notify_room(room.room_code, "settled")

    return render(request, "home/final_reveal.html", {
        "players": players,
        "winner": winner_player,
        "room_code": room.room_code,
        "evaluated": evaluated,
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
