"""Спільні обробники команд: одні й ті самі для слеш-команд (/music) і префікса (!music)."""
import asyncio
import logging
import time
from typing import Optional

import disnake

from utils.config import MUSIC_DEFAULT_SOURCE, MUSIC_PICK_LIMIT, MUSIC_SEARCH_LIMIT
from .player import EMBED_COLOR, GuildPlayer, LOOP_TEXT, ensure_player, get_player, track_link
from .queue import format_duration
from .sources import MusicError, SOURCE_EMOJI, parse_query, resolve_query, search_tracks
from .views import QueueView, SearchView, queue_embed, same_channel_error, search_embed

log = logging.getLogger("music")
LOOP_ALIASES = {"off": "off", "выкл": "off", "no": "off", "track": "track", "song": "track", "один": "track", "трек": "track",
                "queue": "queue", "all": "queue", "очередь": "queue", "все": "queue"}


class Ctx:
    """Однакова обгортка над слеш-взаємодією та префіксною командою."""

    def __init__(self, source):
        self.source = source
        self.is_slash = isinstance(source, disnake.Interaction)
        self.author = source.author
        self.guild = source.guild
        self.channel = source.channel
        self._responded = False

    async def defer(self, ephemeral: bool = False) -> None:
        if self.is_slash and not self.source.response.is_done():
            await self.source.response.defer(ephemeral=ephemeral)
            self._responded = True

    async def send(self, content: Optional[str] = None, *, embed=None, view=None, ephemeral: bool = False):
        kwargs = {k: v for k, v in (("content", content), ("embed", embed), ("view", view)) if v is not None}
        if not self.is_slash:
            return await self.source.send(**kwargs)
        if self.source.response.is_done():
            return await self.source.followup.send(**kwargs, ephemeral=ephemeral)
        await self.source.response.send_message(**kwargs, ephemeral=ephemeral)
        return await self.source.original_response()

    async def error(self, text: str) -> None:
        await self.send(embed=disnake.Embed(description=f"❌ {text}", color=disnake.Color.red()), ephemeral=True)


def _info(text: str, title: Optional[str] = None) -> disnake.Embed:
    return disnake.Embed(title=title, description=text, color=EMBED_COLOR)


async def _player_for_control(ctx: Ctx) -> Optional[GuildPlayer]:
    """Плеєр сервера, якщо автор у тому ж голосовому каналі; інакше пояснює проблему."""
    player = get_player(ctx.guild.id) if ctx.guild else None
    if not player or (not player.queue.current and not len(player.queue)):
        await ctx.error("Сейчас ничего не играет. Запустите музыку: `/music play`.")
        return None
    error = same_channel_error(player, ctx.author)
    if error:
        await ctx.error(error.lstrip("🔇 "))
        return None
    return player


async def _voice_check(ctx: Ctx) -> Optional[disnake.VoiceChannel]:
    """Канал автора, якщо музику можна запускати. Бот сюди ще НЕ заходить: спершу треба отримати звук."""
    if not ctx.guild:
        await ctx.error("Музыка работает только на сервере.")
        return None
    voice = getattr(ctx.author, "voice", None)
    if not voice or not voice.channel:
        await ctx.error("Сначала зайдите в голосовой канал.")
        return None
    vc = ctx.guild.voice_client
    if get_player(ctx.guild.id) and vc and vc.is_connected() and vc.channel != voice.channel and (vc.is_playing() or vc.is_paused()):
        await ctx.error(f"Я уже играю в канале **{vc.channel.name}**. Зайдите туда или дождитесь окончания.")
        return None
    return voice.channel


def _tag(tracks: list, author) -> None:
    for t in tracks:
        t.requester_id, t.requester_name = author.id, author.display_name


async def _enqueue(ctx: Ctx, tracks: list, play_next: bool = False) -> Optional[tuple]:
    """Ставить треки в чергу (плеєр сам зайде в голосовий, коли отримає звук). Повертає (плеєр, позиція) або None."""
    channel = await _voice_check(ctx)
    if not channel:
        return None
    _tag(tracks, ctx.author)
    player = ensure_player(ctx.source.bot, ctx.guild, ctx.channel)
    player.target_channel = channel
    try:
        if play_next and len(tracks) == 1 and player.queue.current:
            player.queue.insert_next(tracks[0])
            return player, 1
        return player, await player.enqueue(tracks)
    except MusicError:
        if not player.queue.current:
            await player.destroy(disconnect=False)
        raise


async def play(ctx: Ctx, query: str, source: Optional[str] = None, play_next: bool = False, ephemeral: bool = False) -> None:
    """Назва або посилання (трек/плейлист/альбом) -> у чергу. Спільний вхід для /music play і кнопки «Добавить»."""
    await ctx.defer(ephemeral=ephemeral)
    try:
        parse_query(query, source or MUSIC_DEFAULT_SOURCE)   # швидка перевірка до пошуку
        if not await _voice_check(ctx):
            return
        name, tracks = await resolve_query(query, source or MUSIC_DEFAULT_SOURCE)
        queued = await _enqueue(ctx, tracks, play_next)
        if not queued:
            return
        player, position = queued
    except MusicError as exc:
        await ctx.error(str(exc))
        return
    except Exception:
        log.exception("Помилка /music play")
        await ctx.error("Что-то пошло не так при поиске трека. Попробуйте ещё раз.")
        return

    first = tracks[0]
    if name:
        text = f"**{name}**\nДобавлено треков: **{len(tracks)}**" + (" (начинаю играть)" if position == 0 else "")
        embed = _info(text, "📚 Плейлист добавлен")
    elif position == 0:
        embed = _info(f"{SOURCE_EMOJI[first.source]} {track_link(first)}\n{first.artist}", "▶️ Включаю")
    else:
        eta = player.queue.total_duration() - (first.duration or 0)
        embed = _info(f"{SOURCE_EMOJI[first.source]} {track_link(first)}\n{first.artist}", "➕ Добавлено в очередь")
        embed.set_footer(text=f"Позиция: {position}  •  длительность {format_duration(first.duration)}"
                              + (f"  •  начнётся примерно через {format_duration(eta)}" if eta > 0 else ""))
    if first.thumbnail and first.thumbnail.startswith("https://"):
        embed.set_thumbnail(url=first.thumbnail)
    await ctx.send(embed=embed, ephemeral=ephemeral)


async def play_or_pick(ctx: Ctx, query: str, play_next: bool = False) -> None:
    """Префікс `!m <назва>`: за назвою показуємо список із вибором, посилання відтворюємо одразу."""
    try:
        parsed = parse_query(query)
    except MusicError as exc:
        await ctx.error(str(exc))
        return
    if parsed.kind == "search":
        await search(ctx, query, pick=True, play_next=play_next)
    else:
        await play(ctx, query, play_next=play_next)


async def search(ctx: Ctx, query: str, source: Optional[str] = None, pick: bool = False, play_next: bool = False) -> None:
    """Список результатів із випадним меню. pick=True: одне джерело, до 10 результатів (для `!m назва`);
    інакше YouTube і SoundCloud по 5 (для `/music search`)."""
    await ctx.defer()
    try:
        parsed = parse_query(query, source or "")
        if parsed.kind != "search":   # посилання відразу додається, як у /music play
            await play(ctx, query, source, play_next=play_next)
            return
        if not await _voice_check(ctx):
            return
        if pick:
            sources, limit = [parsed.source or MUSIC_DEFAULT_SOURCE], MUSIC_PICK_LIMIT
        else:
            sources, limit = ([parsed.source] if parsed.source else ["youtube", "soundcloud"]), MUSIC_SEARCH_LIMIT
        tracks, last_error = [], None
        for src in sources:
            try:
                tracks += (await search_tracks(parsed.value, src, limit))[:limit]
            except MusicError as exc:
                last_error = exc
                log.info("Пошук у %s не вдався: %s", src, exc)
        if not tracks and last_error:
            raise last_error
    except MusicError as exc:
        await ctx.error(str(exc))
        return
    if not tracks:
        await ctx.error(f"По запросу «{query}» ничего не найдено.")
        return
    tracks = tracks[:25]
    view = SearchView(ctx, tracks)

    async def chosen(inter: disnake.MessageInteraction):
        track = tracks[int(inter.values[0])]
        await inter.response.defer(ephemeral=True)
        sub = Ctx(inter)
        try:
            queued = await _enqueue(sub, [track], play_next)
        except MusicError as exc:
            await sub.error(str(exc))
            return
        if not queued:
            return
        pos = queued[1]
        await inter.followup.send(f"{'▶️ Включаю' if pos == 0 else f'➕ В очередь, позиция {pos}'}: **{track.title}**", ephemeral=True)

    view.children[0].callback = chosen
    view.message = await ctx.send(embed=search_embed(query, tracks), view=view)


# --- автодоповнення /music play: «виконавець — назва» зі значенням = посилання на трек ---
_AC_CACHE: dict = {}
_AC_TTL = 120
_AC_TIMEOUT = 2.5      # Discord чекає на відповідь автодоповнення ~3 с


async def autocomplete(text: str) -> dict:
    """Підказки для поля query: {мітка: значення}. Порожній словник, якщо підказувати нічого."""
    text = (text or "").strip()
    if len(text) < 3 or text.startswith(("http://", "https://", "spotify:")):
        return {}
    try:
        parsed = parse_query(text)
        if parsed.kind != "search":
            return {}
        source = parsed.source or MUSIC_DEFAULT_SOURCE
        key = (source, parsed.value.casefold())
        hit = _AC_CACHE.get(key)
        if hit and time.monotonic() - hit[0] < _AC_TTL:
            tracks = hit[1]
        else:
            tracks = await asyncio.wait_for(search_tracks(parsed.value, source, MUSIC_PICK_LIMIT), _AC_TIMEOUT)
            if len(_AC_CACHE) > 200:
                _AC_CACHE.clear()
            _AC_CACHE[key] = (time.monotonic(), tracks)
    except (MusicError, asyncio.TimeoutError):
        return {}
    except Exception:
        log.debug("Помилка автодоповнення", exc_info=True)
        return {}
    out = {}
    for t in tracks[:MUSIC_PICK_LIMIT]:
        label = f"{t.artist} — {t.title}" if t.artist else t.title
        value = t.url if t.url and len(t.url) <= 100 else t.search_query
        out[label[:100]] = value[:100]
    return out


async def pause(ctx: Ctx) -> None:
    player = await _player_for_control(ctx)
    if player:
        ok = player.pause()
        await player.refresh_panel()
        await ctx.send(embed=_info("⏸️ Пауза." if ok else "Музыка уже на паузе."))


async def resume(ctx: Ctx) -> None:
    player = await _player_for_control(ctx)
    if player:
        ok = player.resume()
        await player.refresh_panel()
        await ctx.send(embed=_info("▶️ Продолжаю." if ok else "Музыка и так играет."))


async def skip(ctx: Ctx) -> None:
    player = await _player_for_control(ctx)
    if player:
        title = player.queue.current.title if player.queue.current else "трек"
        await ctx.send(embed=_info(f"⏭️ Пропущено: **{title}**"))
        await player.skip()


async def stop(ctx: Ctx) -> None:
    player = await _player_for_control(ctx)
    if player:
        await ctx.send(embed=_info("⏹️ Остановлено, очередь очищена. Всем пока!"))
        await player.destroy()


async def queue(ctx: Ctx, page: int = 1) -> None:
    player = get_player(ctx.guild.id) if ctx.guild else None
    if not player or (not player.queue.current and not len(player.queue)):
        await ctx.send(embed=_info("Очередь пуста. Добавьте трек: `/music play`."))
        return
    embed, pg, _ = queue_embed(player.queue, max(0, page - 1))
    await ctx.send(embed=embed, view=QueueView(player, pg))


async def nowplaying(ctx: Ctx) -> None:
    player = get_player(ctx.guild.id) if ctx.guild else None
    if not player or not player.queue.current:
        await ctx.send(embed=_info("Сейчас ничего не играет."))
        return
    await ctx.defer()
    player.text_channel = ctx.channel
    await player.send_panel()
    await ctx.send(embed=_info("Панель обновлена ⬇️"), ephemeral=True)


async def loop(ctx: Ctx, mode: Optional[str] = None) -> None:
    player = await _player_for_control(ctx)
    if not player:
        return
    if mode:
        mode = LOOP_ALIASES.get(mode.casefold())
        if not mode:
            await ctx.error("Режимы повтора: `off`, `track`, `queue`.")
            return
        player.queue.loop = mode
    else:
        player.queue.cycle_loop()
    await player.refresh_panel()
    await ctx.send(embed=_info(f"Повтор: **{LOOP_TEXT[player.queue.loop]}**"))


async def shuffle(ctx: Ctx) -> None:
    player = await _player_for_control(ctx)
    if player:
        player.queue.shuffle()
        await player.refresh_panel()
        await ctx.send(embed=_info(f"🔀 Очередь перемешана ({len(player.queue)} треков)."))


async def volume(ctx: Ctx, percent: Optional[int] = None) -> None:
    player = get_player(ctx.guild.id) if ctx.guild else None
    if percent is None:
        now = round((player.volume if player else 0.5) * 100)
        await ctx.send(embed=_info(f"🔊 Громкость: **{now}%**. Изменить: `/music volume 0-100`."))
        return
    player = await _player_for_control(ctx)
    if player:
        player.set_volume(percent / 100)
        await player.refresh_panel()
        await ctx.send(embed=_info(f"🔊 Громкость: **{round(player.volume * 100)}%**"))


async def remove(ctx: Ctx, position: int) -> None:
    player = await _player_for_control(ctx)
    if player:
        track = player.queue.remove(position)
        if not track:
            await ctx.error(f"Нет трека с номером {position}. Посмотрите очередь: `/music queue`.")
            return
        await ctx.send(embed=_info(f"🗑️ Удалено из очереди: **{track.title}**"))


async def clear(ctx: Ctx) -> None:
    player = await _player_for_control(ctx)
    if player:
        n = player.queue.clear()
        await player.refresh_panel()
        await ctx.send(embed=_info(f"🧹 Очередь очищена ({n} треков). Текущий трек доиграет."))


def help_embed() -> disnake.Embed:
    from utils.help import build_section_embed
    return build_section_embed("music")
