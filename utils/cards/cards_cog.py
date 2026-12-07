"""Команди карток героїв Dota: /cards (слеш) та !cards (префіксна версія)."""
import disnake
from disnake.ext import commands

from .data import RARITIES, RARITY_RU
from .helpers import (
    CardReply, build_collection_embed, build_info_embed, open_daily, open_pack, show_card,
)
from .views import CollectionView, SellView, sell_prompt

RARITY_CHOICES = {RARITY_RU[r]: r for r in RARITIES}


async def _send(target, reply: CardReply, slash: bool) -> None:
    """Відправляє CardReply: слеш після defer (followup) або звичайним повідомленням."""
    kwargs = {k: v for k, v in (("embed", reply.embed), ("file", reply.file)) if v is not None}
    if slash:
        await target.followup.send(reply.text, ephemeral=reply.ephemeral, **kwargs)
    else:
        await target.send(reply.text, **kwargs)


async def _collection(target, member: disnake.Member, viewer_id: int, slash: bool) -> None:
    embed, pages = build_collection_embed(member)
    view = CollectionView(viewer_id, member, pages) if pages > 1 else None
    if slash:
        message = await target.followup.send(embed=embed, view=view or disnake.utils.MISSING)
    else:
        message = await target.send(embed=embed, view=view or disnake.utils.MISSING)
    if view:
        view.message = message


async def _sell(target, member: disnake.Member, rarity: str | None, slash: bool) -> None:
    rarities = {rarity} if rarity else None
    prompt = sell_prompt(member.id, rarities)
    if prompt is None:
        reply = CardReply(text="ℹ️ Дубликатов для продажи нет.", ephemeral=True)
        await _send(target, reply, slash)
        return
    view = SellView(member.id, member, rarities)
    if slash:
        view.message = await target.followup.send(prompt, view=view, ephemeral=True)
    else:
        view.message = await target.send(prompt, view=view)


class CardsCog(commands.Cog):
    """Колекційні картки героїв Dota: паки за монети, щоденна картка, колекція, продаж дублікатів."""

    def __init__(self, bot: commands.Bot):
        self.bot = bot

    # ---------- Слеш-команди ----------
    @commands.slash_command(name="cards", description="Карточки героев Dota: паки, коллекция")
    async def cards(self, inter: disnake.ApplicationCommandInteraction):
        pass

    @cards.sub_command(name="info", description="Цены, шансы и как это работает")
    async def info(self, inter: disnake.ApplicationCommandInteraction):
        await inter.response.send_message(embed=build_info_embed(inter.author.id), ephemeral=True)

    @cards.sub_command(name="open", description="Купить и открыть пак карточек за монеты")
    async def open(self, inter: disnake.ApplicationCommandInteraction):
        await inter.response.defer()  # генерація картинки може тривати кілька секунд
        reply = await open_pack(inter.author)
        if reply.text:
            await inter.edit_original_response(content=reply.text)
        else:
            await inter.edit_original_response(embed=reply.embed, file=reply.file)

    @cards.sub_command(name="daily", description="Бесплатная карточка раз в сутки")
    async def daily(self, inter: disnake.ApplicationCommandInteraction):
        await inter.response.defer()
        reply = await open_daily(inter.author)
        if reply.text:
            await inter.edit_original_response(content=reply.text)
        else:
            await inter.edit_original_response(embed=reply.embed, file=reply.file)

    @cards.sub_command(name="collection", description="Показать коллекцию карточек")
    async def collection(
        self,
        inter: disnake.ApplicationCommandInteraction,
        user: disnake.Member = commands.Param(default=None, description="Участник (по умолчанию вы)"),
    ):
        member = user or inter.author
        if member.bot:
            await inter.response.send_message("❌ У ботов нет коллекции.", ephemeral=True)
            return
        await inter.response.defer()
        await _collection(inter, member, inter.author.id, slash=True)

    @cards.sub_command(name="view", description="Показать свою карточку героя")
    async def view(
        self,
        inter: disnake.ApplicationCommandInteraction,
        hero: str = commands.Param(description="Имя героя (можно сокращение, например pa)"),
    ):
        await inter.response.defer()
        reply = await show_card(inter.author, hero)
        if reply.text:
            await inter.edit_original_response(content=reply.text)
        else:
            await inter.edit_original_response(embed=reply.embed, file=reply.file)

    @cards.sub_command(name="sell", description="Продать дубликаты (по одной копии останется)")
    async def sell(
        self,
        inter: disnake.ApplicationCommandInteraction,
        rarity: str = commands.Param(default=None, choices=RARITY_CHOICES, description="Только эта редкость"),
    ):
        await inter.response.defer(ephemeral=True)
        await _sell(inter, inter.author, rarity, slash=True)

    # ---------- Префіксні команди ----------
    @commands.group(name="cards", aliases=["card", "pack"], invoke_without_command=True)
    async def cards_prefix(self, ctx: commands.Context):
        """Довідка по картках: !cards"""
        await ctx.send(embed=build_info_embed(ctx.author.id))

    @cards_prefix.command(name="open", aliases=["buy"])
    async def open_prefix(self, ctx: commands.Context):
        """Купити й відкрити пак: !cards open"""
        async with ctx.typing():
            reply = await open_pack(ctx.author)
        await _send(ctx, reply, slash=False)

    @cards_prefix.command(name="daily")
    async def daily_prefix(self, ctx: commands.Context):
        """Безкоштовна щоденна картка: !cards daily"""
        async with ctx.typing():
            reply = await open_daily(ctx.author)
        await _send(ctx, reply, slash=False)

    @cards_prefix.command(name="list", aliases=["collection", "inv"])
    async def list_prefix(self, ctx: commands.Context, member: disnake.Member = None):
        """Колекція: !cards list [@user]"""
        member = member or ctx.author
        if member.bot:
            await ctx.send("❌ У ботов нет коллекции.")
            return
        await _collection(ctx, member, ctx.author.id, slash=False)

    @cards_prefix.command(name="view", aliases=["show"])
    async def view_prefix(self, ctx: commands.Context, *, hero: str):
        """Показати свою картку: !cards view <герой>"""
        async with ctx.typing():
            reply = await show_card(ctx.author, hero)
        await _send(ctx, reply, slash=False)

    @cards_prefix.command(name="sell")
    async def sell_prefix(self, ctx: commands.Context):
        """Продати дублікати: !cards sell"""
        await _sell(ctx, ctx.author, None, slash=False)


def setup(bot: commands.Bot):
    bot.add_cog(CardsCog(bot))
