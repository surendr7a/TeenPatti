from django.contrib.auth.models import User
from rest_framework import serializers
from .models import PlayerProfile

class PlayerProfileSerializer(serializers.ModelSerializer):
    class Meta:
        model = PlayerProfile
        fields = [
            "id",
            "nickname",
            "avatar_model_id",
            "cosmetics",
            "is_active",
            "created_at",
            "updated_at",
        ]

class PlayerSerializer(serializers.Serializer):
    """Serializes a Player annotated by views._attach_avatars (adds
    .display_name/.avatar_emoji/.avatar_color, which aren't model fields —
    hence a plain Serializer rather than a ModelSerializer).

    Card visibility mirrors betting_round.html/final_reveal.html exactly:
    an opponent's hand is hidden unless they've folded; your own hand is
    hidden until you've seen it (or folded); everyone's hand is shown once
    the round is over. Pass context={"viewer_player_id": ..., "reveal_all": ...}.
    """
    id = serializers.IntegerField()
    is_bot = serializers.BooleanField()
    balance = serializers.IntegerField()
    bet_amount = serializers.IntegerField()
    has_seen = serializers.BooleanField()
    is_folded = serializers.BooleanField()
    is_all_in = serializers.BooleanField()
    is_spectator = serializers.BooleanField()
    display_name = serializers.CharField()
    avatar_emoji = serializers.CharField()
    avatar_color = serializers.CharField()
    card_count = serializers.SerializerMethodField()
    card = serializers.SerializerMethodField()

    def get_card_count(self, player):
        return len(player.card) if player.card else 0

    def get_card(self, player):
        if self.context.get("reveal_all"):
            return player.card
        is_viewer = player.id == self.context.get("viewer_player_id")
        if is_viewer and (player.has_seen or player.is_folded):
            return player.card
        if not is_viewer and player.is_folded:
            return player.card
        return None


class UserMeSerializer(serializers.ModelSerializer):
    active_profile = serializers.SerializerMethodField()

    class Meta:
        model = User
        fields = ["id", "username", "active_profile"]

    def get_active_profile(self, obj):
        p = PlayerProfile.objects.filter(user=obj, is_active=True).first()
        return PlayerProfileSerializer(p).data if p else None
