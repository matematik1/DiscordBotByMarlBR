"""Тести правил блекджека (без Discord): python -m unittest tests.test_blackjack"""
import unittest

from utils.blackjack.logic import (BLACKJACK, BUST, DONE, INSURANCE, LOSE, PLAYER, PUSH, SURRENDER, WIN, Game,
                                   hand_value, new_shoe)


def rig(*cards):
    """Черевик, з якого карти йдуть у заданому порядку: гравець, дилер(відкрита), гравець, дилер(закрита), далі."""
    return [(r, "S") for r in reversed(cards)]


class BlackjackTests(unittest.TestCase):
    def test_values(self):
        self.assertEqual(hand_value([("A", "S"), ("K", "H")]), (21, True))
        self.assertEqual(hand_value([("A", "S"), ("A", "H"), ("9", "D")]), (21, True))
        self.assertEqual(hand_value([("K", "S"), ("Q", "H"), ("5", "D")])[0], 25)
        self.assertEqual(hand_value([("A", "S"), ("6", "H"), ("K", "D")]), (17, False))

    def test_shoe(self):
        self.assertEqual(len(new_shoe(4)), 208)

    def test_player_blackjack_pays_3_2(self):
        g = Game(1, 100, rig("A", "9", "K", "8"))
        self.assertEqual(g.phase, DONE)
        self.assertEqual(g.hands[0].result, BLACKJACK)
        self.assertEqual(g.payout_total, 250)

    def test_blackjack_vs_blackjack_push(self):
        g = Game(1, 100, rig("A", "A", "K", "K"))   # дилер: туз відкритий -> страховка
        self.assertEqual(g.phase, INSURANCE)
        g.answer_insurance(False)
        self.assertEqual(g.hands[0].result, PUSH)
        self.assertEqual(g.payout_total, 100)

    def test_insurance_pays_when_dealer_bj(self):
        g = Game(1, 100, rig("9", "A", "8", "K"))
        self.assertEqual(g.insurance_cost(), 50)
        g.answer_insurance(True)
        self.assertEqual(g.phase, DONE)
        self.assertEqual(g.hands[0].result, LOSE)
        self.assertEqual(g.payout_total, 150)      # страховка 50 -> 150
        self.assertEqual(g.net, 0)

    def test_insurance_lost_when_no_dealer_bj(self):
        g = Game(1, 100, rig("9", "A", "8", "5", "K", "3"))
        g.answer_insurance(True)
        self.assertEqual(g.phase, PLAYER)
        g.stand()
        self.assertEqual(g.hands[0].result, LOSE)  # дилер A+5 -> K -> 16 -> 3 = 19
        self.assertEqual(g.net, -150)

    def test_dealer_stands_on_17_and_player_wins(self):
        g = Game(1, 100, rig("10", "10", "9", "7"))   # гравець 19, дилер 17
        g.stand()
        self.assertEqual(g.dealer_drawn, [])
        self.assertEqual(g.hands[0].result, WIN)
        self.assertEqual(g.payout_total, 200)

    def test_dealer_draws_and_busts(self):
        g = Game(1, 100, rig("10", "6", "8", "10", "K"))   # дилер 16 -> K -> 26
        g.stand()
        self.assertEqual(len(g.dealer_drawn), 1)
        self.assertEqual(g.hands[0].result, WIN)

    def test_bust_ends_without_dealer_draw(self):
        g = Game(1, 100, rig("10", "6", "6", "10", "K"))
        g.hit()
        self.assertEqual(g.hands[0].result, BUST)
        self.assertEqual(g.dealer_drawn, [])
        self.assertEqual(g.net, -100)

    def test_double(self):
        g = Game(1, 100, rig("5", "10", "6", "7", "10"))   # 11, дилер 17; double -> 21
        self.assertTrue(g.can_double())
        self.assertEqual(g.extra_cost("double"), 100)
        g.double()
        self.assertEqual(g.hands[0].bet, 200)
        self.assertEqual(g.hands[0].result, WIN)
        self.assertEqual(g.payout_total, 400)
        self.assertEqual(g.net, 200)

    def test_split_and_results(self):
        g = Game(1, 100, rig("8", "10", "8", "7", "3", "10", "K"))
        self.assertTrue(g.can_split())
        g.split()
        self.assertEqual(len(g.hands), 2)
        self.assertEqual(g.invested, 200)
        self.assertFalse(g.can_split())
        g.stand()   # рука 1: 8+3=11
        g.stand()   # рука 2: 8+10=18 ; дилер 10+7=17
        self.assertEqual(g.hands[0].result, LOSE)
        self.assertEqual(g.hands[1].result, WIN)
        self.assertEqual(g.net, 0)

    def test_split_aces_one_card_and_no_blackjack(self):
        g = Game(1, 100, rig("A", "9", "A", "8", "K", "9"))
        g.split()
        self.assertEqual(g.phase, DONE)
        self.assertEqual(g.hands[0].result, WIN)       # A+K=21 після спліту не блекджек, але 21 > 17
        self.assertEqual(g.hands[0].payout, 200)

    def test_surrender(self):
        g = Game(1, 101, rig("10", "10", "6", "7"))
        self.assertTrue(g.can_surrender())
        g.surrender()
        self.assertEqual(g.hands[0].result, SURRENDER)
        self.assertEqual(g.payout_total, 50)

    def test_no_surrender_after_hit(self):
        g = Game(1, 100, rig("2", "10", "3", "7", "2"))
        g.hit()
        self.assertFalse(g.can_surrender())
        self.assertFalse(g.can_double())

    def test_auto_stand(self):
        g = Game(1, 100, rig("10", "10", "8", "9"))
        g.auto_stand()
        self.assertEqual(g.phase, DONE)
        self.assertEqual(g.hands[0].result, LOSE)

    def test_dealer_bj_with_ten_upcard_ends_immediately(self):
        g = Game(1, 100, rig("9", "K", "8", "A"))
        self.assertEqual(g.phase, DONE)
        self.assertEqual(g.hands[0].result, LOSE)


if __name__ == "__main__":
    unittest.main()
