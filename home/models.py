from django.db import models
from django.contrib.auth.models import User
import uuid

class GameRoom(models.Model):
    room_code = models.CharField(max_length=8, unique=True, default=uuid.uuid4)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    game_started = models.BooleanField(default=False)

    # Real betting-round state (blind/seen/chaal/fold/show).
    current_stake = models.IntegerField(default=20)
    turn_player = models.ForeignKey(
        "Player", on_delete=models.SET_NULL, null=True, blank=True,
        related_name="+")

    # The stake current_stake resets to at the start of each hand. Separate
    # from current_stake, which fluctuates mid-hand via raises.
    boot_amount = models.IntegerField(default=20)

    def __str__(self):
        return self.room_code

class Player(models.Model):
    user = models.ForeignKey(User, on_delete=models.CASCADE, null=True, blank=True)
    room = models.ForeignKey(GameRoom, on_delete=models.CASCADE)
    card = models.JSONField(null=True, blank=True)
    total_score = models.IntegerField(default=0)
    is_bot = models.BooleanField(default=False)
    score = models.IntegerField(default=0)

    balance = models.IntegerField(default=200)
    bet_amount = models.IntegerField(default=0)  # total contributed this round

    # Betting-round status.
    has_seen = models.BooleanField(default=False)
    is_folded = models.BooleanField(default=False)
    is_all_in = models.BooleanField(default=False)

    # Watching without playing -- excluded from MAX_PLAYERS, dealing, and
    # turn order everywhere (see _active_players / _maybe_deal / room()).
    is_spectator = models.BooleanField(default=False)

class GameHistory(models.Model):
    room = models.ForeignKey(GameRoom, on_delete=models.CASCADE)
    # Player with the single largest payout (kept for backward compat with
    # any existing reader) — no longer authoritative once a hand has side
    # pots; see payouts for the full split.
    winner = models.ForeignKey(Player, on_delete=models.SET_NULL, null=True)
    payouts = models.JSONField(default=dict, blank=True)  # {player_id: amount}
    played_at = models.DateTimeField(auto_now_add=True)

class PlayerProfile(models.Model):
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="profiles")
    nickname = models.CharField(max_length=30)
    avatar_model_id = models.CharField(max_length=64, default="default_avatar_1")

    # Example: {"frame":"vip_gold","outfit":"royal_1","emotes":["clap","laugh"]}
    cosmetics = models.JSONField(default=dict, blank=True)

    is_active = models.BooleanField(default=False)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        unique_together = [("user", "nickname")]

    def __str__(self):
        return f"{self.user.username} - {self.nickname}"


class FriendCode(models.Model):
    """A short, shareable code identifying an account, so people can add
    each other as friends without any username/nickname directory (see
    home/friends_views.py). Created lazily on first request, one per user."""
    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name="friend_code")
    # Always set explicitly at creation (str(uuid.uuid4())[:8], same as
    # GameRoom.room_code) -- no model-level default, since a full uuid4()
    # would overflow this 8-char field.
    code = models.CharField(max_length=8, unique=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.code


class FriendRequest(models.Model):
    PENDING, ACCEPTED, DECLINED = "pending", "accepted", "declined"

    from_user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="sent_friend_requests")
    to_user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="received_friend_requests")
    status = models.CharField(max_length=10, default=PENDING)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = [("from_user", "to_user")]

    def __str__(self):
        return f"{self.from_user.username} -> {self.to_user.username} ({self.status})"


class RoomInvite(models.Model):
    """An in-app pending invite a friend sees next time they open the
    Lobby, rather than the inviter having to share the room code
    themselves outside the app."""
    room = models.ForeignKey(GameRoom, on_delete=models.CASCADE)
    from_user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="sent_invites")
    to_user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="received_invites")
    created_at = models.DateTimeField(auto_now_add=True)
    consumed = models.BooleanField(default=False)

    def __str__(self):
        return f"{self.from_user.username} invited {self.to_user.username} to {self.room.room_code}"