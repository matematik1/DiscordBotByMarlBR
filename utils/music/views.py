"""Кнопки плеєра, пагінована черга, вибір результату пошуку, вікно «Добавить трек»."""
import disnake

from .player import EMBED_COLOR, GuildPlayer, track_link
from .queue import MusicQueue, format_duration
from .sources import SOURCE_EMOJI, SOURCE_LABELS

LOOP_EMOJI = {"off": "➡️", "track": "🔂", "queue": "🔁"}
VOLUME_STEP = 0.10


def same_channel_error(player: GuildPlayer, user) -> str | None:
    """Текст помилки, якщо користувач не в тому ж голосовому каналі, що й бот."""
    vc = player.vc
    voice = getattr(user, "voice", None)
    if not vc or not voice or voice.channel != vc.channel:
        return "🔇 Зайдите в голосовой канал бота, чтобы управлять музыкой."
    return None


def queue_embed(queue: MusicQueue, page: int = 0) -> tuple:
    """(embed, фактична сторінка, всього сторінок)."""
    items, first, pages = queue.page(page)
    page = (first - 1) // 10
    embed = disnake.Embed(title="📜 Очередь", color=EMBED_COLOR)
    if queue.current:
        embed.add_field(name="Сейчас играет", value=f"{track_link(queue.current)} `{format_duration(queue.current.duration)}`",
                        inline=False)
    if items:
        lines = [f"`{first + i}.` {SOURCE_EMOJI[t.source]} {track_link(t)}"
                 f"{' — ' + t.artist if t.artist else ''} `{format_duration(t.duration)}`" for i, t in enumerate(items)]
        embed.add_field(name="Далее", value="\n".join(lines)[:1024], inline=False)
    elif not queue.current:
        embed.description = "Очередь пуста. Добавьте трек: `/music play`."
    else:
        embed.add_field(name="Далее", value="Больше ничего нет.", inline=False)
    embed.set_footer(text=f"Треков в очереди: {len(queue)} • {format_duration(queue.total_duration())} • стр. {page + 1}/{pages}")
    return embed, page, pages


class QueueView(disnake.ui.View):
    def __init__(self, player: GuildPlayer, page: int = 0):
        super().__init__(timeout=120)
        self.player, self.page = player, page
        self._sync()

    def _sync(self) -> None:
        _, self.page, pages = queue_embed(self.player.queue, self.page)
        self.prev_btn.disabled = self.page <= 0
        self.next_btn.disabled = self.page >= pages - 1

    @disnake.ui.button(emoji="◀️", style=disnake.ButtonStyle.secondary)
    async def prev_btn(self, button, inter: disnake.MessageInteraction):
        self.page -= 1
        self._sync()
        await inter.response.edit_message(embed=queue_embed(self.player.queue, self.page)[0], view=self)

    @disnake.ui.button(emoji="▶️", style=disnake.ButtonStyle.secondary)
    async def next_btn(self, button, inter: disnake.MessageInteraction):
        self.page += 1
        self._sync()
        await inter.response.edit_message(embed=queue_embed(self.player.queue, self.page)[0], view=self)


class AddModal(disnake.ui.Modal):
    def __init__(self, player: GuildPlayer):
        self.player = player
        super().__init__(title="Добавить трек", custom_id=f"music_add_{player.guild.id}", components=[
            disnake.ui.TextInput(label="Название или ссылка", custom_id="query", max_length=300,
                                 placeholder="Daft Punk One More Time, ссылка Spotify/YouTube/SoundCloud/Яндекс")])

    async def callback(self, inter: disnake.ModalInteraction):
        from .actions import Ctx, play
        await play(Ctx(inter), inter.text_values["query"], ephemeral=True)


class PlayerView(disnake.ui.View):
    """Кнопки під панеллю. Керувати можуть лише ті, хто сидить в одному голосовому каналі з ботом."""

    def __init__(self, player: GuildPlayer):
        super().__init__(timeout=None)
        self.player = player
        paused = player.is_paused
        self.pause_btn.emoji = "▶️" if paused else "⏸️"
        self.pause_btn.style = disnake.ButtonStyle.success if paused else disnake.ButtonStyle.primary
        self.loop_btn.emoji = LOOP_EMOJI[player.queue.loop]
        self.loop_btn.style = disnake.ButtonStyle.success if player.queue.loop != "off" else disnake.ButtonStyle.secondary

    async def interaction_check(self, inter: disnake.MessageInteraction) -> bool:
        error = same_channel_error(self.player, inter.author)
        if error:
            await inter.response.send_message(error, ephemeral=True)
            return False
        return True

    async def _refresh(self, inter: disnake.MessageInteraction) -> None:
        await inter.response.edit_message(embed=self.player.build_embed(), view=PlayerView(self.player))

    @disnake.ui.button(emoji="⏸️", style=disnake.ButtonStyle.primary, row=0)
    async def pause_btn(self, button, inter):
        if not self.player.pause():
            self.player.resume()
        await self._refresh(inter)

    @disnake.ui.button(emoji="⏭️", style=disnake.ButtonStyle.secondary, row=0)
    async def skip_btn(self, button, inter):
        await inter.response.defer()
        await self.player.skip()

    @disnake.ui.button(emoji="⏹️", style=disnake.ButtonStyle.danger, row=0)
    async def stop_btn(self, button, inter):
        await inter.response.defer()
        await self.player.destroy()

    @disnake.ui.button(emoji="➡️", style=disnake.ButtonStyle.secondary, row=0)
    async def loop_btn(self, button, inter):
        self.player.queue.cycle_loop()
        await self._refresh(inter)

    @disnake.ui.button(emoji="🔀", style=disnake.ButtonStyle.secondary, row=0)
    async def shuffle_btn(self, button, inter):
        self.player.queue.shuffle()
        await self._refresh(inter)

    @disnake.ui.button(emoji="🔉", style=disnake.ButtonStyle.secondary, row=1)
    async def vol_down_btn(self, button, inter):
        self.player.set_volume(self.player.volume - VOLUME_STEP)
        await self._refresh(inter)

    @disnake.ui.button(emoji="🔊", style=disnake.ButtonStyle.secondary, row=1)
    async def vol_up_btn(self, button, inter):
        self.player.set_volume(self.player.volume + VOLUME_STEP)
        await self._refresh(inter)

    @disnake.ui.button(label="Очередь", emoji="📜", style=disnake.ButtonStyle.secondary, row=1)
    async def queue_btn(self, button, inter):
        embed, page, _ = queue_embed(self.player.queue)
        await inter.response.send_message(embed=embed, view=QueueView(self.player, page), ephemeral=True)

    @disnake.ui.button(label="Добавить", emoji="➕", style=disnake.ButtonStyle.success, row=1)
    async def add_btn(self, button, inter):
        await inter.response.send_modal(AddModal(self.player))


class SearchSelect(disnake.ui.Select):
    def __init__(self, tracks: list):
        options = [disnake.SelectOption(
            label=t.title[:100], value=str(i),
            description=f"{t.artist[:50]} • {format_duration(t.duration)} • {SOURCE_LABELS[t.source]}"[:100],
            emoji=SOURCE_EMOJI[t.source]) for i, t in enumerate(tracks)]
        super().__init__(placeholder="Выберите трек, чтобы добавить в очередь", options=options)


class SearchView(disnake.ui.View):
    """Результати пошуку: вибір зі списку додає трек у чергу. Користуватись може лише автор пошуку."""

    def __init__(self, ctx, tracks: list):
        super().__init__(timeout=90)
        self.ctx, self.tracks = ctx, tracks
        self.message = None
        self.add_item(SearchSelect(tracks))

    async def interaction_check(self, inter: disnake.MessageInteraction) -> bool:
        if inter.author.id != self.ctx.author.id:
            await inter.response.send_message("Это меню поиска другого участника. Запустите свой `/music search`.", ephemeral=True)
            return False
        return True

    async def on_timeout(self) -> None:
        if self.message:
            try:
                await self.message.edit(view=None)
            except disnake.HTTPException:
                pass


def search_embed(query: str, tracks: list) -> disnake.Embed:
    embed = disnake.Embed(title=f"🔎 Результаты: {query[:80]}", color=EMBED_COLOR)
    embed.description = "\n".join(
        f"`{i + 1}.` {SOURCE_EMOJI[t.source]} {track_link(t)}{' — ' + t.artist if t.artist else ''} `{format_duration(t.duration)}`"
        for i, t in enumerate(tracks))[:4000]
    embed.set_footer(text="Выберите трек в списке ниже. Источник можно задать префиксом: sc: yt: sp: ym:")
    return embed
