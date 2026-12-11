"""Запуск: python -m unittest tests.test_quests  (disnake не потрібен)."""
import os
import tempfile
import unittest
from datetime import datetime
from unittest import mock
from zoneinfo import ZoneInfo

from utils.jsonstore import read_json
from utils.quests import core

KY = ZoneInfo("Europe/Kyiv")
MON1 = datetime(2026, 12, 7, 10, 0, tzinfo=KY)      # понеділок
WED1 = datetime(2026, 12, 9, 10, 0, tzinfo=KY)
MON2 = datetime(2026, 12, 14, 0, 5, tzinfo=KY)
LATE = datetime(2026, 12, 23, 18, 0, tzinfo=KY)     # бот був офлайн два понеділки


class QuestsTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.patches = [mock.patch.object(core, "QUESTS_FILE", os.path.join(self.dir.name, "quests.json"))]
        self.grants = []
        self.patches.append(mock.patch.object(core, "_grant", lambda uid, name, coins=0, packs=0: self.grants.append((uid, coins, packs))))
        for p in self.patches:
            p.start()

    def tearDown(self):
        mock.patch.stopall()
        self.dir.cleanup()

    def test_week_start_monday(self):
        self.assertEqual(core.week_start(MON1), "2026-12-07")
        self.assertEqual(core.week_start(WED1), "2026-12-07")
        self.assertEqual(core.week_start(datetime(2026, 12, 13, 23, 59, tzinfo=KY)), "2026-12-07")
        self.assertEqual(core.week_start(MON2), "2026-12-14")

    def test_roll_is_deterministic_and_distinct(self):
        a, b = core.roll_quests("2026-12-07"), core.roll_quests("2026-12-07")
        self.assertEqual(a, b)
        self.assertEqual(len(a), 3)
        self.assertEqual(len({q["id"] for q in a}), 3)

    def _quest_event(self, now=WED1):
        q = core.get_user_weekly_stats(1, now)["quests"][0]
        return q, core._POOL[q["id"]]["event"]

    def test_progress_and_reward_once(self):
        q, ev = self._quest_event()
        done = []
        for _ in range(q["target"] + 3):          # зайві події не дають другої нагороди
            done += core.record_event(1, ev, 1, "A", WED1)
        self.assertEqual(len(done), 1)
        self.assertEqual([g for g in self.grants if g[1] == q["coins"]], [(1, q["coins"], 0)])
        s = core.get_user_weekly_stats(1, WED1)
        self.assertEqual(s["completed"], 1)
        self.assertEqual(s["quests"][0]["progress"], q["target"])
        self.assertGreater(s["points"], 0)

    def test_all_done_gives_pack_once(self):
        for _ in range(2):
            for q in core.get_user_weekly_stats(1, WED1)["quests"]:
                core.record_event(1, core._POOL[q["id"]]["event"], q["target"], "A", WED1)
        self.assertEqual(sum(g[2] for g in self.grants), 1)
        self.assertTrue(core.get_user_weekly_stats(1, WED1)["all_done"])

    def test_other_event_does_not_progress(self):
        core.record_event(1, "unknown_event", 5, "A", WED1)
        self.assertEqual(core.get_user_weekly_stats(1, WED1)["completed"], 0)

    def test_rollover_archives_top_and_pays(self):
        core.record_event(1, "duel_win", 5, "A", WED1)   # 50 оч.
        core.record_event(2, "dle_win", 1, "B", WED1)    # 15 оч.
        core.record_event(3, "pack_open", 1, "C", WED1)  # 4 оч.
        self.grants.clear()
        s = core.get_user_weekly_stats(1, MON2)          # перше звернення нового тижня
        self.assertEqual(s["week"], "2026-12-14")
        self.assertEqual(s["points"], 0)
        self.assertEqual(s["title"], core.QUEST_TOP_TITLES[0])
        self.assertEqual([r["user_id"] for r in core.get_last_week_top(MON2)["top"]], ["1", "2", "3"])
        self.assertEqual(self.grants, [(1, 3000, 0), (2, 2000, 0), (3, 1000, 0)])
        core.get_user_weekly_stats(1, MON2)              # повторно виплат немає
        self.assertEqual(len(self.grants), 3)
        self.assertEqual(core.get_weekly_top(now=MON2), [])

    def test_rollover_when_bot_offline_for_weeks(self):
        core.record_event(1, "duel_win", 1, "A", WED1)
        self.grants.clear()
        s = core.get_user_weekly_stats(1, LATE)          # перший виклик через 2 тижні
        self.assertEqual(s["week"], "2026-12-21")
        self.assertEqual(core.get_last_week_top(LATE)["week"], "2026-12-07")
        self.assertEqual(self.grants, [(1, 3000, 0)])

    def test_empty_week_does_not_pay(self):
        core.ensure_current_week(WED1)
        core.ensure_current_week(MON2)
        self.assertEqual(self.grants, [])
        self.assertEqual(read_json(core.QUESTS_FILE)["week"], "2026-12-14")

    def test_safe_record_swallows_errors(self):
        with mock.patch.object(core, "record_event", side_effect=RuntimeError("x")):
            core.safe_record(1, "duel_win")


if __name__ == "__main__":
    unittest.main()
