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


class InvalidRaiseError(ValueError):
    pass


def resolve_raise(current_stake, has_seen, new_stake, balance):
    """Resolve a player's raise to `new_stake` -- the new base/blind stake
    value required_amount() will use for everyone at the table from now
    on. `new_stake` must be at least double the current stake (mirrors the
    existing seen-call doubling convention).

    Returns (pay, resulting_stake, is_all_in):
      - pay: amount to deduct from the player's balance and add to bet_amount.
      - resulting_stake: the new value for room.current_stake.
      - is_all_in: True if this raise uses the player's entire balance.

    If the player can't afford the full raise to new_stake, they go all-in
    for whatever balance they have instead, and resulting_stake is scaled
    back down to whatever that partial payment actually represents.
    Raises InvalidRaiseError if new_stake is below the minimum, or if the
    player's balance can't fund a raise at all (they should call or fold
    instead).
    """
    min_new_stake = current_stake * 2
    if new_stake < min_new_stake:
        raise InvalidRaiseError(
            f"raise must be at least {min_new_stake} (double the current stake)")

    required_full = required_amount(new_stake, has_seen)
    if required_full <= balance:
        return required_full, new_stake, required_full == balance

    if balance <= 0:
        raise InvalidRaiseError("no balance left to raise with")

    resulting_stake = balance // 2 if has_seen else balance
    if resulting_stake <= current_stake:
        raise InvalidRaiseError(
            "insufficient balance to raise -- call or fold instead")
    return balance, resulting_stake, True


def compute_side_pots(entries):
    """entries: iterable of (player_id, bet_amount, is_folded, rank_key).
    rank_key must be a comparable "higher is better" value (e.g.
    (-category_rank, tiebreak_list) as views.py already builds); only
    meaningful for non-folded entries.

    Splits the total pot into layers by distinct contribution level, so a
    player who went all-in for less than others staked can only win the
    portion of the pot they actually funded -- other players' chips beyond
    that point form a separate layer they're not eligible for. Ties within
    a layer split it evenly, with any leftover (from integer division)
    going to the lowest player_id among the tied winners.

    Returns {player_id: amount_won}. sum(amounts) == sum(bet_amount).
    """
    entries = list(entries)
    payouts = {pid: 0 for pid, *_ in entries}
    if not entries:
        return payouts

    levels = sorted({bet for _, bet, _, _ in entries if bet > 0})
    prev = 0
    for level in levels:
        contributors = [e for e in entries if e[1] >= level]
        layer_amount = (level - prev) * len(contributors)
        prev = level
        if layer_amount <= 0:
            continue

        eligible = [e for e in contributors if not e[2]]
        winners = eligible
        if eligible:
            best_rank = max(e[3] for e in eligible)
            winners = [e for e in eligible if e[3] == best_rank]
        else:
            # Everyone who contributed at this level folded (shouldn't
            # normally happen -- settlement only runs on fold-out or a
            # show -- but keep the pot balanced rather than dropping chips).
            winners = contributors

        share = layer_amount // len(winners)
        leftover = layer_amount - share * len(winners)
        for e in winners:
            payouts[e[0]] += share
        if leftover:
            lowest = min(winners, key=lambda e: e[0])
            payouts[lowest[0]] += leftover

    return payouts


def validate_boot_amount(raw, default=20, minimum=10, maximum=200):
    """Validate a user-supplied room boot amount. Returns a valid int (the
    default if raw is missing/blank). Raises ValueError otherwise."""
    if raw is None or raw == "":
        return default
    try:
        value = int(raw)
    except (TypeError, ValueError):
        raise ValueError("boot amount must be a whole number")
    if not (minimum <= value <= maximum):
        raise ValueError(f"boot amount must be between {minimum} and {maximum}")
    return value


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
