"""Leaderboard aggregation. No new model -- a user's Player rows already
accumulate total_score/hands_played/hands_won across every room they've
ever sat in (see _apply_settlement_stats in views.py), so this just sums
those per user."""

from django.contrib.auth.models import User
from django.db.models import Sum

from .avatars import avatar_for
from .models import Player, PlayerProfile


def compute_leaderboard(limit=50):
    totals = (
        Player.objects.filter(user__isnull=False, is_spectator=False)
        .values("user_id")
        .annotate(
            total_score=Sum("total_score"),
            hands_played=Sum("hands_played"),
            hands_won=Sum("hands_won"),
        )
        .order_by("-total_score")[:limit]
    )

    user_ids = [row["user_id"] for row in totals]
    users = {u.id: u for u in User.objects.filter(pk__in=user_ids)}
    profiles = {
        p.user_id: p
        for p in PlayerProfile.objects.filter(user_id__in=user_ids, is_active=True)
    }

    rows = []
    for row in totals:
        user = users.get(row["user_id"])
        if not user:
            continue
        profile = profiles.get(user.id)
        emoji, color = avatar_for(profile.avatar_model_id if profile else None)
        rows.append({
            "user_id": user.id,
            "nickname": profile.nickname if profile else user.username,
            "avatar_emoji": emoji,
            "avatar_color": color,
            "total_score": row["total_score"] or 0,
            "hands_played": row["hands_played"] or 0,
            "hands_won": row["hands_won"] or 0,
        })
    return rows
