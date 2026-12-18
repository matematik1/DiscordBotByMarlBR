"""Тести Dota 2 Wrapped: підрахунок, кеш/API (з підміною мережі), малювання, кнопки (без Discord)."""
import asyncio
import io
import os
import tempfile
import unittest
from unittest import mock

from PIL import Image

from utils.wrapped import api, compute
from utils.wrapped.render import build_slides
from utils.wrapped.sample import HEROES, sample_data, sample_matches


class ComputeTest(unittest.TestCase):
    def test_basic_totals(self):
        d = compute.compute_wrapped(sample_matches(100), HEROES, 2026)
        self.assertEqual(d["total"], 100)
        self.assertEqual(d["wins"] + d["losses"], 100)
        self.assertEqual(sum(m["games"] for m in d["months"]), 100)
        self.assertEqual(sum(d["hours"]), 100)
        self.assertEqual(len(d["heroes_top"]), 5)

    def test_other_year_is_ignored_and_empty_is_none(self):
        self.assertIsNone(compute.compute_wrapped(sample_matches(20), HEROES, 2025))
        self.assertIsNone(compute.compute_wrapped([], HEROES, 2026))

    def test_win_side_and_streak(self):
        base = {"match_id": 1, "duration": 1800, "hero_id": 1, "start_time": 1_770_000_000, "kills": 1, "deaths": 1, "assists": 1}
        ms = [{**base, "match_id": i, "start_time": base["start_time"] + i * 4000, "player_slot": 0, "radiant_win": True} for i in range(3)]
        ms.append({**base, "match_id": 9, "start_time": base["start_time"] + 99999, "player_slot": 128, "radiant_win": True})
        d = compute.compute_wrapped(ms, HEROES, 2026)
        self.assertEqual((d["wins"], d["losses"], d["best_streak"], d["worst_streak"]), (3, 1, 3, 1))

    def test_missing_optional_fields_do_not_crash(self):
        # матчі без розбору: лише базові поля
        ms = [{"match_id": i, "player_slot": 0, "radiant_win": i % 2 == 0, "duration": 1500, "hero_id": 1,
               "start_time": 1_770_000_000 + i * 5000} for i in range(5)]
        d = compute.compute_wrapped(ms, HEROES, 2026)
        self.assertFalse(d["has_details"])
        self.assertEqual(d["avg_damage"], 0)
        self.assertIsNone(d["lane"])
        self.assertTrue(build_slides({**d, "words": [], "peers": []}, "X", None))

    def test_formatters(self):
        self.assertEqual(compute.fmt_total_time(13 * 86400 + 18 * 3600), "13 дн. 18 ч.")
        self.assertEqual(compute.fmt_duration(8 * 60 + 30), "8 мин. 30 с.")
        self.assertEqual(compute.fmt_duration(3600 + 58 * 60), "1 ч. 58 мин.")
        self.assertEqual(compute.fmt_pct(52.5), "52,5%")
        self.assertEqual(compute.fmt_int(1421076), "1 421 076")
        self.assertEqual(compute.plural(21, "матч", "матча", "матчей"), "матч")
        self.assertEqual(compute.plural(12, "матч", "матча", "матчей"), "матчей")


class RenderTest(unittest.TestCase):
    def test_all_slides_render(self):
        slides = build_slides(sample_data(), "Тест Іграшка", None)
        keys = [s.key for s in slides]
        for need in ("cover", "first", "stats", "quiz", "heroes", "ach0", "words", "arch"):
            self.assertIn(need, keys)
        for s in slides:
            self.assertEqual(Image.open(io.BytesIO(s.jpg)).size, (1080, 1350))

    def test_no_words_no_peers_skips_slides(self):
        d = sample_data()
        d["words"], d["peers"] = [], []
        keys = [s.key for s in build_slides(d, "X", None)]
        self.assertNotIn("words", keys)
        self.assertNotIn("friends", keys)

    def test_long_unicode_name(self):
        self.assertTrue(build_slides(sample_data(), "Дуже-дуже довге імʼя користувача 🔥" * 3, None))


class ApiTest(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        p = mock.patch.object(api, "WRAPPED_CACHE_FILE", os.path.join(self.dir.name, "c.json"))
        p.start()
        self.addCleanup(p.stop)
        self.addCleanup(self.dir.cleanup)

    def _fake_get(self, matches, calls):
        async def fake(session, path, params=None, timeout=60):
            calls.append(path)
            if path == "/constants/heroes":
                return {str(i): {"id": i, "localized_name": n} for i, n in HEROES.items()}
            if path.endswith("/matches"):
                return matches
            if path.endswith("/wordcloud"):
                return {"my_word_counts": {"gg": 5, "x": 9, "123": 4, "wp": 3}}
            if path.endswith("/peers"):
                return [{"account_id": 5, "personaname": "Bob", "with_games": 9, "with_win": 5},
                        {"account_id": 7, "with_games": 1, "with_win": 1}]
            return {"profile": {"personaname": "Neo"}}
        return fake

    async def test_fetch_then_cache(self):
        calls = []
        with mock.patch.object(api, "_get", self._fake_get(sample_matches(30), calls)):
            d = await api.get_wrapped(1)
            n = len(calls)
            d2 = await api.get_wrapped(1)
        self.assertEqual(len(calls), n, "друге звернення має піти з кешу")
        self.assertEqual(d["total"], 30)
        self.assertEqual(d["words"], [["gg", 5], ["wp", 3]])   # цифри й односимвольні слова відсіяні
        self.assertEqual([p["name"] for p in d["peers"]], ["Bob"])
        self.assertEqual(d2["persona"], "Neo")

    async def test_empty_year_gives_friendly_error(self):
        with mock.patch.object(api, "_get", self._fake_get([], [])):
            with self.assertRaises(api.WrappedError) as cm:
                await api.get_wrapped(2)
        self.assertIn("профиль", str(cm.exception))


class ViewTest(unittest.IsolatedAsyncioTestCase):
    async def test_quiz_flow(self):
        from utils.wrapped.wrapped_cog import WrappedView
        data = sample_data()
        slides = build_slides(data, "X", None)
        view = WrappedView(42, slides, data, "X")
        self.assertEqual(len(view.options), 4)
        self.assertIn(view.correct, view.options)
        view.i = [s.key for s in slides].index("quiz")
        view._rebuild()
        labels = [c.label for c in view.children if hasattr(c, "label") and c.label in view.options]
        self.assertEqual(sorted(labels), sorted(view.options))
        inter = mock.Mock()
        inter.response.edit_message = mock.AsyncMock()
        await view._make_answer("definitely-wrong")(inter)
        self.assertEqual(view.current().key, "heroes")
        self.assertIn(view.correct, view.notice)
        kwargs = inter.response.edit_message.call_args.kwargs
        self.assertIsNone(kwargs["attachments"])


if __name__ == "__main__":
    unittest.main()


class AvatarTest(unittest.IsolatedAsyncioTestCase):
    async def test_bad_urls_give_none(self):
        from utils.wrapped.wrapped_cog import _fetch_avatar
        self.assertIsNone(await _fetch_avatar(None))
        self.assertIsNone(await _fetch_avatar(""))
        self.assertIsNone(await _fetch_avatar("http://insecure.example/a.jpg"))


class RoleTest(unittest.IsolatedAsyncioTestCase):
    async def _view_at_end(self, member):
        from utils.wrapped.wrapped_cog import WrappedView
        data = sample_data()
        slides = build_slides(data, "X", None)
        view = WrappedView(42, slides, data, "X", member)
        inter = mock.Mock()
        inter.response.edit_message = mock.AsyncMock()
        inter.followup.send = mock.AsyncMock()
        await view._show(inter, len(slides) - 1)
        return inter

    def _member(self, has_role=False, fail=None):
        import disnake
        role = mock.Mock(mention="<@&1>")
        m = mock.Mock(spec=disnake.Member)
        m.roles = [role] if has_role else []
        m.guild.get_role.return_value = role
        m.add_roles = mock.AsyncMock(side_effect=fail)
        return m

    async def test_role_given_once_at_last_slide(self):
        m = self._member()
        inter = await self._view_at_end(m)
        m.add_roles.assert_awaited_once()
        inter.followup.send.assert_awaited_once()

    async def test_no_role_before_last_slide_or_if_already_has(self):
        m = self._member(has_role=True)
        await self._view_at_end(m)
        m.add_roles.assert_not_awaited()

    async def test_forbidden_is_swallowed(self):
        import disnake
        m = self._member(fail=disnake.Forbidden(mock.Mock(status=403, reason="x"), "no"))
        inter = await self._view_at_end(m)
        inter.followup.send.assert_not_awaited()
