"""Розбір запитів і пошук треків: YouTube/SoundCloud через yt-dlp, Spotify через Web API, Яндекс Музика через yandex-music.

Spotify і Яндекс не віддають аудіо напряму, тому з них беремо лише метадані (назва, виконавець, тривалість),
а сам стрім шукаємо на YouTube/SoundCloud прямо перед відтворенням (див. resolve_track).
Файл не імпортує disnake, щоб логіку можна було тестувати окремо.
"""
import asyncio
import logging
import os
import re
import shutil
import time
from dataclasses import dataclass
from typing import Optional
from urllib.parse import urlparse

import aiohttp

from utils.config import (
    MUSIC_DEFAULT_SOURCE, MUSIC_MAX_PLAYLIST_TRACKS, MUSIC_MAX_TRACK_SECONDS, MUSIC_RESOLVE_ORDER,
    SPOTIFY_CLIENT_ID, SPOTIFY_CLIENT_SECRET, YANDEX_MUSIC_TOKEN, YTDLP_COOKIES_FILE, YTDLP_PROXY, YTDLP_REMOTE_COMPONENTS,
)
from .queue import Track

SOURCE_LABELS = {"youtube": "YouTube", "soundcloud": "SoundCloud", "spotify": "Spotify", "yandex": "Яндекс Музыка"}
SOURCE_EMOJI = {"youtube": "▶️", "soundcloud": "☁️", "spotify": "🟢", "yandex": "🟡"}
# Префікси для вибору джерела пошуку: `sc: lofi`, `sp: daft punk`
PREFIXES = {"yt": "youtube", "youtube": "youtube", "sc": "soundcloud", "soundcloud": "soundcloud",
            "sp": "spotify", "spotify": "spotify", "ym": "yandex", "yandex": "yandex"}

YT_HOSTS = {"youtube.com", "www.youtube.com", "m.youtube.com", "music.youtube.com", "youtu.be"}
SC_HOSTS = {"soundcloud.com", "www.soundcloud.com", "m.soundcloud.com", "on.soundcloud.com"}

_SPOTIFY_URL = re.compile(r"open\.spotify\.com/(?:intl-[a-z]{2,3}(?:-[a-z]+)?/)?(track|album|playlist)/([A-Za-z0-9]{22})")
_SPOTIFY_URI = re.compile(r"^spotify:(track|album|playlist):([A-Za-z0-9]{22})$")
_YANDEX_TRACK = re.compile(r"music\.yandex\.[a-z]+/album/(\d+)/track/(\d+)")
_YANDEX_TRACK_SHORT = re.compile(r"music\.yandex\.[a-z]+/track/(\d+)")
_YANDEX_ALBUM = re.compile(r"music\.yandex\.[a-z]+/album/(\d+)(?:[/?#]|$)")
_YANDEX_USER_PL = re.compile(r"music\.yandex\.[a-z]+/users/([^/]+)/playlists/(\d+)")


log = logging.getLogger("music")
# cookies.txt поруч із main.py підхоплюється автоматично, якщо YTDLP_COOKIES_FILE не задано
DEFAULT_COOKIES_FILE = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "cookies.txt")


def cookies_path() -> Optional[str]:
    """Файл cookies для yt-dlp: YTDLP_COOKIES_FILE, інакше cookies.txt у корені проєкту. None, якщо файла немає."""
    if YTDLP_COOKIES_FILE:
        if os.path.isfile(YTDLP_COOKIES_FILE):
            return YTDLP_COOKIES_FILE
        log.warning("YTDLP_COOKIES_FILE вказано, але файла немає: %s", YTDLP_COOKIES_FILE)
        return None
    return DEFAULT_COOKIES_FILE if os.path.isfile(DEFAULT_COOKIES_FILE) else None


class MusicError(Exception):
    """Помилка з готовим текстом для користувача (російською)."""


class SourceBlocked(MusicError):
    """Сервіс не пускає IP хостингу (bot-check YouTube, 403 SoundCloud): лікується cookies/проксі або запуском з домашнього ПК."""


def blocked_text(source: str) -> str:
    name = SOURCE_LABELS.get(source, "Источник")
    return (f"{name} не пускает этот хостинг (просит подтвердить, что вы не бот, или отвечает 403). "
            "Администратору нужны cookies или proxy: переменные YTDLP_COOKIES_FILE / YTDLP_PROXY (см. README), "
            "либо запуск бота с домашнего ПК.")


class FormatsUnavailable(MusicError):
    """YouTube не віддав жодного аудіоформату: майже завжди бракує JS-рантайму (deno/node) або yt-dlp[default]."""


def formats_text(runtime_found: bool) -> str:
    base = "YouTube не отдал аудиоформаты для этого видео. "
    if runtime_found:
        return base + 'Администратору: обновите yt-dlp (pip install -U "yt-dlp[default]") и cookies.txt, если не помогло.'
    return base + ('Администратору: на хосте нет JS-рантайма. Выполните (root не нужен): '
                   'pip install -U deno "yt-dlp[default]" и перезапустите бота.')


def is_format_missing(exc: BaseException) -> bool:
    text = str(exc).lower()
    return "requested format is not available" in text or "no video formats found" in text or "no formats" in text


_RUNTIMES = ("deno", "node", "bun", "quickjs")


def _find_runtimes() -> dict:
    """Шукає JS-рантайми без root: PATH, ~/.deno/bin (офіційний інсталятор), Python-пакет deno (pip install deno)."""
    found = {}
    for name in _RUNTIMES:
        path = shutil.which(name)
        if path:
            found[name] = {"path": path}
    if "deno" not in found:
        home = os.path.join(os.path.expanduser("~"), ".deno", "bin")
        path = shutil.which("deno", path=home)
        if not path:
            try:
                from deno import find_deno_bin   # пакет з PyPI: бінарник Deno всередині wheel
                path = find_deno_bin()
            except Exception:   # пакета немає, платформа без wheel або бінарник зник
                path = None
        if path and os.path.isfile(path):
            found = {"deno": {"path": path}, **found}
    return found


_runtimes_cache: Optional[dict] = None
_runtime_logged = False


def js_runtimes() -> dict:
    """JS-рантайми для yt-dlp (опція js_runtimes). Кешується до першого успішного знаходження."""
    global _runtimes_cache
    if not _runtimes_cache:
        _runtimes_cache = _find_runtimes()
    return _runtimes_cache


def fail_reason(exc: BaseException) -> str:
    """Коротка справжня причина збою для логу (перший рядок без «ERROR: » і ANSI-кодів)."""
    text = re.sub(r"\x1b\[[0-9;]*m", "", str(exc)).strip()
    line = (text.splitlines() or [repr(exc)])[0]
    return f"{type(exc).__name__}: {line[:300]}"


def is_blocked(exc: BaseException) -> bool:
    text = str(exc).lower()
    return ("not a bot" in text or "sign in to confirm" in text or "403" in text and "forbidden" in text
            or "http error 429" in text or "too many requests" in text)


# Клієнти YouTube, які пробуємо по черзі, якщо звичайний не віддав звук (bot-check або порожній список форматів)
YT_CLIENT_ATTEMPTS = (None, ["web", "default"], ["tv"], ["mweb"], ["android_vr"])


class _QuietLogger:
    """Не даємо yt-dlp друкувати простирадла помилок у консоль: причину ми самі пояснюємо користувачу."""

    def debug(self, msg):
        pass

    def warning(self, msg):
        pass

    def error(self, msg):
        log.debug("yt-dlp: %s", msg)


@dataclass
class ParsedQuery:
    kind: str                  # search | web | spotify_track/album/playlist | yandex_track/album/playlist
    value: str                 # текст пошуку, URL або id
    source: str = ""           # джерело пошуку або сервіс посилання
    extra: str = ""            # другий id (користувач плейлиста Яндекса)


def parse_query(text: str, default_source: str = MUSIC_DEFAULT_SOURCE) -> ParsedQuery:
    """Визначає, що ввів користувач: посилання на сервіс, пошук із префіксом (`sc: назва`) або просто назву."""
    text = (text or "").strip().strip("<>")
    if not text:
        raise MusicError("Напишите название трека или вставьте ссылку.")

    m = _SPOTIFY_URL.search(text) or _SPOTIFY_URI.match(text)
    if m:
        return ParsedQuery(f"spotify_{m.group(1)}", m.group(2), "spotify")

    if "music.yandex." in text:
        m = _YANDEX_TRACK.search(text)
        if m:
            return ParsedQuery("yandex_track", f"{m.group(2)}:{m.group(1)}", "yandex")
        m = _YANDEX_TRACK_SHORT.search(text)
        if m:
            return ParsedQuery("yandex_track", m.group(1), "yandex")
        m = _YANDEX_ALBUM.search(text)
        if m:
            return ParsedQuery("yandex_album", m.group(1), "yandex")
        m = _YANDEX_USER_PL.search(text)
        if m:
            return ParsedQuery("yandex_playlist", m.group(2), "yandex", extra=m.group(1))
        raise MusicError("Не удалось разобрать ссылку Яндекс Музыки. Поддерживаются треки, альбомы и плейлисты.")

    if re.match(r"^https?://", text, re.I):
        host = (urlparse(text).hostname or "").lower()
        if host in YT_HOSTS:
            return ParsedQuery("web", text, "youtube")
        if host in SC_HOSTS:
            return ParsedQuery("web", text, "soundcloud")
        raise MusicError("Ссылки поддерживаются только на YouTube, SoundCloud, Spotify и Яндекс Музыку. Остальное ищите по названию.")

    m = re.match(r"^([a-z]{2,10})\s*:\s*(.+)$", text, re.I | re.S)
    if m and m.group(1).lower() in PREFIXES:
        return ParsedQuery("search", m.group(2).strip(), PREFIXES[m.group(1).lower()])
    return ParsedQuery("search", text, default_source)


def _entry_url(entry: dict, source: str) -> Optional[str]:
    url = entry.get("webpage_url") or entry.get("url")
    if url and url.startswith("http"):
        return url
    if source == "youtube" and entry.get("id"):
        return f"https://www.youtube.com/watch?v={entry['id']}"
    return None


def track_from_entry(entry: dict, source: str) -> Optional[Track]:
    """Перетворює запис yt-dlp на Track. Повертає None для недоступних, стрімів і надто довгих відео."""
    if not entry or entry.get("is_live"):
        return None
    url = _entry_url(entry, source)
    if not url:
        return None
    duration = entry.get("duration")
    duration = int(duration) if isinstance(duration, (int, float)) else None
    if duration and duration > MUSIC_MAX_TRACK_SECONDS:
        return None
    thumb = entry.get("thumbnail")
    if not thumb and entry.get("thumbnails"):
        thumb = entry["thumbnails"][-1].get("url")
    artist = entry.get("artist") or entry.get("uploader") or entry.get("channel") or ""
    return Track(title=(entry.get("title") or "Без названия").strip(), artist=str(artist).strip(),
                 duration=duration, url=url, source=source, thumbnail=thumb)


def pick_best_match(candidates: list, duration: Optional[int]) -> Optional[Track]:
    """З результатів пошуку обирає трек, найближчий за тривалістю до оригіналу (інакше перший)."""
    if not candidates:
        return None
    if not duration:
        return candidates[0]
    close = [c for c in candidates if c.duration and abs(c.duration - duration) <= max(10, duration * 0.15)]
    return close[0] if close else candidates[0]


# ---------------------------------------------------------------------------
# yt-dlp (YouTube / SoundCloud)
# ---------------------------------------------------------------------------
def _ytdl(**opts):
    import yt_dlp   # імпорт тут, щоб тести й імпорт модуля не залежали від наявності yt-dlp
    base = {"quiet": True, "no_warnings": True, "skip_download": True, "socket_timeout": 15, "retries": 2,
            "logger": _QuietLogger()}
    cookies = cookies_path()
    if cookies:
        base["cookiefile"] = cookies
    if YTDLP_PROXY:
        base["proxy"] = YTDLP_PROXY
    runtimes = js_runtimes()
    global _runtime_logged
    if not _runtime_logged:
        _runtime_logged = True
        if runtimes:
            log.info("JS-рантайм для YouTube: %s", ", ".join(f"{n} ({v['path']})" for n, v in runtimes.items()))
        else:
            log.warning('JS-рантайм (deno/node/bun) не знайдено: YouTube може не віддавати формати. '
                        'Виправлення без root: pip install -U deno "yt-dlp[default]" і перезапуск бота.')
    if runtimes:
        base["js_runtimes"] = runtimes
    if YTDLP_REMOTE_COMPONENTS:
        base["remote_components"] = YTDLP_REMOTE_COMPONENTS
    base.update(opts)
    return yt_dlp.YoutubeDL(base)


def _extract(target: str, **opts) -> dict:
    with _ytdl(**opts) as ydl:
        return ydl.extract_info(target, download=False) or {}


async def _run(fn, *args, **kwargs):
    return await asyncio.to_thread(fn, *args, **kwargs)


async def search_ytdlp(query: str, source: str, limit: int = 5) -> list:
    """Пошук за назвою на YouTube (ytsearch) або SoundCloud (scsearch)."""
    prefix = "scsearch" if source == "soundcloud" else "ytsearch"
    try:
        info = await _run(_extract, f"{prefix}{limit}:{query}", extract_flat=True)
    except Exception as exc:   # yt-dlp кидає DownloadError різних видів; користувачу показуємо загальний текст
        log.warning("Пошук %s по «%s» не вдався: %s", source, query, fail_reason(exc))
        if is_blocked(exc):
            raise SourceBlocked(blocked_text(source)) from exc
        raise MusicError(f"Поиск на {SOURCE_LABELS[source]} не удался. Попробуйте другой источник.") from exc
    tracks = [track_from_entry(e, source) for e in (info.get("entries") or [])]
    return [t for t in tracks if t]


async def load_web_url(url: str, source: str) -> list:
    """Одиночний трек або плейлист за посиланням YouTube/SoundCloud."""
    is_playlist = ("list=" in url and "/watch" not in url) or "/sets/" in url or "/playlist" in url
    try:
        # Для списку треків потрібні лише метадані: формати тут не вибираємо, інакше «Requested format is not available»
        info = await _run(_extract, url, extract_flat="in_playlist", noplaylist=not is_playlist,
                          playlistend=MUSIC_MAX_PLAYLIST_TRACKS, ignore_no_formats_error=True)
    except Exception as exc:
        log.warning("Посилання %s (%s) не відкрилось: %s", url, source, fail_reason(exc))
        if is_blocked(exc):
            raise SourceBlocked(blocked_text(source)) from exc
        reason = str(exc).lower()
        if "private" in reason:
            raise MusicError("Это приватное видео или плейлист: бот не может его открыть.") from exc
        if "unavailable" in reason or "not available" in reason or "404" in reason or "does not exist" in reason:
            raise MusicError("Видео или плейлист недоступен (удалён, закрыт или недоступен в регионе бота).") from exc
        raise MusicError(f"Не удалось открыть ссылку ({SOURCE_LABELS[source]}): сервис не ответил или вернул ошибку. "
                         "Подробности в консоли бота.") from exc
    entries = info.get("entries") if info.get("_type") == "playlist" else [info]
    tracks = [track_from_entry(e, source) for e in (entries or [])[:MUSIC_MAX_PLAYLIST_TRACKS]]
    tracks = [t for t in tracks if t]
    if not tracks:
        raise MusicError("По ссылке нет доступных треков (стримы и видео длиннее 3 часов пропускаются).")
    return tracks


async def get_stream_url(page_url: str) -> tuple:
    """Свіжий прямий URL аудіо (посилання живуть недовго, тому беремо перед самим відтворенням) і метадані.
    Для YouTube пробуємо кілька клієнтів по черзі й логуємо, який спрацював."""
    source = "soundcloud" if "soundcloud.com" in page_url else "youtube"
    attempts = YT_CLIENT_ATTEMPTS if source == "youtube" else (None,)
    info, last = None, None
    for clients in attempts:
        opts = {"format": "bestaudio/best", "noplaylist": True}
        if clients:
            opts["extractor_args"] = {"youtube": {"player_client": clients}}
        try:
            info = await _run(_extract, page_url, **opts)
        except Exception as exc:
            last = exc
            log.warning("Стрім %s (%s, клієнти %s) не вдався: %s", page_url, source, clients or "за замовчуванням", fail_reason(exc))
            if is_blocked(exc) or is_format_missing(exc):
                continue   # лікується іншим клієнтом
            break
        if info and (info.get("url") or info.get("entries")):
            if clients:
                log.info("Стрім %s взято з клієнтами %s", page_url, clients)
            break
        info = None
    if info is None:
        if last is not None and is_blocked(last):
            raise SourceBlocked(blocked_text(source)) from last
        if last is not None and is_format_missing(last):
            raise FormatsUnavailable(formats_text(bool(js_runtimes()))) from last
        raise MusicError("Не удалось получить звук этого трека.") from last
    if info.get("_type") == "playlist" and info.get("entries"):
        info = info["entries"][0]
    stream = info.get("url")
    if not stream:
        raise MusicError("У трека нет доступного аудиопотока.")
    return stream, info


async def prepare_stream(track: Track) -> tuple:
    """Знаходить джерело й повертає (stream_url, info). Якщо YouTube не віддав звук, пробуємо цю ж назву на SoundCloud."""
    await resolve_track(track)
    try:
        return await get_stream_url(track.stream_page)
    except MusicError as exc:
        if track.stream_source != "youtube":
            raise
        query = track.search_query.replace(" - Topic", "")
        try:
            found = pick_best_match(await search_ytdlp(query, "soundcloud", 5), track.duration)
        except MusicError:
            found = None
        if not found:
            raise exc
        log.info("YouTube не віддав звук, беру SoundCloud: %s", found.url)
        track.stream_source, track.stream_page = "soundcloud", found.url
        return await get_stream_url(found.url)


async def resolve_track(track: Track) -> Track:
    """Для треків Spotify/Яндекс шукає стрім на YouTube/SoundCloud. Повертає трек з url і stream_source."""
    if track.url and not track.needs_resolve:
        track.stream_source = track.source
        track.stream_page = track.url
        return track
    last_error: Optional[Exception] = None
    for source in MUSIC_RESOLVE_ORDER:
        try:
            found = pick_best_match(await search_ytdlp(track.search_query, source, limit=5), track.duration)
        except MusicError as exc:
            log.warning("Не знайшов «%s» на %s: %s", track.search_query, source, exc)
            last_error = exc
            continue
        if found:
            track.stream_source = source
            track.stream_page = found.url   # track.url лишається посиланням Spotify/Яндекс для показу
            return track
    raise MusicError(f"Не нашёл «{track.search_query}» на YouTube и SoundCloud.") from last_error


# ---------------------------------------------------------------------------
# Spotify Web API (client credentials: лише публічні дані, ключ безкоштовний)
# ---------------------------------------------------------------------------
_spotify_token = {"value": None, "expires": 0.0}


def spotify_enabled() -> bool:
    return bool(SPOTIFY_CLIENT_ID and SPOTIFY_CLIENT_SECRET)


SPOTIFY_FORBIDDEN_TEXT = ("Spotify не даёт доступ к этому плейлисту через публичный ключ. Работают только обычные "
                          "публичные плейлисты, альбомы и треки: плейлисты, созданные самим Spotify (Made for You, "
                          "Daily Mix, редакционные), и приватные недоступны.")


async def _spotify_get(session: aiohttp.ClientSession, path: str, params: Optional[dict] = None) -> dict:
    require_service("spotify")
    try:
        if time.time() >= _spotify_token["expires"]:
            async with session.post("https://accounts.spotify.com/api/token", data={"grant_type": "client_credentials"},
                                    auth=aiohttp.BasicAuth(SPOTIFY_CLIENT_ID, SPOTIFY_CLIENT_SECRET)) as resp:
                if resp.status != 200:
                    log.warning("Spotify token: HTTP %s %s", resp.status, (await resp.text())[:200])
                    raise MusicError("Spotify отклонил ключи. Проверьте SPOTIFY_CLIENT_ID и SPOTIFY_CLIENT_SECRET.")
                data = await resp.json()
            _spotify_token.update(value=data["access_token"], expires=time.time() + data.get("expires_in", 3600) - 60)
        url = path if path.startswith("http") else f"https://api.spotify.com/v1/{path}"
        async with session.get(url, params=params, headers={"Authorization": f"Bearer {_spotify_token['value']}"}) as resp:
            if resp.status == 200:
                return await resp.json()
            body = (await resp.text())[:300]
            log.warning("Spotify %s: HTTP %s %s", path, resp.status, body)
            if resp.status == 401:
                _spotify_token["expires"] = 0   # токен протух: наступний запит отримає новий
                raise MusicError("Spotify отклонил токен. Попробуйте ещё раз; если повторяется, проверьте ключи.")
            if resp.status == 403:
                raise MusicError(SPOTIFY_FORBIDDEN_TEXT)
            if resp.status == 404:
                raise MusicError("Spotify не нашёл эту ссылку: она удалена или приватная. " + SPOTIFY_FORBIDDEN_TEXT)
            if resp.status == 429:
                raise MusicError("Spotify просит подождать (лимит запросов). Попробуйте через минуту.")
            raise MusicError(f"Spotify вернул ошибку {resp.status}. Подробности в консоли бота.")
    except (aiohttp.ClientError, asyncio.TimeoutError) as exc:
        log.warning("Spotify: помилка мережі: %s", fail_reason(exc))
        raise MusicError("Не удалось связаться со Spotify (нет сети или сервис не ответил).") from exc


def spotify_track(item: dict, fallback_image: Optional[str] = None) -> Optional[Track]:
    """Трек із відповіді Spotify. Пропускає локальні файли та порожні елементи."""
    if not item or item.get("is_local") or not item.get("name") or item.get("type") not in (None, "track"):
        return None
    images = (item.get("album") or {}).get("images") or []
    thumb = images[0]["url"] if images else fallback_image
    artists = ", ".join(a["name"] for a in item.get("artists", []) if a.get("name"))
    url = (item.get("external_urls") or {}).get("spotify")
    ms = item.get("duration_ms")
    return Track(title=item["name"], artist=artists, duration=round(ms / 1000) if ms else None,
                 url=url, source="spotify", thumbnail=thumb)


def _spotify_items(page_items: list, fallback_image: Optional[str] = None) -> list:
    out = []
    for it in page_items:
        # Плейлисти віддають {"track": {...}} (нова схема може називати поле "item"), альбоми віддають трек одразу
        inner = it.get("track") if "track" in it else it.get("item", it)
        t = spotify_track(inner, fallback_image)
        if t:
            out.append(t)
    return out


async def load_spotify(kind: str, ident: str) -> tuple:
    """(назва колекції, треки) для track/album/playlist."""
    require_service("spotify")
    async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=20)) as session:
        if kind == "track":
            data = await _spotify_get(session, f"tracks/{ident}")
            t = spotify_track(data)
            if not t:
                raise MusicError("Этот трек Spotify недоступен.")
            return t.title, [t]
        if kind == "album":
            meta = await _spotify_get(session, f"albums/{ident}")
            cover = (meta.get("images") or [{}])[0].get("url")
            items = meta.get("tracks", {}).get("items", [])
            nxt = meta.get("tracks", {}).get("next")
            name = meta.get("name", "Альбом")
            artists = ", ".join(a["name"] for a in meta.get("artists", []))
            tracks = _spotify_items(items, cover)
            for t in tracks:
                t.artist = t.artist or artists
        else:
            meta = await _spotify_get(session, f"playlists/{ident}", {"fields": "name,images,tracks(items,next)"})
            cover = (meta.get("images") or [{}])[0].get("url")
            items = meta.get("tracks", {}).get("items", [])
            nxt = meta.get("tracks", {}).get("next")
            name = meta.get("name", "Плейлист")
            tracks = _spotify_items(items, cover)
        while nxt and len(tracks) < MUSIC_MAX_PLAYLIST_TRACKS:
            page = await _spotify_get(session, nxt)
            tracks += _spotify_items(page.get("items", []), cover)
            nxt = page.get("next")
    if not tracks:
        raise MusicError("В этой коллекции Spotify нет доступных треков.")
    return name, tracks[:MUSIC_MAX_PLAYLIST_TRACKS]


async def search_spotify(query: str, limit: int = 5) -> list:
    async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=20)) as session:
        data = await _spotify_get(session, "search", {"q": query, "type": "track", "limit": limit})
    return _spotify_items(data.get("tracks", {}).get("items", []))


# ---------------------------------------------------------------------------
# Яндекс Музика (бібліотека yandex-music, потрібен OAuth-токен)
# ---------------------------------------------------------------------------
def yandex_enabled() -> bool:
    return bool(YANDEX_MUSIC_TOKEN)


def yandex_track(obj) -> Optional[Track]:
    """Трек із обʼєкта yandex-music (читаємо атрибути обережно: частина полів буває порожньою)."""
    if obj is None or not getattr(obj, "title", None) or getattr(obj, "available", True) is False:
        return None
    artists = ", ".join(a.name for a in (getattr(obj, "artists", None) or []) if getattr(a, "name", None))
    ms = getattr(obj, "duration_ms", None)
    cover = getattr(obj, "cover_uri", None)
    thumb = f"https://{cover.replace('%%', '400x400')}" if cover else None
    tid = getattr(obj, "id", None)
    albums = getattr(obj, "albums", None) or []
    url = f"https://music.yandex.ru/album/{albums[0].id}/track/{tid}" if albums and tid else None
    title = obj.title
    if getattr(obj, "version", None):
        title = f"{title} ({obj.version})"
    return Track(title=title, artist=artists, duration=round(ms / 1000) if ms else None,
                 url=url, source="yandex", thumbnail=thumb)


async def _yandex_client():
    require_service("yandex")
    try:
        from yandex_music import ClientAsync
    except ImportError as exc:
        raise MusicError("Не установлена библиотека yandex-music (pip install yandex-music).") from exc
    try:
        return await ClientAsync(YANDEX_MUSIC_TOKEN).init()
    except Exception as exc:
        raise MusicError("Яндекс Музыка отклонила токен. Проверьте YANDEX_MUSIC_TOKEN.") from exc


async def load_yandex(kind: str, value: str, extra: str = "") -> tuple:
    client = await _yandex_client()
    try:
        if kind == "track":
            found = await client.tracks([value])
            tracks = [t for t in (yandex_track(x) for x in found) if t]
            name = tracks[0].title if tracks else "Трек"
        elif kind == "album":
            album = await client.albums_with_tracks(value)
            name = album.title
            tracks = [t for v in (album.volumes or []) for t in (yandex_track(x) for x in v)]
        else:
            playlist = await client.users_playlists(int(value), extra)
            name = playlist.title
            short = await playlist.fetch_tracks_async()
            tracks = [t for t in (yandex_track(getattr(s, "track", None)) for s in short) if t]
    except MusicError:
        raise
    except Exception as exc:
        log.warning("Яндекс Музика (%s %s): %s", kind, value, fail_reason(exc))
        raise MusicError("Не удалось загрузить это из Яндекс Музыки (приватное или удалено).") from exc
    tracks = [t for t in tracks if t][:MUSIC_MAX_PLAYLIST_TRACKS]
    if not tracks:
        raise MusicError("В этой коллекции Яндекс Музыки нет доступных треков.")
    return name, tracks


async def search_yandex(query: str, limit: int = 5) -> list:
    client = await _yandex_client()
    try:
        res = await client.search(query, type_="track")
    except Exception as exc:
        raise MusicError("Поиск в Яндекс Музыке не удался.") from exc
    found = (res.tracks.results if res and res.tracks else [])[:limit]
    return [t for t in (yandex_track(x) for x in found) if t]


# ---------------------------------------------------------------------------
# Головна точка входу: запит користувача -> (назва колекції або None, список треків)
# ---------------------------------------------------------------------------
def require_service(service: str) -> None:
    """Сервіс без ключів у .env вимкнений: кидаємо коротку помилку ще до будь-яких запитів у мережу."""
    if service == "spotify" and not spotify_enabled():
        raise MusicError("Spotify не настроен: добавьте SPOTIFY_CLIENT_ID и SPOTIFY_CLIENT_SECRET в .env.")
    if service == "yandex" and not yandex_enabled():
        raise MusicError("Яндекс Музыка не настроена: добавьте YANDEX_MUSIC_TOKEN в .env.")


async def resolve_query(text: str, default_source: str = MUSIC_DEFAULT_SOURCE) -> tuple:
    """Для /music play: посилання дає трек або плейлист, назва дає найкращий результат пошуку."""
    q = parse_query(text, default_source)
    require_service(q.source)
    if q.kind == "web":
        tracks = await load_web_url(q.value, q.source)
        return (None if len(tracks) == 1 else "Плейлист"), tracks
    if q.kind.startswith("spotify_"):
        name, tracks = await load_spotify(q.kind.split("_", 1)[1], q.value)
        return (None if q.kind == "spotify_track" else name), tracks
    if q.kind.startswith("yandex_"):
        name, tracks = await load_yandex(q.kind.split("_", 1)[1], q.value, q.extra)
        return (None if q.kind == "yandex_track" else name), tracks
    results = await search_tracks(q.value, q.source, limit=3)
    if not results:
        raise MusicError(f"По запросу «{q.value}» ничего не найдено.")
    return None, results[:1]


async def search_tracks(query: str, source: str, limit: int = 5) -> list:
    """Пошук за назвою у вказаному сервісі. Для youtube при збої пробуємо SoundCloud."""
    require_service(source)
    if source == "spotify":
        return await search_spotify(query, limit)
    if source == "yandex":
        return await search_yandex(query, limit)
    try:
        found = await search_ytdlp(query, source, limit)
        error = None
    except MusicError as exc:
        if source != "youtube":
            raise
        found, error = [], exc
    if not found and source == "youtube":
        # YouTube порожній або заблокував: пробуємо SoundCloud, і лише якщо там теж пусто, показуємо причину
        try:
            found = await search_ytdlp(query, "soundcloud", limit)
        except MusicError:
            if error:
                raise error
            raise
    return found
