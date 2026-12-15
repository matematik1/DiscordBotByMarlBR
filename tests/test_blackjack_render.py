"""Тести малювання блекджека: GIF генеруються, без значень карт і в межах розміру. python -m unittest tests.test_blackjack_render"""
import unittest

from PIL import Image

from utils.blackjack import render
from utils.blackjack.logic import Game


def rig(*cards):
    return [(r, "S") for r in reversed(cards)]


MAX_BYTES = 2 * 1024 * 1024


class RenderTests(unittest.TestCase):
    def test_deal_gif(self):
        g = Game(1, 500, rig("8", "K", "8", "6", "3", "A"))
        buf, dur = render.deal_animation(g)
        self.assertLess(len(buf.getvalue()), MAX_BYTES)
        self.assertGreater(Image.open(buf).n_frames, 10)

    def test_finish_gifs_for_each_outcome(self):
        cases = {
            "win": rig("10", "9", "9", "8"),
            "lose": rig("10", "10", "6", "8"),
            "push": rig("10", "10", "8", "8"),
        }
        for outcome, shoe in cases.items():
            g = Game(1, 500, [("5", "S")] * 5 + shoe)
            g.stand()
            self.assertEqual(g.outcome, outcome)
            buf, _ = render.finish_animation(g, "тест")
            self.assertLess(len(buf.getvalue()), MAX_BYTES, outcome)

    def test_finish_gif_is_identical_for_different_cards(self):
        """Анімація універсальна: різні карти з тим самим результатом дають однакові кадри."""
        def make(a, b, c, d):
            g = Game(1, 500, [("5", "S")] * 5 + rig(a, b, c, d))
            g.stand()
            return render.finish_animation(g, "x")[0].getvalue()
        self.assertEqual(make("10", "9", "9", "8"), make("10", "7", "9", "10"))

    def test_split_scene_renders(self):
        g = Game(1, 500, rig("8", "K", "8", "6", "3", "A", "10"))
        g.split()
        render.render_state(g)


if __name__ == "__main__":
    unittest.main()
