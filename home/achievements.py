"""Achievement definitions (mirrors avatars.py/emotes.py: a fixed constant
list, not a DB table, so unlocking a new achievement never needs a
migration). See home/models.py::PlayerAchievement for the per-user unlock
record, keyed by slug."""

from .models import PlayerAchievement

ACHIEVEMENTS = {
    "host": ("Host", "Create your first room", "🏠"),
    "first_win": ("First Win", "Win your first hand", "🏆"),
    "high_roller": ("High Roller", "Win a pot of 100 or more in one hand", "💰"),
    "social_butterfly": ("Social Butterfly", "Add your first friend", "🦋"),
}


def unlock(user, slug):
    """Idempotently unlock `slug` for `user`. Returns True the first time
    (newly unlocked), False if they already had it or the slug is unknown."""
    if slug not in ACHIEVEMENTS or user is None:
        return False
    _, created = PlayerAchievement.objects.get_or_create(user=user, slug=slug)
    return created


def achievements_for(user):
    """All achievements, each annotated with whether `user` has unlocked it
    and when -- the shape both the web template and the API return."""
    unlocked = {
        pa.slug: pa.unlocked_at
        for pa in PlayerAchievement.objects.filter(user=user)
    }
    return [
        {
            "slug": slug,
            "name": name,
            "description": description,
            "icon": icon,
            "unlocked": slug in unlocked,
            "unlocked_at": unlocked.get(slug),
        }
        for slug, (name, description, icon) in ACHIEVEMENTS.items()
    ]
