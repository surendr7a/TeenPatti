"""Pure helpers for the blind/seen/chaal/fold/show betting round.

Kept free of Django ORM calls so the turn order and betting math can be
unit tested directly (see home/tests.py).
"""

# Chaal ("call") means matching the current stake to stay in the round.
# A blind player calls at the stake; a seen player calls at double the
# stake, since they have the advantage of knowing their hand.
def required_amount(current_stake, has_seen):
    return current_stake * 2 if has_seen else current_stake


def next_active_player_id(ordered_ids, folded_ids, current_id):
    """Given player ids in turn order, return the next id after
    current_id's position that hasn't folded, wrapping around. Works even
    if current_id itself has just folded. Returns None if fewer than two
    players remain unfolded."""
    active = [pid for pid in ordered_ids if pid not in folded_ids]
    if len(active) < 2:
        return active[0] if len(active) == 1 else None
    if current_id not in ordered_ids:
        return active[0]

    n = len(ordered_ids)
    start = ordered_ids.index(current_id)
    for offset in range(1, n + 1):
        candidate = ordered_ids[(start + offset) % n]
        if candidate not in folded_ids:
            return candidate
    return None


# Rank thresholds: bots always play "seen" (no bluffing) and call based on
# how much of their balance the required bet would eat into.
def bot_decision(rank_num, balance, required):
    """Returns 'chaal' or 'fold' for a bot given its hand rank
    (1=Trail best .. 6=High Card worst), balance, and the amount required
    to stay in."""
    if required <= 0:
        return "chaal"
    if required > balance:
        return "fold"
    if rank_num <= 2:  # Trail, Pure Sequence
        return "chaal"
    if rank_num <= 4:  # Sequence, Flush
        return "chaal" if required <= balance * 0.5 else "fold"
    if rank_num == 5:  # Pair
        return "chaal" if required <= balance * 0.25 else "fold"
    return "chaal" if required <= 20 else "fold"  # High Card
