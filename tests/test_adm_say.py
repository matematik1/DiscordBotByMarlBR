"""Тести /adm say: payload, валідація, розбір !adm say, завантаження розширень до старту loop.

Запуск: python -m unittest tests.test_adm_say
"""
import asyncio
import unittest

from utils import adm_say


class FakeChannel:
    id = 5

    def __init__(self):
        self.sent = []

    async def send(self, **kw):
        self.sent.append(kw)


class AdmSayTests(unittest.TestCase):
    def test_plain_ping(self):
        p = adm_say.build_payload("hi", "here", False)
        self.assertEqual(p["content"], "@here hi")
        self.assertTrue(p["allowed_mentions"].everyone)

    def test_embed_no_ping(self):
        p = adm_say.build_payload("hi", "none", True)
        self.assertIsNone(p["content"])
        self.assertEqual(p["embed"].description, "hi")
        self.assertFalse(p["allowed_mentions"].everyone)

    def test_validate(self):
        self.assertIsNotNone(adm_say.validate("  ", False))
        self.assertIsNotNone(adm_say.validate("x" * 2001, False))
        self.assertIsNone(adm_say.validate("x" * 3000, True))

    def test_send(self):
        ch = FakeChannel()
        r = asyncio.run(adm_say.send_as_bot(ch, "a\nb", "none", False))
        self.assertTrue(r.startswith("✅"))
        self.assertEqual(ch.sent[0]["content"], "a\nb")

    def test_parse_prefix_keeps_newlines(self):
        t, ping, emb = adm_say.parse_prefix("!adm say <#5> --everyone --embed line1\nline2", 5)
        self.assertEqual((t, ping, emb), ("line1\nline2", "everyone", True))

    def test_extensions_load_without_running_loop(self):
        import re
        import disnake
        from disnake.ext import commands
        src = open("main.py", encoding="utf-8").read()
        exts = re.findall(r'^\s+"(utils\.[\w.]+)",?$', src, re.M)
        bot = commands.Bot(command_prefix="!", intents=disnake.Intents.default(), help_command=None, case_insensitive=True)
        for e in exts:
            bot.load_extension(e)
        self.assertIn("say", [c.name for c in bot.get_slash_command("adm").children.values()])


if __name__ == "__main__":
    unittest.main()
