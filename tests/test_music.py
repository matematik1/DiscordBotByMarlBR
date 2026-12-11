"""Запуск: python -m unittest tests.test_music  (мережа і голосове не потрібні; плеєр тестується з підміною)."""
import asyncio
import io
import unittest
from types import SimpleNamespace
from unittest import mock

from PIL import Image

from utils.music import sources
from utils.music.queue import LOOP_OFF, LOOP_QUEUE, LOOP_TRACK, MusicQueue, Track, format_duration
from utils.music.render import render_now_playing
from utils.music.sources import MusicError, parse_query

SP_ID = "4uLU6hMCjMI75M1A2tKUQC"


class ParseQueryTest(unittest.TestCase):
    def test_plain_search_uses_default_source(self):
        q = parse_query("daft punk one more time", "youtube")
        self.assertEqual((q.kind, q.value, q.source), ("search", "daft punk one more time", "youtube"))

    def test_prefix_selects_source(self):
        self.assertEqual(parse_query("sc: lofi beats").source, "soundcloud")
        self.assertEqual(parse_query("SP:Numb").source, "spotify")
        self.assertEqual(parse_query("ym: Кино - Группа крови").value, "Кино - Группа крови")

    def test_unknown_prefix_is_just_text(self):
        q = parse_query("re: zero ost", "youtube")
        self.assertEqual((q.kind, q.value), ("search", "re: zero ost"))

    def test_spotify_links(self):
        for text in (f"https://open.spotify.com/track/{SP_ID}?si=abc", f"https://open.spotify.com/intl-ru/track/{SP_ID}",
                     f"spotify:track:{SP_ID}"):
            q = parse_query(text)
            self.assertEqual((q.kind, q.value), ("spotify_track", SP_ID), text)
        self.assertEqual(parse_query(f"https://open.spotify.com/playlist/{SP_ID}").kind, "spotify_playlist")
        self.assertEqual(parse_query(f"<https://open.spotify.com/album/{SP_ID}>").kind, "spotify_album")

    def test_yandex_links(self):
        q = parse_query("https://music.yandex.ru/album/123/track/456")
        self.assertEqual((q.kind, q.value), ("yandex_track", "456:123"))
        self.assertEqual(parse_query("https://music.yandex.ru/album/123").kind, "yandex_album")
        q = parse_query("https://music.yandex.ru/users/some.user/playlists/1000?utm=1")
        self.assertEqual((q.kind, q.value, q.extra), ("yandex_playlist", "1000", "some.user"))
        with self.assertRaises(MusicError):
            parse_query("https://music.yandex.ru/artist/5")

    def test_youtube_soundcloud_links(self):
        self.assertEqual(parse_query("https://youtu.be/dQw4w9WgXcQ").source, "youtube")
        self.assertEqual(parse_query("https://www.youtube.com/playlist?list=PL123").kind, "web")
        self.assertEqual(parse_query("https://soundcloud.com/artist/track").source, "soundcloud")

    def test_foreign_and_empty_rejected(self):
        for bad in ("https://evil.example/file.mp3", "http://169.254.169.254/latest", "", "   "):
            with self.assertRaises(MusicError, msg=bad):
                parse_query(bad)


class QueueTest(unittest.TestCase):
    def setUp(self):
        self.q = MusicQueue(max_size=5)
        self.t = [Track(title=f"t{i}", duration=60) for i in range(4)]

    def test_add_and_advance(self):
        self.assertEqual(self.q.add(self.t[0]), 1)
        self.assertEqual(self.q.add(self.t[1]), 2)
        self.assertEqual(self.q.advance().title, "t0")
        self.assertEqual(self.q.advance().title, "t1")
        self.assertIsNone(self.q.advance())
        self.assertIsNone(self.q.current)

    def test_size_limit(self):
        self.assertEqual(self.q.add_many([Track(title=str(i)) for i in range(9)]), 5)
        self.assertEqual(self.q.add(Track(title="x")), 0)

    def test_loop_track_and_manual_skip(self):
        self.q.add_many(self.t[:2])
        self.q.advance()
        self.q.loop = LOOP_TRACK
        self.assertEqual(self.q.advance().title, "t0")          # природний кінець: повтор
        self.assertEqual(self.q.advance(skipped=True).title, "t1")   # ручний пропуск ігнорує повтор

    def test_loop_queue_cycles(self):
        self.q.add_many(self.t[:2])
        self.q.loop = LOOP_QUEUE
        seen = [self.q.advance().title for _ in range(5)]
        self.assertEqual(seen, ["t0", "t1", "t0", "t1", "t0"])

    def test_remove_move_shuffle_clear(self):
        self.q.add_many(self.t)
        self.assertEqual(self.q.remove(2).title, "t1")
        self.assertIsNone(self.q.remove(9))
        self.q.move(3, 1)
        self.assertEqual([t.title for t in self.q.items], ["t3", "t0", "t2"])
        before = sorted(t.title for t in self.q.items)
        self.q.shuffle()
        self.assertEqual(sorted(t.title for t in self.q.items), before)
        self.assertEqual(self.q.clear(), 3)

    def test_cycle_loop_and_pages(self):
        self.assertEqual([self.q.cycle_loop() for _ in range(3)], [LOOP_TRACK, LOOP_QUEUE, LOOP_OFF])
        big = MusicQueue(max_size=100)
        big.add_many([Track(title=str(i)) for i in range(25)])
        items, first, pages = big.page(2)
        self.assertEqual((len(items), first, pages), (5, 21, 3))
        self.assertEqual(big.page(99)[1], 21)   # сторінка обрізається

    def test_format_duration(self):
        self.assertEqual(format_duration(None), "—")
        self.assertEqual(format_duration(65), "1:05")
        self.assertEqual(format_duration(3725), "1:02:05")


class ConvertTest(unittest.TestCase):
    def test_track_from_entry(self):
        t = sources.track_from_entry({"title": " Song ", "id": "abc", "duration": 200.0, "uploader": "Chan",
                                      "thumbnails": [{"url": "https://i/1"}, {"url": "https://i/2"}]}, "youtube")
        self.assertEqual((t.title, t.artist, t.duration, t.thumbnail), ("Song", "Chan", 200, "https://i/2"))
        self.assertEqual(t.url, "https://www.youtube.com/watch?v=abc")

    def test_live_and_too_long_skipped(self):
        self.assertIsNone(sources.track_from_entry({"title": "x", "id": "1", "is_live": True}, "youtube"))
        self.assertIsNone(sources.track_from_entry({"title": "x", "id": "1", "duration": 99999}, "youtube"))
        self.assertIsNone(sources.track_from_entry({"title": "no url"}, "soundcloud"))

    def test_pick_best_match_by_duration(self):
        a, b, c = (Track(title=n, duration=d) for n, d in (("live", 500), ("studio", 214), ("remix", 300)))
        self.assertIs(sources.pick_best_match([a, b, c], 210), b)
        self.assertIs(sources.pick_best_match([a, c], 100), a)      # нічого схожого: перший
        self.assertIs(sources.pick_best_match([a, b], None), a)
        self.assertIsNone(sources.pick_best_match([], 100))

    def test_spotify_items_playlist_album_and_local(self):
        raw = {"type": "track", "name": "Numb", "duration_ms": 187000, "artists": [{"name": "Linkin Park"}, {"name": "X"}],
               "album": {"images": [{"url": "https://i.scdn.co/a"}]}, "external_urls": {"spotify": "https://open.spotify.com/track/1"}}
        items = [{"track": raw}, {"track": {"is_local": True, "name": "local"}}, {"track": None}, {"item": raw}, raw]
        out = sources._spotify_items(items)
        self.assertEqual(len(out), 3)
        self.assertEqual((out[0].title, out[0].artist, out[0].duration, out[0].source), ("Numb", "Linkin Park, X", 187, "spotify"))
        self.assertEqual(out[0].search_query, "Linkin Park, X - Numb")
        self.assertTrue(out[0].needs_resolve)

    def test_yandex_track(self):
        obj = SimpleNamespace(id=456, title="Группа крови", version="remaster", available=True, duration_ms=283000,
                              artists=[SimpleNamespace(name="Кино")], cover_uri="avatars.yandex.net/get-music/1/%%",
                              albums=[SimpleNamespace(id=123)])
        t = sources.yandex_track(obj)
        self.assertEqual((t.title, t.artist, t.duration), ("Группа крови (remaster)", "Кино", 283))
        self.assertEqual(t.thumbnail, "https://avatars.yandex.net/get-music/1/400x400")
        self.assertEqual(t.url, "https://music.yandex.ru/album/123/track/456")
        self.assertIsNone(sources.yandex_track(SimpleNamespace(title="n/a", available=False)))


class ResolveTest(unittest.IsolatedAsyncioTestCase):
    async def test_resolve_falls_back_to_second_source(self):
        track = Track(title="Numb", artist="Linkin Park", duration=187, source="spotify", url="https://open.spotify.com/track/1")
        calls = []

        async def fake_search(query, source, limit=5):
            calls.append(source)
            if source == "youtube":
                raise MusicError("youtube down")
            return [Track(title="Numb", duration=186, url="https://soundcloud.com/lp/numb", source="soundcloud")]

        with mock.patch.object(sources, "search_ytdlp", fake_search):
            await sources.resolve_track(track)
        self.assertEqual(calls, ["youtube", "soundcloud"])
        self.assertEqual((track.stream_source, track.stream_page), ("soundcloud", "https://soundcloud.com/lp/numb"))
        self.assertEqual(track.url, "https://open.spotify.com/track/1")   # посилання для показу не затирається

    async def test_resolve_fails_when_nothing_found(self):
        async def empty(query, source, limit=5):
            return []
        with mock.patch.object(sources, "search_ytdlp", empty), self.assertRaises(MusicError):
            await sources.resolve_track(Track(title="zzz", source="yandex"))

    async def test_spotify_without_keys_gives_hint(self):
        with mock.patch.object(sources, "SPOTIFY_CLIENT_ID", None), self.assertRaises(MusicError) as cm:
            await sources.load_spotify("track", SP_ID)
        self.assertIn("SPOTIFY_CLIENT_ID", str(cm.exception))


class DisabledServicesTest(unittest.IsolatedAsyncioTestCase):
    """Без ключів у .env Spotify/Яндекс не роблять жодних запитів, YouTube/SoundCloud працюють."""

    async def test_yandex_without_token_makes_no_calls(self):
        with mock.patch.object(sources, "YANDEX_MUSIC_TOKEN", None), \
                mock.patch.object(sources, "search_ytdlp") as yt, mock.patch.object(sources, "_run") as run:
            for text in ("ym: Кино", "https://music.yandex.ru/album/1/track/2", "https://music.yandex.ru/album/1"):
                with self.assertRaises(MusicError) as cm:
                    await sources.resolve_query(text)
                self.assertIn("Яндекс Музыка не настроена", str(cm.exception))
            with self.assertRaises(MusicError):
                await sources.search_tracks("x", "yandex")
            yt.assert_not_called()
            run.assert_not_called()

    async def test_spotify_without_keys_makes_no_calls(self):
        with mock.patch.object(sources, "SPOTIFY_CLIENT_ID", None), mock.patch.object(sources, "search_ytdlp") as yt, \
                mock.patch.object(sources.aiohttp, "ClientSession") as sess:
            for text in (f"https://open.spotify.com/playlist/{SP_ID}", "sp: Numb"):
                with self.assertRaises(MusicError) as cm:
                    await sources.resolve_query(text)
                self.assertIn("Spotify не настроен", str(cm.exception))
            yt.assert_not_called()
            sess.assert_not_called()

    async def test_youtube_soundcloud_work_without_any_keys(self):
        async def fake(query, source, limit=5):
            return [Track(title="ok", url="https://x/ok", source=source)]
        with mock.patch.object(sources, "SPOTIFY_CLIENT_ID", None), mock.patch.object(sources, "YANDEX_MUSIC_TOKEN", None), \
                mock.patch.object(sources, "search_ytdlp", fake):
            _, tracks = await sources.resolve_query("sc: lofi")
            self.assertEqual(tracks[0].source, "soundcloud")
            _, tracks = await sources.resolve_query("lofi")
            self.assertEqual(tracks[0].source, "youtube")


class BlockedSourcesTest(unittest.IsolatedAsyncioTestCase):
    def test_is_blocked_detection(self):
        for text in ("ERROR: [youtube] x: Sign in to confirm you’re not a bot. Use --cookies",
                     "[soundcloud:search] Unable to download webpage: HTTP Error 403: Forbidden", "HTTP Error 429: Too Many Requests"):
            self.assertTrue(sources.is_blocked(Exception(text)), text)
        self.assertFalse(sources.is_blocked(Exception("Video unavailable")))

    def test_ytdl_options_cookies_and_proxy(self):
        import os
        import tempfile
        with tempfile.NamedTemporaryFile(suffix=".txt") as f, \
                mock.patch.object(sources, "YTDLP_COOKIES_FILE", f.name), mock.patch.object(sources, "YTDLP_PROXY", "http://p:1"):
            opts = sources._ytdl().params
            self.assertEqual((opts["cookiefile"], opts["proxy"]), (f.name, "http://p:1"))
        with mock.patch.object(sources, "YTDLP_COOKIES_FILE", "/нема/cookies.txt"), mock.patch.object(sources, "YTDLP_PROXY", None), \
                mock.patch.object(sources, "DEFAULT_COOKIES_FILE", "/нема/root.txt"):
            opts = sources._ytdl().params
            self.assertNotIn("cookiefile", opts)
            self.assertNotIn("proxy", opts)

    def test_cookies_txt_in_project_root_is_picked_up_automatically(self):
        import os
        import tempfile
        self.assertEqual(os.path.basename(sources.DEFAULT_COOKIES_FILE), "cookies.txt")
        self.assertTrue(os.path.isfile(os.path.join(os.path.dirname(sources.DEFAULT_COOKIES_FILE), "main.py")))   # корінь = поруч із main.py
        with tempfile.NamedTemporaryFile(suffix=".txt") as root, tempfile.NamedTemporaryFile(suffix=".txt") as custom:
            with mock.patch.object(sources, "YTDLP_COOKIES_FILE", None), mock.patch.object(sources, "DEFAULT_COOKIES_FILE", root.name):
                self.assertEqual(sources._ytdl().params["cookiefile"], root.name)
            with mock.patch.object(sources, "YTDLP_COOKIES_FILE", custom.name), mock.patch.object(sources, "DEFAULT_COOKIES_FILE", root.name):
                self.assertEqual(sources._ytdl().params["cookiefile"], custom.name)   # явна змінна має пріоритет
        with mock.patch.object(sources, "YTDLP_COOKIES_FILE", None), mock.patch.object(sources, "DEFAULT_COOKIES_FILE", "/нема/c.txt"):
            self.assertNotIn("cookiefile", sources._ytdl().params)

    async def test_blocked_message_is_clear_and_short(self):
        def boom(*a, **k):
            raise Exception("ERROR: [soundcloud:search] Unable to download webpage: HTTP Error 403: Forbidden\n" + "x" * 500)
        with mock.patch.object(sources, "_extract", boom), self.assertRaises(sources.SourceBlocked) as cm:
            await sources.search_ytdlp("q", "soundcloud")
        msg = str(cm.exception)
        self.assertIn("SoundCloud", msg)
        self.assertIn("YTDLP_COOKIES_FILE", msg)
        self.assertLess(len(msg), 400)

    async def test_youtube_search_falls_back_to_soundcloud(self):
        async def fake(query, source, limit=5):
            if source == "youtube":
                raise sources.SourceBlocked("yt blocked")
            return [Track(title="sc", url="https://soundcloud.com/a/b", source="soundcloud")]
        with mock.patch.object(sources, "search_ytdlp", fake):
            found = await sources.search_tracks("q", "youtube")
        self.assertEqual(found[0].source, "soundcloud")

    async def test_both_blocked_reports_reason(self):
        async def fake(query, source, limit=5):
            raise sources.SourceBlocked(f"{source} blocked")
        with mock.patch.object(sources, "search_ytdlp", fake), self.assertRaises(sources.SourceBlocked) as cm:
            await sources.search_tracks("q", "youtube")
        self.assertIn("youtube", str(cm.exception))

    async def test_stream_retries_with_other_youtube_clients(self):
        calls = []

        def fake_extract(url, **opts):
            calls.append(opts.get("extractor_args"))
            if not opts.get("extractor_args"):
                raise Exception("Sign in to confirm you’re not a bot")
            return {"url": "https://stream/ok"}
        with mock.patch.object(sources, "_extract", fake_extract):
            stream, _ = await sources.get_stream_url("https://www.youtube.com/watch?v=1")
        self.assertEqual(stream, "https://stream/ok")
        self.assertEqual(calls[0], None)
        self.assertIn("player_client", calls[1]["youtube"])

    async def test_prepare_stream_falls_back_to_soundcloud(self):
        track = Track(title="1000-7", artist="fem.love - Topic", duration=180, url="https://www.youtube.com/watch?v=1", source="youtube")
        seen = []

        async def fake_stream(page):
            seen.append(page)
            if "youtube" in page:
                raise sources.SourceBlocked("blocked")
            return "https://stream/sc", {}

        async def fake_search(query, source, limit=5):
            self.assertEqual((query, source), ("fem.love - 1000-7", "soundcloud"))
            return [Track(title="1000-7", duration=181, url="https://soundcloud.com/f/1000", source="soundcloud")]
        with mock.patch.object(sources, "get_stream_url", fake_stream), mock.patch.object(sources, "search_ytdlp", fake_search):
            stream, _ = await sources.prepare_stream(track)
        self.assertEqual((stream, track.stream_source), ("https://stream/sc", "soundcloud"))


class FakeResp:
    def __init__(self, status=200, data=None, text=""):
        self.status, self._data, self._text = status, data or {}, text

    async def __aenter__(self): return self
    async def __aexit__(self, *a): return False
    async def json(self): return self._data
    async def text(self): return self._text


class FakeSession:
    def __init__(self, get_resp, token_resp=None, error=None):
        self.get_resp, self.token_resp, self.error = get_resp, token_resp or FakeResp(200, {"access_token": "t", "expires_in": 3600}), error

    def post(self, *a, **k): return self.token_resp

    def get(self, *a, **k):
        if self.error:
            raise self.error
        return self.get_resp


class DiagnosticsTest(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        sources._spotify_token.update(value=None, expires=0.0)
        patch = [mock.patch.object(sources, "SPOTIFY_CLIENT_ID", "id"), mock.patch.object(sources, "SPOTIFY_CLIENT_SECRET", "sec")]
        for p in patch:
            p.start()
            self.addCleanup(p.stop)

    async def test_web_link_failure_is_logged_with_real_reason(self):
        def boom(*a, **k):
            raise Exception("ERROR: [youtube] abc: Video unavailable. This video is not available")
        with mock.patch.object(sources, "_extract", boom), self.assertLogs("music", "WARNING") as logs, \
                self.assertRaises(MusicError) as cm:
            await sources.load_web_url("https://www.youtube.com/watch?v=abc", "youtube")
        joined = "\n".join(logs.output)
        self.assertIn("youtube", joined)
        self.assertIn("Video unavailable", joined)
        self.assertIn("недоступен", str(cm.exception))

    async def test_web_link_private_and_unknown_get_own_messages(self):
        for text, expect in (("Private video. Sign in if you've been granted access", "приватное"), ("weird failure", "Подробности в консоли")):
            def boom(*a, **k):
                raise Exception(text)
            with mock.patch.object(sources, "_extract", boom), self.assertRaises(MusicError) as cm:
                await sources.load_web_url("https://youtu.be/x", "youtube")
            self.assertIn(expect, str(cm.exception))

    async def test_web_link_bot_check_gets_blocked_message(self):
        def boom(*a, **k):
            raise Exception("Sign in to confirm you’re not a bot")
        with mock.patch.object(sources, "_extract", boom), self.assertRaises(sources.SourceBlocked):
            await sources.load_web_url("https://youtu.be/x", "youtube")

    async def test_spotify_statuses(self):
        cases = {403: "публичный ключ", 404: "удалена или приватная", 401: "отклонил токен", 429: "подождать", 500: "ошибку 500"}
        for status, expect in cases.items():
            sources._spotify_token.update(value=None, expires=0.0)
            with self.assertLogs("music", "WARNING"), self.assertRaises(MusicError) as cm:
                await sources._spotify_get(FakeSession(FakeResp(status, text="boom")), "playlists/x")
            self.assertIn(expect, str(cm.exception), status)

    async def test_spotify_network_error_and_bad_keys(self):
        import aiohttp
        with self.assertLogs("music", "WARNING"), self.assertRaises(MusicError) as cm:
            await sources._spotify_get(FakeSession(None, error=aiohttp.ClientConnectionError("down")), "tracks/x")
        self.assertIn("связаться", str(cm.exception))
        sources._spotify_token.update(value=None, expires=0.0)
        with self.assertLogs("music", "WARNING"), self.assertRaises(MusicError) as cm:
            await sources._spotify_get(FakeSession(None, token_resp=FakeResp(400, text="invalid_client")), "tracks/x")
        self.assertIn("ключи", str(cm.exception))

    async def test_spotify_playlist_album_track_loading(self):
        track = {"type": "track", "name": "Numb", "duration_ms": 187000, "artists": [{"name": "LP"}],
                 "album": {"images": [{"url": "https://i/a"}]}, "external_urls": {"spotify": "https://open.spotify.com/track/1"}}
        pages = {
            f"tracks/{SP_ID}": track,
            f"albums/{SP_ID}": {"name": "Meteora", "images": [{"url": "https://i/c"}], "artists": [{"name": "LP"}],
                                "tracks": {"items": [{"type": "track", "name": "Faint", "duration_ms": 162000, "artists": []}], "next": None}},
            f"playlists/{SP_ID}": {"name": "Mix", "images": [], "tracks": {"items": [{"track": track}], "next": "https://api.spotify.com/v1/p?page=2"}},
            "https://api.spotify.com/v1/p?page=2": {"items": [{"track": dict(track, name="Two")}], "next": None},
        }

        async def fake_get(session, path, params=None):
            return pages[path]
        with mock.patch.object(sources, "_spotify_get", fake_get):
            name, tracks = await sources.load_spotify("track", SP_ID)
            self.assertEqual((name, len(tracks), tracks[0].source), ("Numb", 1, "spotify"))
            name, tracks = await sources.load_spotify("album", SP_ID)
            self.assertEqual((name, tracks[0].title, tracks[0].artist, tracks[0].thumbnail), ("Meteora", "Faint", "LP", "https://i/c"))
            name, tracks = await sources.load_spotify("playlist", SP_ID)
            self.assertEqual((name, [t.title for t in tracks]), ("Mix", ["Numb", "Two"]))

    def test_spotify_url_variants(self):
        for text, kind in ((f"https://open.spotify.com/playlist/{SP_ID}?si=abc123", "spotify_playlist"),
                           (f"https://open.spotify.com/intl-uk/album/{SP_ID}?si=x", "spotify_album"),
                           (f"https://open.spotify.com/intl-pt-br/track/{SP_ID}", "spotify_track"),
                           (f"spotify:playlist:{SP_ID}", "spotify_playlist")):
            q = parse_query(text)
            self.assertEqual((q.kind, q.value), (kind, SP_ID), text)


class JsRuntimeAndFormatsTest(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        sources._runtimes_cache = None
        self.addCleanup(setattr, sources, "_runtimes_cache", None)

    def test_runtime_found_in_path(self):
        with mock.patch.object(sources.shutil, "which", lambda n, path=None: f"/usr/bin/{n}" if n in ("node", "deno") else None):
            self.assertEqual(list(sources._find_runtimes()), ["deno", "node"])

    def test_runtime_from_home_deno_dir(self):
        import os
        import tempfile
        with tempfile.TemporaryDirectory() as home:
            os.makedirs(os.path.join(home, ".deno", "bin"))
            exe = os.path.join(home, ".deno", "bin", "deno")
            open(exe, "w").close()
            with mock.patch.object(sources.os.path, "expanduser", lambda p: home), \
                    mock.patch.object(sources.shutil, "which", lambda n, path=None: exe if (path and n == "deno") else None):
                self.assertEqual(sources._find_runtimes(), {"deno": {"path": exe}})

    def test_runtime_from_python_package(self):
        import os
        import sys
        import tempfile
        with tempfile.NamedTemporaryFile() as f:
            fake = SimpleNamespace(find_deno_bin=lambda: f.name)
            with mock.patch.dict(sys.modules, {"deno": fake}), mock.patch.object(sources.shutil, "which", lambda n, path=None: None):
                self.assertEqual(sources._find_runtimes(), {"deno": {"path": f.name}})

    def test_no_runtime_gives_exact_command(self):
        import sys
        with mock.patch.dict(sys.modules, {"deno": None}), mock.patch.object(sources.shutil, "which", lambda n, path=None: None), \
                mock.patch.object(sources.os.path, "expanduser", lambda p: "/нема"):
            self.assertEqual(sources._find_runtimes(), {})
        text = sources.formats_text(False)
        self.assertIn('pip install -U deno "yt-dlp[default]"', text)
        self.assertNotIn("deno", sources.formats_text(True).split("Администратору")[0])

    def test_runtime_passed_to_ytdlp(self):
        with mock.patch.object(sources, "_find_runtimes", lambda: {"deno": {"path": "/x/deno"}}):
            self.assertEqual(sources._ytdl().params["js_runtimes"], {"deno": {"path": "/x/deno"}})

    async def test_web_link_does_not_require_formats(self):
        seen = {}

        def fake_extract(url, **opts):
            seen.update(opts)
            return {"id": "tbUKBbxotbs", "title": "1000-7", "duration": 150, "uploader": "fem.love"}
        with mock.patch.object(sources, "_extract", fake_extract):
            tracks = await sources.load_web_url("https://www.youtube.com/watch?v=tbUKBbxotbs", "youtube")
        self.assertTrue(seen["ignore_no_formats_error"])
        self.assertEqual(tracks[0].title, "1000-7")

    async def test_format_missing_walks_clients_and_logs_winner(self):
        tried = []

        def fake_extract(url, **opts):
            clients = (opts.get("extractor_args") or {}).get("youtube", {}).get("player_client")
            tried.append(clients)
            if clients != ["tv"]:
                raise Exception("ERROR: [youtube] x: Requested format is not available. Use --list-formats")
            return {"url": "https://stream/tv"}
        with mock.patch.object(sources, "_extract", fake_extract), self.assertLogs("music", "INFO") as logs:
            stream, _ = await sources.get_stream_url("https://www.youtube.com/watch?v=x")
        self.assertEqual(stream, "https://stream/tv")
        self.assertEqual(tried, [None, ["web", "default"], ["tv"]])
        self.assertTrue(any("['tv']" in line and "взято" in line for line in logs.output))

    async def test_format_missing_everywhere_gives_admin_hint(self):
        def fake_extract(url, **opts):
            raise Exception("Requested format is not available")
        with mock.patch.object(sources, "_extract", fake_extract), mock.patch.object(sources, "_find_runtimes", lambda: {}), \
                self.assertRaises(sources.FormatsUnavailable) as cm:
            await sources.get_stream_url("https://www.youtube.com/watch?v=x")
        self.assertIn("pip install -U deno", str(cm.exception))

    async def test_unrelated_error_stops_without_client_loop(self):
        calls = []

        def fake_extract(url, **opts):
            calls.append(1)
            raise Exception("Video unavailable")
        with mock.patch.object(sources, "_extract", fake_extract), self.assertRaises(MusicError):
            await sources.get_stream_url("https://www.youtube.com/watch?v=x")
        self.assertEqual(len(calls), 1)


class AutocompleteTest(unittest.IsolatedAsyncioTestCase):
    async def test_labels_and_values(self):
        from utils.music import actions
        actions._AC_CACHE.clear()
        calls = []

        async def fake(query, source, limit=5):
            calls.append(source)
            return [Track(title="1000-7", artist="fem.love", url="https://www.youtube.com/watch?v=1", source="youtube"),
                    Track(title="Long", artist="A", url="https://soundcloud.com/" + "x" * 120, source="soundcloud")]
        with mock.patch.object(actions, "search_tracks", fake):
            out = await actions.autocomplete("1000-7")
            again = await actions.autocomplete("1000-7")
        self.assertEqual(out["fem.love — 1000-7"], "https://www.youtube.com/watch?v=1")
        self.assertEqual(out["A — Long"], "A - Long")          # надто довге посилання: підставляємо назву
        self.assertEqual(out, again)
        self.assertEqual(len(calls), 1)                         # другий виклик із кешу

    async def test_skips_short_urls_errors_and_timeouts(self):
        from utils.music import actions
        actions._AC_CACHE.clear()

        async def slow(query, source, limit=5):
            await asyncio.sleep(10)
        with mock.patch.object(actions, "search_tracks", slow), mock.patch.object(actions, "_AC_TIMEOUT", 0.05):
            self.assertEqual(await actions.autocomplete("долгий запрос"), {})
        self.assertEqual(await actions.autocomplete("ab"), {})
        self.assertEqual(await actions.autocomplete("https://youtu.be/x"), {})


class RenderTest(unittest.TestCase):
    def test_card_without_and_with_cover(self):
        track = Track(title="Очень длинное название трека " * 4, artist="Артист", duration=215, source="spotify", requester_name="Matem")
        track.stream_source = "youtube"
        for cover in (None, b"not an image"):
            img = Image.open(io.BytesIO(render_now_playing(track, cover, queue_len=3)))
            self.assertEqual(img.size, (920, 300))
        buf = io.BytesIO()
        Image.new("RGB", (64, 64), (10, 120, 200)).save(buf, "PNG")
        self.assertEqual(Image.open(io.BytesIO(render_now_playing(track, buf.getvalue()))).size, (920, 300))


try:
    import disnake  # noqa: F401
    HAS_DISNAKE = True
except ImportError:
    HAS_DISNAKE = False


class FakeVC:
    """Підміна голосового клієнта: play() запамʼятовує after, finish() імітує кінець треку."""

    def __init__(self):
        self.after, self.playing, self.paused, self.source = None, False, False, None
        self.channel = SimpleNamespace(members=[])

    def is_connected(self): return True
    def is_playing(self): return self.playing and not self.paused
    def is_paused(self): return self.paused

    def play(self, source, after=None):
        self.after, self.playing, self.source = after, True, source

    def stop(self):
        self.playing = False

    def pause(self): self.paused = True
    def resume(self): self.paused = False

    def finish(self):
        self.playing = False
        self.after(None)


class FakeVolume:
    def __init__(self, src, volume=1.0):
        self.src, self.volume = src, volume


@unittest.skipUnless(HAS_DISNAKE, "потрібен disnake")
class PlayerTest(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        from utils.music import player as pl
        self.pl = pl
        self.vc = FakeVC()
        guild = SimpleNamespace(id=777, voice_client=self.vc)
        bot = SimpleNamespace(loop=asyncio.get_running_loop())
        self.player = pl.GuildPlayer(bot, guild, SimpleNamespace(send=mock.AsyncMock()))
        self.player.send_panel = mock.AsyncMock()
        self.player._close_panel = mock.AsyncMock()
        self.played = []

        async def fake_prepare(track):
            page = track.url or "https://y/x"
            track.stream_source, track.stream_page = "youtube", page
            self.played.append(page)
            if "bad" in page:
                raise MusicError("битий")
            return "https://stream/" + page.rsplit("/", 1)[-1], {"duration": 100}

        patches = [mock.patch.object(pl, "prepare_stream", fake_prepare),
                   mock.patch.object(pl.disnake, "FFmpegPCMAudio", lambda url, **kw: SimpleNamespace(url=url)),
                   mock.patch.object(pl.disnake, "PCMVolumeTransformer", FakeVolume)]
        for p in patches:
            p.start()
            self.addCleanup(p.stop)
        self.addCleanup(lambda: pl._PLAYERS.pop(777, None))

    async def settle(self):
        for _ in range(5):
            await asyncio.sleep(0)

    def tracks(self, *names):
        return [Track(title=n, url=f"https://y/{n}") for n in names]

    async def test_plays_queue_in_order_and_finishes(self):
        self.assertEqual(await self.player.enqueue(self.tracks("a", "b")), 0)
        await self.settle()
        self.assertEqual(self.player.queue.current.title, "a")
        self.assertTrue(self.pl.music_active(777))
        self.vc.finish()
        await self.settle()
        self.assertEqual(self.player.queue.current.title, "b")
        self.vc.finish()
        await self.settle()
        self.assertIsNone(self.player.queue.current)
        self.assertFalse(self.pl.music_active(777))
        self.player._close_panel.assert_awaited()
        self.player.cancel_leave()

    async def test_second_enqueue_does_not_skip_first(self):
        await self.player.enqueue(self.tracks("a"))
        self.assertEqual(await self.player.enqueue(self.tracks("b")), 1)   # другий запит стає в чергу, а не перебиває перший
        await self.settle()
        self.assertEqual(self.player.queue.current.title, "a")
        self.assertEqual([t.title for t in self.player.queue.items], ["b"])

    async def test_skip_ignores_stale_after_callback(self):
        await self.player.enqueue(self.tracks("a", "b", "c"))
        await self.settle()
        old_after = self.vc.after
        await self.player.skip()
        self.assertEqual(self.player.queue.current.title, "b")
        old_after(None)    # запізнілий колбек зі старого треку не має пропускати b
        await self.settle()
        self.assertEqual(self.player.queue.current.title, "b")

    async def test_broken_track_is_skipped(self):
        await self.player.enqueue(self.tracks("bad1", "ok"))
        await self.settle()
        self.assertEqual(self.player.queue.current.title, "ok")

    async def test_voice_join_only_after_stream_is_ready(self):
        events = []
        self.vc.is_connected = lambda: False     # бот ще не в голосовому
        channel = SimpleNamespace()

        async def connect(**kw):
            events.append("connect")
            self.vc.is_connected = lambda: True
        channel.connect = connect
        self.player.target_channel = channel
        await self.player.enqueue(self.tracks("a"))
        await self.settle()
        self.assertEqual(events, ["connect"])
        self.assertEqual(self.player.queue.current.title, "a")

    async def test_all_tracks_fail_means_no_join_and_cleanup(self):
        self.vc.is_connected = lambda: False
        channel = SimpleNamespace(connect=mock.AsyncMock())
        self.player.target_channel = channel
        await self.player.enqueue(self.tracks("bad1", "bad2"))
        await self.settle()
        channel.connect.assert_not_awaited()                      # у голосовий не заходили
        self.assertIsNone(self.pl.get_player(777))               # плеєр прибрано
        self.assertEqual(self.played, ["https://y/bad1", "https://y/bad2"])   # спробував і наступний трек
        self.assertTrue(self.player.text_channel.send.await_count >= 2)

    async def test_failure_after_playing_leaves_voice(self):
        self.vc.disconnect = mock.AsyncMock()
        await self.player.enqueue(self.tracks("a", "bad2"))
        await self.settle()
        self.vc.finish()
        await self.settle()
        self.vc.disconnect.assert_awaited()    # наступний трек не вдалось дістати, нічого не грає: виходимо

    async def test_pause_resume_volume_and_stop(self):
        await self.player.enqueue(self.tracks("a"))
        await self.settle()
        self.assertTrue(self.player.pause())
        self.assertTrue(self.player.is_paused)
        self.assertTrue(self.player.resume())
        self.assertEqual(self.player.set_volume(5), 1.0)
        self.assertEqual(self.player.set_volume(-1), 0.0)
        self.vc.disconnect = mock.AsyncMock()
        await self.player.destroy()
        self.vc.disconnect.assert_awaited()
        self.assertIsNone(self.pl.get_player(777))

    async def test_embed_has_core_fields(self):
        await self.player.enqueue(self.tracks("a", "b"))
        await self.settle()
        data = self.player.build_embed().to_dict()
        names = [f["name"] for f in data["fields"]]
        self.assertIn("🔊 Громкость", names)
        self.assertIn("Далее: b", data["footer"]["text"])


if __name__ == "__main__":
    unittest.main()
