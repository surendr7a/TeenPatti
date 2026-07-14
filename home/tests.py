from django.test import SimpleTestCase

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
