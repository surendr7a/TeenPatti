"""Fixed set of reaction emotes for in-room chat.

Not gated behind any unlock system (Phase 2 scope) — every player can use
every emote. See avatars.py for the identical id/emoji shape this mirrors.
"""

EMOTE_CHOICES = [
    ("clap", "👏"),
    ("laugh", "😂"),
    ("fire", "🔥"),
    ("gg", "🤝"),
    ("angry", "😠"),
    ("think", "🤔"),
    ("wow", "😮"),
    ("cry", "😢"),
]

EMOTE_IDS = {emote_id for emote_id, _ in EMOTE_CHOICES}
