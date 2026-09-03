from django.test import SimpleTestCase

from .game_logic import (
    InvalidRaiseError,
    bot_decision,
    compute_side_pots,
    next_active_player_id,
    required_amount,
    resolve_raise,
    validate_boot_amount,
)
from .utils import deal_cards, evaluate_hand, generate_deck

TRAIL, PURE_SEQ, SEQ, FLUSH, PAIR, HIGH = 1, 2, 3, 4, 5, 6


class EvaluateHandTests(SimpleTestCase):

    def test_trail(self):
        self.assertEqual(evaluate_hand(['A♠', 'A♥', 'A♦'])[0], TRAIL)

    def test_pure_sequence(self):
        self.assertEqual(evaluate_hand(['4♠', '5♠', '6♠'])[0], PURE_SEQ)

    def test_sequence_mixed_suits(self):
        self.assertEqual(evaluate_hand(['4♠', '5♥', '6♦'])[0], SEQ)

    def test_ace_low_straight(self):
        self.assertEqual(evaluate_hand(['A♠', '2♥', '3♦'])[0], SEQ)

    def test_flush(self):
        self.assertEqual(evaluate_hand(['2♠', '7♠', 'J♠'])[0], FLUSH)

    def test_pair(self):
        self.assertEqual(evaluate_hand(['9♠', '9♥', '3♦'])[0], PAIR)

    def test_high_card(self):
        self.assertEqual(evaluate_hand(['2♠', '7♥', 'J♦'])[0], HIGH)

    def test_category_ordering(self):
        """Trail beats pure sequence beats sequence beats flush
        beats pair beats high card."""
        hands = [
            ['A♠', 'A♥', 'A♦'],   # trail
            ['4♠', '5♠', '6♠'],   # pure sequence
            ['4♠', '5♥', '6♦'],   # sequence
            ['2♠', '7♠', 'J♠'],   # flush
            ['9♠', '9♥', '3♦'],   # pair
            ['2♠', '7♥', 'J♦'],   # high card
        ]
        categories = [evaluate_hand(h)[0] for h in hands]
        self.assertEqual(categories, sorted(categories))

    def test_higher_pair_beats_lower_pair_with_high_kicker(self):
        """Regression test: pair of kings must beat pair of twos even
        when the twos come with an ace kicker."""
        pair_kings = evaluate_hand(['K♠', 'K♥', '3♦'])
        pair_twos_ace = evaluate_hand(['2♠', '2♥', 'A♦'])
        self.assertEqual(pair_kings[0], PAIR)
        self.assertEqual(pair_twos_ace[0], PAIR)
        # Same category → higher tiebreak list wins
        self.assertGreater(pair_kings[1], pair_twos_ace[1])

    def test_pair_kicker_breaks_tie(self):
        kings_ace = evaluate_hand(['K♠', 'K♥', 'A♦'])
        kings_two = evaluate_hand(['K♦', 'K♣', '2♠'])
        self.assertGreater(kings_ace[1], kings_two[1])

    def test_high_card_tiebreak(self):
        ace_high = evaluate_hand(['A♠', '7♥', '2♦'])
        king_high = evaluate_hand(['K♠', '7♦', '2♣'])
        self.assertGreater(ace_high[1], king_high[1])


class DealCardsTests(SimpleTestCase):

    def test_deck_has_52_unique_cards(self):
        deck = generate_deck()
        self.assertEqual(len(deck), 52)
        self.assertEqual(len(set(deck)), 52)

    def test_deals_three_cards_each_no_duplicates(self):
        hands = deal_cards(3)
        self.assertEqual(len(hands), 3)
        all_cards = [c for hand in hands for c in hand]
        self.assertEqual(len(all_cards), 9)
        self.assertEqual(len(set(all_cards)), 9)

    def test_rejects_invalid_player_counts(self):
        with self.assertRaises(ValueError):
            deal_cards(0)
        with self.assertRaises(ValueError):
            deal_cards(18)  # 18 * 3 = 54 > 52


class RequiredAmountTests(SimpleTestCase):

    def test_blind_calls_at_stake(self):
        self.assertEqual(required_amount(20, has_seen=False), 20)

    def test_seen_calls_at_double_stake(self):
        self.assertEqual(required_amount(20, has_seen=True), 40)


class NextActivePlayerTests(SimpleTestCase):

    def test_advances_to_next_unfolded(self):
        self.assertEqual(next_active_player_id([1, 2, 3], set(), 1), 2)

    def test_skips_folded_players(self):
        self.assertEqual(next_active_player_id([1, 2, 3], {2}, 1), 3)

    def test_wraps_around(self):
        self.assertEqual(next_active_player_id([1, 2, 3], set(), 3), 1)

    def test_returns_sole_survivor_when_only_one_active(self):
        self.assertEqual(next_active_player_id([1, 2, 3], {2, 3}, 1), 1)

    def test_returns_none_with_no_players(self):
        self.assertIsNone(next_active_player_id([], set(), 1))

    def test_finds_next_when_current_player_just_folded(self):
        """Regression: the acting player's fold is saved before this is
        called, so current_id is itself in folded_ids. Must still find
        the next unfolded player after their position, not bail out."""
        self.assertEqual(
            next_active_player_id([1, 2, 3], {1}, 1), 2)

    def test_finds_next_when_current_folded_and_next_also_folded(self):
        self.assertEqual(
            next_active_player_id([1, 2, 3, 4], {1, 2}, 1), 3)

    def test_wraps_when_current_player_just_folded(self):
        self.assertEqual(
            next_active_player_id([1, 2, 3], {3}, 3), 1)


class BotDecisionTests(SimpleTestCase):

    def test_folds_when_cannot_afford(self):
        self.assertEqual(bot_decision(rank_num=1, balance=10, required=20),
                          "fold")

    def test_strong_hand_always_calls(self):
        self.assertEqual(bot_decision(rank_num=1, balance=200, required=100),
                          "chaal")

    def test_weak_hand_folds_large_bet(self):
        self.assertEqual(bot_decision(rank_num=6, balance=200, required=100),
                          "fold")

    def test_weak_hand_calls_small_bet(self):
        self.assertEqual(bot_decision(rank_num=6, balance=200, required=20),
                          "chaal")

    def test_pair_folds_above_quarter_balance(self):
        self.assertEqual(bot_decision(rank_num=5, balance=100, required=30),
                          "fold")

    def test_pair_calls_within_quarter_balance(self):
        self.assertEqual(bot_decision(rank_num=5, balance=100, required=25),
                          "chaal")


class ResolveRaiseTests(SimpleTestCase):

    def test_raise_below_minimum_rejected(self):
        with self.assertRaises(InvalidRaiseError):
            resolve_raise(current_stake=20, has_seen=False, new_stake=30, balance=200)

    def test_full_raise_deducts_full_amount(self):
        pay, stake, all_in = resolve_raise(
            current_stake=20, has_seen=False, new_stake=40, balance=200)
        self.assertEqual((pay, stake, all_in), (40, 40, False))

    def test_seen_raise_pays_double(self):
        pay, stake, all_in = resolve_raise(
            current_stake=20, has_seen=True, new_stake=40, balance=200)
        self.assertEqual((pay, stake, all_in), (80, 40, False))

    def test_raise_using_exact_balance_is_all_in(self):
        pay, stake, all_in = resolve_raise(
            current_stake=20, has_seen=False, new_stake=40, balance=40)
        self.assertEqual((pay, stake, all_in), (40, 40, True))

    def test_insufficient_balance_goes_all_in_for_less(self):
        pay, stake, all_in = resolve_raise(
            current_stake=20, has_seen=False, new_stake=40, balance=30)
        self.assertEqual((pay, stake, all_in), (30, 30, True))

    def test_seen_insufficient_balance_scales_down(self):
        pay, stake, all_in = resolve_raise(
            current_stake=20, has_seen=True, new_stake=40, balance=50)
        self.assertEqual((pay, stake, all_in), (50, 25, True))

    def test_balance_too_small_to_constitute_a_raise_rejected(self):
        """Should call or fold instead -- not raise for less than the
        current stake."""
        with self.assertRaises(InvalidRaiseError):
            resolve_raise(current_stake=20, has_seen=False, new_stake=40, balance=15)

    def test_zero_balance_rejected(self):
        with self.assertRaises(InvalidRaiseError):
            resolve_raise(current_stake=20, has_seen=False, new_stake=40, balance=0)


class ComputeSidePotsTests(SimpleTestCase):

    def test_single_winner_gets_whole_pot(self):
        entries = [(1, 100, False, (1,)), (2, 100, False, (0,))]
        self.assertEqual(compute_side_pots(entries), {1: 200, 2: 0})

    def test_folded_player_contributes_but_cannot_win(self):
        entries = [(1, 100, True, None), (2, 100, False, (1,))]
        self.assertEqual(compute_side_pots(entries), {1: 0, 2: 200})

    def test_side_pot_isolates_all_in_player_from_later_action(self):
        """P1 goes all-in for 100 with the best hand; P2 and P3 keep
        betting up to 250. P1 can only win the 300 everyone contributed up
        to their all-in point, not the extra 300 P2/P3 wagered past it."""
        entries = [
            (1, 100, False, (3,)),  # best hand, all-in early
            (2, 250, False, (2,)),
            (3, 250, False, (1,)),
        ]
        payouts = compute_side_pots(entries)
        self.assertEqual(payouts, {1: 300, 2: 300, 3: 0})
        self.assertEqual(sum(payouts.values()), sum(e[1] for e in entries))

    def test_tied_winners_split_layer_leftover_to_lowest_id(self):
        entries = [(1, 101, False, (5,)), (2, 101, False, (5,)), (3, 101, False, (2,))]
        payouts = compute_side_pots(entries)
        self.assertEqual(payouts, {1: 152, 2: 151, 3: 0})
        self.assertEqual(sum(payouts.values()), sum(e[1] for e in entries))

    def test_empty_entries_returns_empty_dict(self):
        self.assertEqual(compute_side_pots([]), {})


class ValidateBootAmountTests(SimpleTestCase):

    def test_blank_or_none_returns_default(self):
        self.assertEqual(validate_boot_amount(""), 20)
        self.assertEqual(validate_boot_amount(None), 20)

    def test_valid_value_returned_as_int(self):
        self.assertEqual(validate_boot_amount("50"), 50)

    def test_below_minimum_rejected(self):
        with self.assertRaises(ValueError):
            validate_boot_amount("5")

    def test_above_maximum_rejected(self):
        with self.assertRaises(ValueError):
            validate_boot_amount("500")

    def test_non_numeric_rejected(self):
        with self.assertRaises(ValueError):
            validate_boot_amount("abc")
