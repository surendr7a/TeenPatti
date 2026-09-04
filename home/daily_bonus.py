"""Daily login bonus + streak, replacing the old unconditional add_coins
dev button. Shared by home/views.py::add_coins (web) and
home/api_views.py::daily_bonus_api (mobile)."""

from datetime import timedelta

from django.utils import timezone

STARTING_BONUS = 50
STREAK_STEP = 10
MAX_BONUS = 200


def compute_daily_bonus(streak_count):
    """Escalating bonus for the given (1-indexed) streak length, capped so
    it can't run away."""
    return min(STARTING_BONUS + (streak_count - 1) * STREAK_STEP, MAX_BONUS)


def claim_daily_bonus(profile, player):
    """Apply today's claim to `profile` (streak bookkeeping) and `player`
    (balance), if not already claimed today. Returns
    (bonus, streak_count, already_claimed) -- bonus/streak_count reflect
    today's claim either way, so the caller can always display them."""
    today = timezone.localdate()
    already_claimed = profile.last_claimed_at == today
    if not already_claimed:
        if profile.last_claimed_at == today - timedelta(days=1):
            profile.streak_count += 1
        else:
            profile.streak_count = 1
        profile.last_claimed_at = today
        profile.save(update_fields=["last_claimed_at", "streak_count"])

        if player:
            bonus = compute_daily_bonus(profile.streak_count)
            player.balance += bonus
            player.save(update_fields=["balance"])
        else:
            bonus = 0
    else:
        bonus = 0

    return bonus, profile.streak_count, already_claimed
