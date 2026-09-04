"""Which past hands a user played and what they won/lost. Reuses
GameHistory.payouts -- already keyed by Player.id for every participant in
that hand, winners and losers alike (see game_logic.compute_side_pots,
which seeds every entry at 0 before awarding pots) -- rather than adding a
new join table just to record who was at the table."""

from .models import GameHistory, Player


def hand_history_for(user, limit=50):
    room_to_player_id = {p.room_id: p.id for p in Player.objects.filter(user=user)}
    if not room_to_player_id:
        return []

    entries = []
    qs = (GameHistory.objects.filter(room_id__in=room_to_player_id.keys())
          .select_related('room').order_by('-played_at'))
    for gh in qs:
        key = str(room_to_player_id.get(gh.room_id))
        if key not in gh.payouts:
            continue
        payout = gh.payouts[key]
        entries.append({
            "room_code": gh.room.room_code,
            "played_at": gh.played_at,
            "payout": payout,
            "won": payout > 0,
        })
        if len(entries) >= limit:
            break
    return entries
