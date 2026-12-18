"""Тести /idea: валідація, кулдаун, ембед і публікація (без Discord).

Запуск: python -m unittest tests.test_idea
"""
import asyncio
import unittest
from types import SimpleNamespace

from utils.idea import helpers


class FakeChannel:
    def __init__(self):
        self.sent = []

    async def send(self, embed=None, view=None):
        self.sent.append(embed)


class FakeBot:
    def __init__(self, channel):
        self.channel = channel

    def get_channel(self, cid):
        return self.channel if cid == helpers.IDEA_CHANNEL_ID else None


USER = SimpleNamespace(id=7, mention="<@7>", display_name="Tester", display_avatar=None)


class IdeaTests(unittest.TestCase):
    def setUp(self):
        helpers._last_sent.clear()

    def test_validation(self):
        self.assertIsNotNone(helpers.validate_idea("abc"))
        self.assertIsNotNone(helpers.validate_idea("x" * (helpers.IDEA_MAX_LEN + 1)))
        self.assertIsNone(helpers.validate_idea("нормальная идея"))

    def test_cooldown(self):
        self.assertEqual(helpers.cooldown_left(1, now=100), 0)
        helpers.mark_sent(1, now=100)
        self.assertEqual(helpers.cooldown_left(1, now=110), helpers.IDEA_COOLDOWN_SECONDS - 10)
        self.assertEqual(helpers.cooldown_left(1, now=100 + helpers.IDEA_COOLDOWN_SECONDS), 0)

    def test_submit_posts_embed_then_cooldown(self):
        ch = FakeChannel()
        bot = FakeBot(ch)
        res = asyncio.run(helpers.submit_idea(bot, USER, "  добавить новую игру  "))
        self.assertTrue(res.startswith("✅"))
        self.assertEqual(len(ch.sent), 1)
        emb = ch.sent[0]
        self.assertEqual(emb.description, "добавить новую игру")
        self.assertIn("<@7>", emb.fields[0].value)
        self.assertIn("<t:", emb.fields[1].value)
        res2 = asyncio.run(helpers.submit_idea(bot, USER, "ещё одна идея"))
        self.assertTrue(res2.startswith("⏳"))
        self.assertEqual(len(ch.sent), 1)


if __name__ == "__main__":
    unittest.main()


class FakeMsg:
    def __init__(self, embed, bot_id=1):
        self.id = 555555555555555555
        self.embeds = [embed]
        self.author = SimpleNamespace(id=bot_id)
        self.guild = None
        self.edited = None
        self.channel = FakeChannel2()

    async def edit(self, embed=None, view=None):
        self.edited = embed


class FakeChannel2:
    def __init__(self):
        self.texts = []

    async def send(self, text):
        self.texts.append(text)


class FakeBot2:
    def __init__(self, dm_ok=True):
        self.user = SimpleNamespace(id=1)
        self.dms = []
        self.dm_ok = dm_ok

    def get_user(self, uid):
        outer = self

        class U:
            async def send(self, text):
                if not outer.dm_ok:
                    import disnake
                    raise disnake.Forbidden(SimpleNamespace(status=403, reason="x"), "no dm")
                outer.dms.append(text)
        return U()


class ApproveTests(unittest.TestCase):
    def setUp(self):
        import os, tempfile
        self._cwd = os.getcwd()
        self._tmp = tempfile.TemporaryDirectory()
        os.chdir(self._tmp.name)

    def tearDown(self):
        import os
        os.chdir(self._cwd)
        self._tmp.cleanup()

    def test_parse_id(self):
        self.assertEqual(helpers.parse_message_id("https://discord.com/channels/1/2/123456789012345678"), 123456789012345678)
        self.assertEqual(helpers.parse_message_id("123456789012345678"), 123456789012345678)
        self.assertIsNone(helpers.parse_message_id("abc"))

    def _run(self, dm_ok):
        from utils.storage import get_user_money, get_user_exp
        embed = helpers.build_idea_embed(USER, "добавить новую игру")
        msg = FakeMsg(embed)
        bot = FakeBot2(dm_ok)
        admin = SimpleNamespace(id=9, display_name="Adm")
        r1 = asyncio.run(helpers.approve_idea(bot, msg, admin))
        r2 = asyncio.run(helpers.approve_idea(bot, msg, admin))
        self.assertIn("уже принято", r2)
        self.assertEqual(get_user_money(7)["money"], helpers.IDEA_REWARD_COINS)  # нагорода лише раз
        self.assertTrue(msg.edited.title.startswith("✅"))
        return r1, msg, bot, get_user_exp(7)

    def test_approve_dm(self):
        r, msg, bot, exp = self._run(True)
        self.assertEqual(len(bot.dms), 1)
        self.assertEqual(msg.channel.texts, [])
        self.assertGreater(exp["lvl"], 1)  # 15к XP піднімають рівень

    def test_approve_dm_closed_falls_back_to_channel(self):
        r, msg, bot, exp = self._run(False)
        self.assertEqual(bot.dms, [])
        self.assertEqual(len(msg.channel.texts), 1)
        self.assertIn("<@7>", msg.channel.texts[0])


class RejectTests(ApproveTests):
    def test_reject_strikes_text_no_reward_and_blocks_approve(self):
        from utils.storage import get_user_money
        embed = helpers.build_idea_embed(USER, "строка один\n\nстрока два")
        msg = FakeMsg(embed)
        bot = FakeBot2()
        admin = SimpleNamespace(id=9, display_name="Adm")
        r = asyncio.run(helpers.reject_idea(bot, msg, admin))
        self.assertIn("отклонена", r)
        self.assertEqual(msg.edited.description, "~~строка один~~\n\n~~строка два~~")
        self.assertTrue(msg.edited.title.startswith("❌"))
        self.assertEqual(get_user_money(7)["money"], 0)
        self.assertEqual(bot.dms, [])
        self.assertEqual(msg.channel.texts, [])  # у канал теж нічого не пишемо
        # після відхилення схвалити вже не можна
        r2 = asyncio.run(helpers.approve_idea(bot, msg, admin))
        self.assertIn("уже принято", r2)
        self.assertEqual(get_user_money(7)["money"], 0)


class LoadTests(unittest.TestCase):
    def test_extension_loads_without_running_loop(self):
        """Регресія: load_extension викликається до старту циклу подій, тому cog не має створювати View в __init__."""
        import disnake
        from disnake.ext import commands
        loop = asyncio.new_event_loop()  # цикл існує, але НЕ запущений — як у main.py до bot.run()
        asyncio.set_event_loop(loop)
        self.addCleanup(loop.close)
        bot = commands.Bot(command_prefix="!", intents=disnake.Intents.none(), loop=loop)
        bot.load_extension("utils.idea.idea_cog")  # не має падати з "no running event loop"

        async def check():
            cog = bot.get_cog("IdeaCog")
            self.assertIsNotNone(cog)
            await cog.cog_load()
            self.assertTrue(any(isinstance(v, helpers.IdeaApproveView) for v in bot.persistent_views))
        asyncio.run(check())


class RejectAllTests(ApproveTests):
    def test_find_and_reject_all(self):
        from utils.idea import admin as adm
        from utils.storage import get_user_money

        def mk(i, title=None):
            e = helpers.build_idea_embed(USER, f"идея {i}")
            if title:
                e.title = title
            m = FakeMsg(e)
            m.id = 100000000000000000 + i
            return m

        pending, approved_old, foreign = mk(1), mk(2, "✅ Идея одобрена"), mk(3)
        foreign.author = SimpleNamespace(id=999)
        decided = mk(4)
        helpers.claim_approval(decided.id, 7, 9, status="rejected")
        msgs = [pending, approved_old, foreign, decided]

        class Hist:
            def __init__(s, items): s.items = items
            def __aiter__(s):
                async def g():
                    for i in s.items: yield i
                return g()

        class Chan:
            def history(self, limit=None): return Hist(msgs)

        bot = FakeBot2()
        bot.get_channel = lambda cid: Chan()
        admin = SimpleNamespace(id=9, display_name="Adm")

        async def run():
            text, view = await adm.start_reject_all(bot, admin)
            self.assertIn("**1**", text)
            self.assertIsNotNone(view)
            return await adm.reject_all_ideas(bot, admin, view.pending)
        view_n = asyncio.run(run())
        self.assertEqual(view_n, 1)
        self.assertTrue(pending.edited.title.startswith("❌"))
        self.assertEqual(bot.dms, [])
        self.assertEqual(pending.channel.texts, [])
        self.assertEqual(get_user_money(7)["money"], 0)
        # другий прохід: нічого не лишилось
        text, view = asyncio.run(adm.start_reject_all(bot, admin))
        self.assertIsNone(view)
