"""Плеєр сервера: голосове підключення, відтворення черги, панель «Сейчас играет»."""
import asyncio
import contextlib
import io
import logging
import time
from typing import Optional

import aiohttp
import disnake

from utils.config import (
    MUSIC_ALONE_LEAVE_SECONDS, MUSIC_DEFAULT_VOLUME, MUSIC_EMBED_COLOR, MUSIC_FFMPEG_OPTIONS,
    MUSIC_IDLE_LEAVE_SECONDS, MUSIC_MAX_QUEUE,
)
from .queue import LOOP_QUEUE, LOOP_TRACK, MusicQueue, Track, format_duration
from .render import fetch_cover, render_now_playing
from .sources import MusicError, SOURCE_EMOJI, SOURCE_LABELS, prepare_stream

log = logging.getLogger("music")
EMBED_COLOR = disnake.Color.from_rgb(*MUSIC_EMBED_COLOR)
LOOP_TEXT = {"off": "выключен", LOOP_TRACK: "🔂 один трек", LOOP_QUEUE: "🔁 вся очередь"}
MAX_SKIP_ERRORS = 10     # скільки недоступних треків поспіль пропускаємо, перш ніж зупинитись

_PLAYERS: dict[int, "GuildPlayer"] = {}


def get_player(guild_id: int) -> Optional["GuildPlayer"]:
    return _PLAYERS.get(guild_id)


def music_active(guild_id: int) -> bool:
    """Чи грає музика на сервері (саундпад у цей час не має перебивати її)."""
    player = _PLAYERS.get(guild_id)
    return bool(player and player.queue.current)


def track_link(track: Track) -> str:
    title = track.title.replace("[", "(").replace("]", ")")
    return f"[{title}]({track.url})" if track.url else title


class GuildPlayer:
    def __init__(self, bot, guild: disnake.Guild, text_channel):
        self.bot = bot
        self.guild = guild
        self.text_channel = text_channel
        self.queue = MusicQueue(max_size=MUSIC_MAX_QUEUE)
        self.volume = MUSIC_DEFAULT_VOLUME
        self.panel: Optional[disnake.Message] = None
        self.generation = 0                  # збільшується при кожній зупинці, щоб ігнорувати застарілі after-колбеки
        self._lock = asyncio.Lock()
        self.target_channel = None           # голосовий канал, куди зайдемо, коли буде готовий звук
        self._starting = False               # запуск першого треку вже заплановано, але current ще не заповнений
        self._leave_task: Optional[asyncio.Task] = None
        self._started = 0.0                  # monotonic початку треку з урахуванням пауз
        self._paused_at: Optional[float] = None
        _PLAYERS[guild.id] = self

    # ----- допоміжне -----
    @property
    def vc(self) -> Optional[disnake.VoiceClient]:
        return self.guild.voice_client

    @property
    def is_paused(self) -> bool:
        return bool(self.vc and self.vc.is_paused())

    def elapsed(self) -> int:
        if not self.queue.current:
            return 0
        now = self._paused_at if self._paused_at is not None else time.monotonic()
        return max(0, int(now - self._started))

    def _cancel_leave(self) -> None:
        if self._leave_task and not self._leave_task.done():
            self._leave_task.cancel()
        self._leave_task = None

    def schedule_leave(self, seconds: int) -> None:
        """Вийти з голосового через seconds, якщо за цей час нічого не заграє."""
        self._cancel_leave()

        async def later():
            await asyncio.sleep(seconds)
            if not self.queue.current:
                await self.destroy()
            elif self.vc and not any(not m.bot for m in self.vc.channel.members):
                await self.destroy()

        self._leave_task = asyncio.ensure_future(later())

    def cancel_leave(self) -> None:
        self._cancel_leave()

    async def _ensure_connected(self) -> None:
        """Заходимо в голосовий лише тоді, коли звук уже отримано (щоб бот не висів у каналі даремно)."""
        channel, vc = self.target_channel, self.vc
        if vc is not None and vc.is_connected():
            if channel is not None and vc.channel != channel and not (vc.is_playing() or vc.is_paused()):
                await vc.move_to(channel)
            return
        if channel is None:
            raise MusicError("Неизвестен голосовой канал.")
        try:
            await channel.connect(timeout=15.0, reconnect=True)
        except Exception as exc:
            log.warning("Не вдалось підключитись до голосового: %r", exc)
            raise MusicError("Не удалось подключиться к голосовому каналу. Проверьте права бота (Connect/Speak).") from exc

    # ----- керування відтворенням -----
    async def enqueue(self, tracks: list) -> int:
        """Додає треки й запускає відтворення, якщо плеєр вільний. Повертає позицію першого доданого (0 = грає одразу)."""
        self._cancel_leave()
        starting = self._starting and not self.queue.current
        busy = bool(self.queue.current) or starting
        before = len(self.queue)
        added = self.queue.add_many(tracks)
        if added == 0:
            raise MusicError(f"Очередь заполнена (максимум {MUSIC_MAX_QUEUE} треков).")
        if not busy:
            self._starting = True
            asyncio.ensure_future(self.start_next(only_if_idle=True))
            return 0
        return before if starting else before + 1   # при запуску перший трек вже вийде з черги

    async def start_next(self, skipped: bool = False, only_if_idle: bool = False) -> None:
        async with self._lock:
            try:
                await self._start_next_locked(skipped, only_if_idle)
            finally:
                self._starting = False

    async def _start_next_locked(self, skipped: bool, only_if_idle: bool) -> None:
        if only_if_idle and self.queue.current:
            return   # інший виклик уже запустив відтворення, поки ми чекали на lock
        self._cancel_leave()
        failed = False
        for _ in range(MAX_SKIP_ERRORS):
            track = self.queue.advance(skipped)
            if track is None:
                break
            try:
                await self._play_track(track)
                return
            except MusicError as exc:
                failed = True
                log.warning("Пропускаю %r (%s): %s", track.title, track.source, exc)
                await self._notify(f"⚠️ Пропускаю **{track.title}**: {exc}")
            except Exception:
                failed = True
                log.exception("Помилка відтворення %r", track.title)
                await self._notify(f"⚠️ Не удалось воспроизвести **{track.title}**, пропускаю.")
            self.queue.current = None   # зламаний трек не повертаємо в чергу при повторі
            skipped = True
        self.queue.current = None
        if failed:
            await self.destroy()   # нічого не заграло: виходимо з голосового, повідомлення про причини вже надіслано
        else:
            await self._on_finished()

    async def _play_track(self, track: Track) -> None:
        stream, info = await prepare_stream(track)   # спершу звук, і лише потім підключення до голосового
        await self._ensure_connected()
        vc = self.vc
        if not track.duration and info.get("duration"):
            track.duration = int(info["duration"])
        if not track.thumbnail and info.get("thumbnail"):
            track.thumbnail = info["thumbnail"]
        source = disnake.PCMVolumeTransformer(disnake.FFmpegPCMAudio(stream, **MUSIC_FFMPEG_OPTIONS), volume=self.volume)
        self.generation += 1
        gen = self.generation
        if vc.is_playing() or vc.is_paused():
            vc.stop()
        vc.play(source, after=lambda err: self._after(gen, err))
        self._started, self._paused_at = time.monotonic(), None
        await self.send_panel()

    def _after(self, gen: int, error) -> None:
        # Викликається з потоку відтворення, тому повертаємось у цикл подій бота
        def schedule():
            asyncio.ensure_future(self._on_track_end(gen, error))
        self.bot.loop.call_soon_threadsafe(schedule)

    async def _on_track_end(self, gen: int, error) -> None:
        if gen != self.generation:
            return   # трек уже замінено пропуском або зупинкою
        if error:
            log.warning("ffmpeg завершився з помилкою: %s", error)
        await self.start_next()

    async def _on_finished(self) -> None:
        """Черга закінчилась: гасимо панель і запускаємо таймер виходу."""
        self.generation += 1
        await self._close_panel("✅ Очередь закончилась. Добавьте треки через `/music play`.")
        self.schedule_leave(MUSIC_IDLE_LEAVE_SECONDS)

    async def skip(self) -> None:
        self.generation += 1
        if self.vc and (self.vc.is_playing() or self.vc.is_paused()):
            self.vc.stop()
        await self.start_next(skipped=True)

    def pause(self) -> bool:
        if self.vc and self.vc.is_playing():
            self.vc.pause()
            self._paused_at = time.monotonic()
            return True
        return False

    def resume(self) -> bool:
        if self.vc and self.vc.is_paused():
            self.vc.resume()
            if self._paused_at is not None:
                self._started += time.monotonic() - self._paused_at
            self._paused_at = None
            return True
        return False

    def set_volume(self, volume: float) -> float:
        self.volume = max(0.0, min(1.0, volume))
        if self.vc and isinstance(self.vc.source, disnake.PCMVolumeTransformer):
            self.vc.source.volume = self.volume
        return self.volume

    async def destroy(self, disconnect: bool = True) -> None:
        """Повна зупинка: черга очищається, панель гаситься, бот виходить з голосового."""
        self.generation += 1
        self._cancel_leave()
        self.queue.clear()
        self.queue.current = None
        _PLAYERS.pop(self.guild.id, None)
        vc = self.vc
        if vc:
            with contextlib.suppress(Exception):
                if vc.is_playing() or vc.is_paused():
                    vc.stop()
                if disconnect:
                    await vc.disconnect()
        await self._close_panel("⏹️ Плеер остановлен.")

    # ----- панель -----
    def build_embed(self) -> disnake.Embed:
        track = self.queue.current
        status = "⏸️ Пауза" if self.is_paused else "🎵 Сейчас играет"
        embed = disnake.Embed(title=status, color=EMBED_COLOR)
        if not track:
            embed.description = "Ничего не играет."
            return embed
        embed.description = f"**{track_link(track)}**" + (f"\n{track.artist}" if track.artist else "")
        embed.add_field(name="⏱ Длительность", value=format_duration(track.duration), inline=True)
        embed.add_field(name="🔊 Громкость", value=f"{round(self.volume * 100)}%", inline=True)
        embed.add_field(name="🔁 Повтор", value=LOOP_TEXT[self.queue.loop], inline=True)
        if track.duration and not self.is_paused:
            end = int(time.time()) + max(0, track.duration - self.elapsed())
            embed.add_field(name="⏳ Закончится", value=f"<t:{end}:R>", inline=True)
        src = track.stream_source or track.source
        origin = f"{SOURCE_EMOJI[track.source]} {SOURCE_LABELS[track.source]}"
        if track.stream_source and track.stream_source != track.source:
            origin += f" → {SOURCE_LABELS[src]}"
        embed.add_field(name="📡 Источник", value=origin, inline=True)
        embed.add_field(name="👤 Заказал", value=track.requester_name or "—", inline=True)
        nxt = self.queue.items[0] if self.queue.items else None
        if nxt:
            embed.set_footer(text=f"Далее: {nxt.title[:80]}  •  в очереди: {len(self.queue)} "
                                  f"({format_duration(self.queue.total_duration())})")
        else:
            embed.set_footer(text="Очередь пуста: добавьте треки через /music play")
        embed.set_image(url="attachment://nowplaying.png")
        return embed

    async def _card_file(self, track: Track) -> disnake.File:
        async with aiohttp.ClientSession() as session:
            cover = await fetch_cover(session, track.thumbnail)
        png = await asyncio.to_thread(render_now_playing, track, cover)
        return disnake.File(io.BytesIO(png), filename="nowplaying.png")

    async def send_panel(self) -> None:
        """Нова панель з карткою внизу чату; стара панель видаляється, щоб кнопки завжди були під рукою."""
        from .views import PlayerView
        track = self.queue.current
        if not track:
            return
        old = self.panel
        try:
            file = await self._card_file(track)
            self.panel = await self.text_channel.send(embed=self.build_embed(), file=file, view=PlayerView(self))
        except disnake.HTTPException:
            log.warning("Не вдалось надіслати панель плеєра", exc_info=True)
            return
        if old:
            with contextlib.suppress(disnake.HTTPException):
                await old.delete()

    async def refresh_panel(self) -> None:
        """Оновлює embed і кнопки існуючої панелі без перемальовування картки."""
        from .views import PlayerView
        if self.panel:
            with contextlib.suppress(disnake.HTTPException):
                await self.panel.edit(embed=self.build_embed(), view=PlayerView(self))

    async def _close_panel(self, text: str) -> None:
        panel, self.panel = self.panel, None
        if panel:
            with contextlib.suppress(disnake.HTTPException):
                await panel.edit(content=text, embed=None, attachments=[], view=None)

    async def _notify(self, text: str) -> None:
        with contextlib.suppress(disnake.HTTPException):
            await self.text_channel.send(text, delete_after=30)


def ensure_player(bot, guild: disnake.Guild, text_channel) -> GuildPlayer:
    player = _PLAYERS.get(guild.id)
    if player is None:
        player = GuildPlayer(bot, guild, text_channel)
    else:
        player.text_channel = text_channel   # панель переїжджає в канал, де щойно просили трек
    return player
