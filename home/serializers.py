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

class UserMeSerializer(serializers.ModelSerializer):
    active_profile = serializers.SerializerMethodField()

    class Meta:
        model = User
        fields = ["id", "username", "active_profile"]

    def get_active_profile(self, obj):
        p = PlayerProfile.objects.filter(user=obj, is_active=True).first()
        return PlayerProfileSerializer(p).data if p else None
