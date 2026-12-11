"""Тести профілю: лічильники, досягнення, малювання (без Discord)."""
import os
import tempfile
import unittest
from unittest import mock

from utils.profile import stats
from utils.profile.achievements import ACHIEVEMENTS, earned_keys
from utils.profile.model import ProfileData, RarestCard
from utils.profile.render import render_profile


class StatsTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        patcher = mock.patch.object(stats, "PROFILE_FILE", os.path.join(self.dir.name, "profile.json"))
        patcher.start()
        self.addCleanup(patcher.stop)
        self.addCleanup(self.dir.cleanup)

    def test_duel_streak_resets_and_best_kept(self):
        for _ in range(3):
            stats.record_duel(1, 2)
        stats.record_duel(2, 1)
        stats.record_duel(1, 2)
        one, two = stats.get_counters(1), stats.get_counters(2)
        self.assertEqual((one["duel_streak"], one["best_duel_streak"]), (1, 3))
        self.assertEqual((two["duel_streak"], two["best_duel_streak"]), (0, 1))

    def test_dle_and_packs(self):
        stats.record_dle_solved(5, 4)
        stats.record_dle_solved(5, 1)
        stats.record_dle_solved(5, 6)
        stats.record_pack_opened(5)
        c = stats.get_counters(5)
        self.assertEqual((c["dle_solved"], c["dle_best"], c["packs_opened"]), (3, 1, 1))

    def test_unlocked_persist_with_date(self):
        stats.save_unlocked(7, {"rich"})
        stats.save_unlocked(7, {"rich", "packs_1"})
        u = stats.get_counters(7)["unlocked"]
        self.assertEqual(set(u), {"rich", "packs_1"})


class AchievementsTest(unittest.TestCase):
    def test_new_user_has_none(self):
        self.assertEqual(earned_keys(ProfileData(name="x", total_cards=130)), set())

    def test_thresholds(self):
        d = ProfileData(name="x", packs_opened=100, duel_wins=10, best_duel_streak=10, dle_best=1,
                        owned=65, total_cards=130, has_legendary=True, level=10)
        got = earned_keys(d)
        for k in ("packs_1", "packs_100", "duel_1", "duel_10", "duel_streak", "dle_first", "coll_50", "legendary", "lvl_1"):
            self.assertIn(k, got)
        self.assertNotIn("packs_500", got)
        self.assertNotIn("coll_100", got)

    def test_saved_achievement_survives_stat_drop(self):
        self.assertIn("rich", earned_keys(ProfileData(name="x", balance=0, unlocked_dates={"rich": "2026-12-01"})))

    def test_keys_unique(self):
        keys = [a.key for a in ACHIEVEMENTS]
        self.assertEqual(len(keys), len(set(keys)))


class RenderTest(unittest.TestCase):
    def test_renders_png_for_edge_cases(self):
        cases = [
            ProfileData(name="Новичок", total_cards=130),
            ProfileData(name="Ж" * 80, level=99, xp=5, xp_need=0, balance=10 ** 12, owned=130, total_cards=130,
                        rarest=RarestCard("Anti-Mage", "Легендарная", (255, 196, 64), True)),
        ]
        for d in cases:
            buf = render_profile(d)
            self.assertEqual(buf.read(8), b"\x89PNG\r\n\x1a\n")

    def test_real_avatar_is_drawn_and_bad_bytes_fall_back(self):
        import io
        from PIL import Image
        buf = io.BytesIO()
        Image.new("RGB", (256, 256), (0, 255, 0)).save(buf, "PNG")
        d = ProfileData(name="Matem", total_cards=130)
        with_avatar = Image.open(render_profile(d, buf.getvalue())).convert("RGB")
        fallback = Image.open(render_profile(d, None)).convert("RGB")
        broken = Image.open(render_profile(d, b"not an image")).convert("RGB")
        self.assertEqual(with_avatar.getpixel((107, 107)), (0, 255, 0))   # центр кола = аватар
        self.assertNotEqual(fallback.getpixel((60, 107)), (0, 255, 0))
        self.assertEqual(list(broken.getdata()), list(fallback.getdata()))   # зіпсований аватар = літера


if __name__ == "__main__":
    unittest.main()
