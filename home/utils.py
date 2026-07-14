import random
from collections import Counter

SUITS = ['♠', '♥', '♦', '♣']
RANKS = ['2', '3', '4', '5', '6', '7', '8', '9', '10', 'J', 'Q', 'K', 'A']
RANK_ORDER = {r: i for i, r in enumerate(RANKS)}

CARDS_PER_HAND = 3


def generate_deck():
    """Return a fresh 52-card deck."""
    return [rank + suit for suit in SUITS for rank in RANKS]


def deal_cards(num_players):
    """Shuffle a fresh deck and deal 3 cards to each player."""
    if num_players < 1 or num_players * CARDS_PER_HAND > 52:
        raise ValueError(f"Cannot deal to {num_players} players")

    deck = generate_deck()
    random.shuffle(deck)

    return [
        [deck.pop() for _ in range(CARDS_PER_HAND)]
        for _ in range(num_players)
    ]


def evaluate_hand(hand):
    """
    Returns a tuple (category_rank, tiebreak_values) where:
      category_rank: 1=Trail, 2=Pure Sequence, 3=Sequence, 4=Flush,
                     5=Pair, 6=High Card (lower is better)
      tiebreak_values: card values ordered so that direct list comparison
                       breaks ties correctly (paired values first, then
                       kickers, all descending).
    """
    values = [RANK_ORDER[c[:-1]] for c in hand]
    suits = [c[-1] for c in hand]
    ranks = [c[:-1] for c in hand]

    # Sort so that duplicated values (the pair / trail) come first,
    # then by value descending. This fixes the pair-tiebreak bug where
    # a high kicker could beat a higher pair.
    counts = Counter(values)
    tiebreak = sorted(values, key=lambda v: (counts[v], v), reverse=True)

    is_trail = len(set(ranks)) == 1
    is_flush = len(set(suits)) == 1
    seq = is_sequence(values)
    is_pair = len(set(ranks)) == 2

    if is_trail:
        return (1, tiebreak)
    if seq and is_flush:
        return (2, tiebreak)
    if seq:
        return (3, tiebreak)
    if is_flush:
        return (4, tiebreak)
    if is_pair:
        return (5, tiebreak)
    return (6, tiebreak)


def is_sequence(values):
    """Check for a run of three, allowing the A-2-3 low straight."""
    sorted_vals = sorted(values)
    if sorted_vals == list(range(sorted_vals[0], sorted_vals[0] + 3)):
        return True
    # A-2-3: values for 2, 3, A are 0, 1, 12
    return sorted_vals == [0, 1, 12]
