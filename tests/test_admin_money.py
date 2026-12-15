"""Тести адмінської видачі/забирання монет (give_money / take_money) без Discord.

Запуск: python -m unittest tests.test_admin_money
Логіка перевіряється і на справжньому storage (тимчасова тека), і на фейковій економіці.
Хендлери (embed + повідомлення) перевіряються з заглушкою disnake, якщо його не встановлено.
"""
import asyncio
import os
import sys
import tempfile
import types
import unittest
from types import SimpleNamespace

from utils.economy.admin_money import MAX_ADMIN_AMOUNT, MoneyInputError, apply_admin_money


class FakeStore:
    """Мінімальна фейкова економіка з тим самим інтерфейсом, що й utils.storage."""

    def __init__(self, balances=None):
        self.balances = dict(balances or {})

    def get_user_money(self, uid):
        return {"user_id": uid, "money": self.balances.get(uid, 0)}

    def add_user_money(self, uid, amount, username=None):
        self.balances[uid] = max(0, self.balances.get(uid, 0) + amount)
        return {"money": self.balances[uid]}

    def remove_user_money(self, uid, amount, username=None):
        self.balances[uid] = max(0, self.balances.get(uid, 0) - amount)
        return {"money": self.balances[uid]}


class FakeEconomyTests(unittest.TestCase):
    def test_add(self):
        s = FakeStore({1: 100})
        r = apply_admin_money(1, 250, "u", store=s)
        self.assertEqual((r.before, r.after, r.applied, r.clamped), (100, 350, 250, False))

    def test_add_new_user(self):
        r = apply_admin_money(7, 50, "new", store=FakeStore())
        self.assertEqual((r.before, r.after), (0, 50))

    def test_subtract(self):
        s = FakeStore({1: 100})
        r = apply_admin_money(1, -40, "u", store=s)
        self.assertEqual((r.before, r.after, r.applied, r.clamped), (100, 60, -40, False))

    def test_subtract_more_than_balance_clamps_to_zero(self):
        s = FakeStore({1: 30})
        r = apply_admin_money(1, -500, "u", store=s)
        self.assertEqual((r.after, r.applied, r.clamped), (0, -30, True))
        self.assertEqual(s.balances[1], 0)

    def test_subtract_from_empty(self):
        r = apply_admin_money(9, -10, "u", store=FakeStore())
        self.assertEqual((r.after, r.applied, r.clamped), (0, 0, True))

    def test_zero_rejected(self):
        s = FakeStore({1: 5})
        with self.assertRaises(MoneyInputError):
            apply_admin_money(1, 0, "u", store=s)
        self.assertEqual(s.balances[1], 5)

    def test_too_large_rejected(self):
        for v in (MAX_ADMIN_AMOUNT + 1, -(MAX_ADMIN_AMOUNT + 1)):
            with self.assertRaises(MoneyInputError):
                apply_admin_money(1, v, "u", store=FakeStore())

    def test_invalid_type(self):
        with self.assertRaises((TypeError, ValueError)):
            apply_admin_money(1, "abc", "u", store=FakeStore())


class RealStorageTests(unittest.TestCase):
    def setUp(self):
        self._cwd = os.getcwd()
        self._tmp = tempfile.TemporaryDirectory()
        os.chdir(self._tmp.name)

    def tearDown(self):
        os.chdir(self._cwd)
        self._tmp.cleanup()

    def test_roundtrip(self):
        from utils.storage import get_user_money
        apply_admin_money(5, 1000, "Tester")
        self.assertEqual(get_user_money(5)["money"], 1000)
        r = apply_admin_money(5, -300, "Tester")
        self.assertEqual(r.after, 700)
        r = apply_admin_money(5, -5000, "Tester")
        self.assertEqual((r.after, r.applied), (0, -700))
        self.assertEqual(get_user_money(5)["money"], 0)


def _install_disnake_stub():
    """Заглушка disnake для середовища без бібліотеки (хмарне середовище)."""
    try:
        import disnake  # noqa: F401
        return
    except ImportError:
        pass
    d = types.ModuleType("disnake")

    class Embed:
        def __init__(self, title=None, description=None, color=None):
            self.title, self.description, self.color = title, description, color

    class Color:
        @staticmethod
        def green(): return "green"
        @staticmethod
        def red(): return "red"

    d.Embed, d.Color = Embed, Color
    d.Member = object
    d.ApplicationCommandInteraction = object
    d.Client = object
    d.utils = SimpleNamespace(get=lambda *a, **k: None)
    ext = types.ModuleType("disnake.ext")
    cmds = types.ModuleType("disnake.ext.commands")
    cmds.Context = object
    ext.commands = cmds
    d.ext = ext
    sys.modules.update({"disnake": d, "disnake.ext": ext, "disnake.ext.commands": cmds})


class HandlerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        _install_disnake_stub()

    def setUp(self):
        self._cwd = os.getcwd()
        self._tmp = tempfile.TemporaryDirectory()
        os.chdir(self._tmp.name)
        self.user = SimpleNamespace(id=11, display_name="Target", mention="<@11>")

    def tearDown(self):
        os.chdir(self._cwd)
        self._tmp.cleanup()

    @staticmethod
    def _ctx():
        sent = []

        async def send(content=None, embed=None):
            sent.append((content, embed))
        return SimpleNamespace(send=send), sent

    @staticmethod
    def _inter():
        sent = []

        async def send_message(content=None, embed=None, ephemeral=False):
            sent.append((content, embed, ephemeral))
        return SimpleNamespace(response=SimpleNamespace(send_message=send_message)), sent

    def test_prefix_give_take_and_errors(self):
        from utils.commands.adm.subcom.money_cmd import handle_give_money, handle_take_money
        from utils.storage import get_user_money
        ctx, sent = self._ctx()
        asyncio.run(handle_give_money(ctx, self.user, 500))
        self.assertEqual(get_user_money(11)["money"], 500)
        self.assertEqual(sent[-1][1].title, "💰 Coins Granted")
        asyncio.run(handle_give_money(ctx, self.user, -200))      # мінус забирає
        self.assertEqual(get_user_money(11)["money"], 300)
        self.assertEqual(sent[-1][1].title, "💸 Coins Removed")
        asyncio.run(handle_take_money(ctx, self.user, 9999))      # більше за баланс
        self.assertEqual(get_user_money(11)["money"], 0)
        self.assertIn("cannot go below 0", sent[-1][1].description)
        n = len(sent)
        asyncio.run(handle_give_money(ctx, self.user, 0))         # нуль
        asyncio.run(handle_take_money(ctx, self.user, -5))        # take з мінусом
        self.assertTrue(all(s[1] is None and s[0].startswith("❌") for s in sent[n:]))
        self.assertEqual(get_user_money(11)["money"], 0)

    def test_slash_give_take_and_errors(self):
        from utils.slash_commands.adm.subcom.money_cmd import handle_give_money, handle_take_money
        from utils.storage import get_user_money
        inter, sent = self._inter()
        asyncio.run(handle_give_money(inter, self.user, 1000))
        asyncio.run(handle_take_money(inter, self.user, 400))
        self.assertEqual(get_user_money(11)["money"], 600)
        asyncio.run(handle_give_money(inter, self.user, 0))
        asyncio.run(handle_take_money(inter, self.user, 0))
        self.assertEqual(get_user_money(11)["money"], 600)
        self.assertTrue(sent[-1][2] and sent[-2][2])   # помилки — ephemeral
        self.assertFalse(sent[0][2])


if __name__ == "__main__":
    unittest.main()
