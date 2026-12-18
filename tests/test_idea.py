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

    async def send(self, embed=None):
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
