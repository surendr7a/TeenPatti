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