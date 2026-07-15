"""Curated character avatars for the web UI.

Kept as plain emoji + accent color pairs (no image assets) so they load
instantly and need no static files. The `avatar_model_id` values are the
same strings PlayerProfile already stores for the mobile client, so a
character picked here is portable to that API.
"""

AVATAR_CHOICES = [
    ("default_avatar_1", "🧑", "#6366f1"),
    ("high_roller", "🤵", "#a855f7"),
    ("card_shark", "🕶️", "#0ea5e9"),
    ("lucky_lady", "💃", "#ec4899"),
    ("the_boss", "🧔", "#f59e0b"),
    ("mystic", "🧙", "#22c55e"),
    ("rockstar", "🎸", "#ef4444"),
    ("cool_cat", "😎", "#14b8a6"),
    ("queen_of_hearts", "👑", "#e11d48"),
    ("joker", "🃏", "#8b5cf6"),
    ("gambler", "🎩", "#f97316"),
    ("ace", "🥷", "#64748b"),
]

AVATAR_LOOKUP = {avatar_id: (emoji, color) for avatar_id, emoji, color in AVATAR_CHOICES}
DEFAULT_AVATAR = AVATAR_CHOICES[0]


def avatar_for(avatar_model_id):
    emoji, color = AVATAR_LOOKUP.get(avatar_model_id, DEFAULT_AVATAR[1:])
    return emoji, color
