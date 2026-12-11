"""Тести панелі /daily на фейкових даних (без Discord): статус, бонус, стрік, пак за 7 днів.

Запуск: python -m unittest tests.test_daily
Файли data/*.json пишуться у тимчасову теку (тест перемикає робочу директорію).
"""
import os
import tempfile
import unittest
from datetime import date, timedelta
from types import SimpleNamespace

from utils.cards import storage as cards_storage
from utils.config import DAILY_ALL_BONUS_COINS, DAILY_STREAK_PACK, DAILY_STREAK_PACK_DAYS
from utils.daily import helpers
from utils.event.dle import storage as dle_storage
from utils.storage import get_user_money
from utils.wheel import storage as wheel_storage

TODAY = "2026-12-10"
USER = SimpleNamespace(id=42, display_name="Tester")


def day(offset: int) -> str:
    return (date.fromisoformat(TODAY) + timedelta(days=offset)).isoformat()


def do_all(d: str) -> None:
    """Імітує виконання трьох активностей за дату d."""
    cards_storage.set_last_daily(USER.id, d)
    wheel_storage.record_spin(USER.id, d, "coins", 100)
    dle_storage.save_current_hero(1, "Anti-Mage")
    dle_storage.mark_solved(USER.id, 300)
    # save_current_hero ставить сьогоднішню дату системи, тому підміняємо її на потрібну
    from utils.jsonstore import update_json
    with update_json(dle_storage.DLE_HERO_FILE, default={}) as data:
        data["date"] = d


class DailyTests(unittest.TestCase):
    def setUp(self):
        self._cwd = os.getcwd()
        self._tmp = tempfile.TemporaryDirectory()
        os.chdir(self._tmp.name)

    def tearDown(self):
        os.chdir(self._cwd)
        self._tmp.cleanup()

    def status(self, d=TODAY):
        return {a.key: a.done for a in helpers.get_activities(USER.id, d)}

    def test_nothing_done(self):
        self.assertEqual(self.status(), {"card": False, "wheel": False, "dle": False})
        self.assertIsNone(helpers.claim_all_bonus(USER, TODAY))

    def test_partial_no_bonus(self):
        cards_storage.set_last_daily(USER.id, TODAY)
        wheel_storage.record_spin(USER.id, TODAY, "xp", 150)
        self.assertEqual(self.status(), {"card": True, "wheel": True, "dle": False})
        self.assertIsNone(helpers.claim_all_bonus(USER, TODAY))
        self.assertEqual(helpers.storage.get_state(USER.id)["streak"], 0)

    def test_yesterday_does_not_count(self):
        do_all(day(-1))
        self.assertEqual(self.status(TODAY), {"card": False, "wheel": False, "dle": False})

    def test_bonus_once_per_day(self):
        do_all(TODAY)
        before = int(get_user_money(USER.id).get("money", 0))
        bonus = helpers.claim_all_bonus(USER, TODAY)
        self.assertIsNotNone(bonus)
        self.assertEqual((bonus.coins, bonus.streak, bonus.pack), (DAILY_ALL_BONUS_COINS, 1, None))
        self.assertEqual(int(get_user_money(USER.id)["money"]) - before, DAILY_ALL_BONUS_COINS)
        self.assertIsNone(helpers.claim_all_bonus(USER, TODAY))   # вдруге не видається
        self.assertEqual(int(get_user_money(USER.id)["money"]) - before, DAILY_ALL_BONUS_COINS)

    def test_streak_resets_after_gap_and_pack_on_day_n(self):
        for i in range(DAILY_STREAK_PACK_DAYS):
            do_all(day(i))
            bonus = helpers.claim_all_bonus(USER, day(i))
            self.assertEqual(bonus.streak, i + 1)
            if i + 1 < DAILY_STREAK_PACK_DAYS:
                self.assertIsNone(bonus.pack)
        self.assertEqual(bonus.pack, DAILY_STREAK_PACK)
        kind, count = DAILY_STREAK_PACK
        self.assertEqual(cards_storage.get_packs(USER.id).get(kind, 0), count)
        # пропуск доби обнуляє серію
        gap = DAILY_STREAK_PACK_DAYS + 1
        do_all(day(gap))
        self.assertEqual(helpers.claim_all_bonus(USER, day(gap)).streak, 1)


if __name__ == "__main__":
    unittest.main()
