"""Музика: /music (слеш) і !music / !m (префікс, для локальних тестів). Обробники спільні, див. actions.py."""
import disnake
from disnake.ext import commands

from utils.config import MUSIC_ALONE_LEAVE_SECONDS
from . import actions
from .actions import Ctx
from .player import get_player

SOURCE_CHOICES = {"YouTube": "youtube", "SoundCloud": "soundcloud", "Spotify": "spotify", "Яндекс Музыка": "yandex"}
LOOP_CHOICES = {"Выключить": "off", "Один трек": "track", "Вся очередь": "queue"}


async def query_autocomplete(inter: disnake.ApplicationCommandInteraction, text: str) -> dict:
    return await actions.autocomplete(text)


class MusicCog(commands.Cog):
    """Музичний плеєр: пошук і програвання з YouTube, SoundCloud, Spotify, Яндекс Музики."""

    def __init__(self, bot: commands.Bot):
        self.bot = bot

    # ------------------------------------------------------------------ слеш
    @commands.slash_command(name="music", description="Музыка: YouTube, SoundCloud, Spotify, Яндекс Музыка")
    @commands.guild_only()
    async def music(self, inter: disnake.ApplicationCommandInteraction):
        pass

    @music.sub_command(name="play", description="Включить трек или плейлист по названию или ссылке")
    async def s_play(self, inter: disnake.ApplicationCommandInteraction,
                     query: str = commands.Param(description="Название или ссылка (YouTube, SoundCloud, Spotify, Яндекс)",
                                                 autocomplete=query_autocomplete),
                     source: str = commands.Param(default=None, choices=SOURCE_CHOICES, description="Где искать по названию"),
                     next: bool = commands.Param(default=False, description="Поставить следующим в очереди")):
        await actions.play(Ctx(inter), query, source, play_next=next)

    @music.sub_command(name="search", description="Найти трек и выбрать из списка")
    async def s_search(self, inter: disnake.ApplicationCommandInteraction,
                       query: str = commands.Param(description="Что искать"),
                       source: str = commands.Param(default=None, choices=SOURCE_CHOICES, description="Только один сервис")):
        await actions.search(Ctx(inter), query, source)

    @music.sub_command(name="pause", description="Поставить на паузу")
    async def s_pause(self, inter: disnake.ApplicationCommandInteraction):
        await actions.pause(Ctx(inter))

    @music.sub_command(name="resume", description="Продолжить воспроизведение")
    async def s_resume(self, inter: disnake.ApplicationCommandInteraction):
        await actions.resume(Ctx(inter))

    @music.sub_command(name="skip", description="Пропустить текущий трек")
    async def s_skip(self, inter: disnake.ApplicationCommandInteraction):
        await actions.skip(Ctx(inter))

    @music.sub_command(name="stop", description="Остановить музыку, очистить очередь и выйти")
    async def s_stop(self, inter: disnake.ApplicationCommandInteraction):
        await actions.stop(Ctx(inter))

    @music.sub_command(name="queue", description="Показать очередь")
    async def s_queue(self, inter: disnake.ApplicationCommandInteraction,
                      page: int = commands.Param(default=1, ge=1, description="Страница")):
        await actions.queue(Ctx(inter), page)

    @music.sub_command(name="nowplaying", description="Показать панель текущего трека")
    async def s_np(self, inter: disnake.ApplicationCommandInteraction):
        await actions.nowplaying(Ctx(inter))

    @music.sub_command(name="loop", description="Режим повтора")
    async def s_loop(self, inter: disnake.ApplicationCommandInteraction,
                     mode: str = commands.Param(default=None, choices=LOOP_CHOICES, description="Без выбора: переключить по кругу")):
        await actions.loop(Ctx(inter), mode)

    @music.sub_command(name="shuffle", description="Перемешать очередь")
    async def s_shuffle(self, inter: disnake.ApplicationCommandInteraction):
        await actions.shuffle(Ctx(inter))

    @music.sub_command(name="volume", description="Громкость музыки")
    async def s_volume(self, inter: disnake.ApplicationCommandInteraction,
                       percent: int = commands.Param(default=None, ge=0, le=100, description="0-100")):
        await actions.volume(Ctx(inter), percent)

    @music.sub_command(name="remove", description="Убрать трек из очереди по номеру")
    async def s_remove(self, inter: disnake.ApplicationCommandInteraction,
                       position: int = commands.Param(ge=1, description="Номер в очереди")):
        await actions.remove(Ctx(inter), position)

    @music.sub_command(name="clear", description="Очистить очередь (текущий трек доиграет)")
    async def s_clear(self, inter: disnake.ApplicationCommandInteraction):
        await actions.clear(Ctx(inter))

    # ---------------------------------------------------------------- префікс
    @commands.group(name="music", aliases=["m", "музыка"], invoke_without_command=True)
    @commands.guild_only()
    async def p_music(self, ctx: commands.Context, *, query: str = None):
        """!music <название|ссылка> — то же, что !music play."""
        if query:
            await actions.play_or_pick(Ctx(ctx), query)
        else:
            await ctx.send(embed=actions.help_embed())

    @p_music.command(name="help", aliases=["h"])
    async def p_help(self, ctx):
        await ctx.send(embed=actions.help_embed())

    @p_music.command(name="play", aliases=["p"])
    async def p_play(self, ctx, *, query: str):
        await actions.play_or_pick(Ctx(ctx), query)

    @p_music.command(name="next", aliases=["playnext", "pn"])
    async def p_next(self, ctx, *, query: str):
        await actions.play_or_pick(Ctx(ctx), query, play_next=True)

    @p_music.command(name="search", aliases=["find", "s"])
    async def p_search(self, ctx, *, query: str):
        await actions.search(Ctx(ctx), query)

    @p_music.command(name="pause")
    async def p_pause(self, ctx):
        await actions.pause(Ctx(ctx))

    @p_music.command(name="resume", aliases=["unpause", "r"])
    async def p_resume(self, ctx):
        await actions.resume(Ctx(ctx))

    @p_music.command(name="skip", aliases=["n"])
    async def p_skip(self, ctx):
        await actions.skip(Ctx(ctx))

    @p_music.command(name="stop", aliases=["leave", "dc", "disconnect"])
    async def p_stop(self, ctx):
        await actions.stop(Ctx(ctx))

    @p_music.command(name="queue", aliases=["q", "list"])
    async def p_queue(self, ctx, page: int = 1):
        await actions.queue(Ctx(ctx), page)

    @p_music.command(name="nowplaying", aliases=["np", "now"])
    async def p_np(self, ctx):
        await actions.nowplaying(Ctx(ctx))

    @p_music.command(name="loop", aliases=["repeat", "l"])
    async def p_loop(self, ctx, mode: str = None):
        await actions.loop(Ctx(ctx), mode)

    @p_music.command(name="shuffle", aliases=["mix"])
    async def p_shuffle(self, ctx):
        await actions.shuffle(Ctx(ctx))

    @p_music.command(name="volume", aliases=["vol", "v"])
    async def p_volume(self, ctx, percent: int = None):
        if percent is not None and not 0 <= percent <= 100:
            await ctx.send("❌ Громкость от 0 до 100.")
            return
        await actions.volume(Ctx(ctx), percent)

    @p_music.command(name="remove", aliases=["rm"])
    async def p_remove(self, ctx, position: int):
        await actions.remove(Ctx(ctx), position)

    @p_music.command(name="clear")
    async def p_clear(self, ctx):
        await actions.clear(Ctx(ctx))

    # ------------------------------------------------------------ голосові події
    @commands.Cog.listener()
    async def on_voice_state_update(self, member: disnake.Member, before: disnake.VoiceState, after: disnake.VoiceState):
        player = get_player(member.guild.id)
        if not player:
            return
        if member.id == self.bot.user.id:
            if after.channel is None:
                # Бота відʼєднали (кікнули або /sound stop): прибираємо стан, голосове вже закрите
                await player.destroy(disconnect=False)
            return
        vc = member.guild.voice_client
        if not vc or not vc.channel:
            return
        if any(not m.bot for m in vc.channel.members):
            player.cancel_leave()
        elif before.channel == vc.channel:
            # Усі люди вийшли: чекаємо трохи на випадок швидкого перепідключення
            player.schedule_leave(MUSIC_ALONE_LEAVE_SECONDS)


def setup(bot: commands.Bot):
    bot.add_cog(MusicCog(bot))
