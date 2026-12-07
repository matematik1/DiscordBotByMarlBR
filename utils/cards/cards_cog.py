"""Команди карток героїв Dota: /cards (слеш) та !cards (префіксна версія)."""
import disnake
from disnake.ext import commands, tasks

from . import auction
from .data import RARITIES, RARITY_RU
from utils.event.dle.game import find_hero
from .helpers import (
    CardReply, build_collection_embed, build_info_embed, open_daily, open_pack, play_open_animation, show_card,
)
from .views import CollectionView, ResultView, SellView, sell_prompt

RARITY_CHOICES = {RARITY_RU[r]: r for r in RARITIES}


async def _send(target, reply: CardReply, slash: bool) -> None:
    """Відправляє CardReply: слеш після defer (followup) або звичайним повідомленням."""
    kwargs = {k: v for k, v in (("embed", reply.embed), ("file", reply.file)) if v is not None}
    if slash:
        await target.followup.send(reply.text, ephemeral=reply.ephemeral, **kwargs)
    else:
        await target.send(reply.text, **kwargs)


async def _show_slash(inter: disnake.ApplicationCommandInteraction, reply: CardReply) -> None:
    """Слеш-відповідь: помилка текстом або анімація відкриття (редагування відкладеної відповіді)."""
    if reply.text:
        await inter.edit_original_response(content=reply.text)
        return
    view = ResultView(inter.author.id, inter.author, {c.hero_id for c in reply.cards})
    view.message = await play_open_animation(lambda **kw: inter.edit_original_response(**kw), reply, view)


async def _show_prefix(ctx: commands.Context, reply: CardReply) -> None:
    """Префіксна відповідь: анімація редагуванням одного повідомлення."""
    if reply.text:
        await ctx.send(reply.text)
        return
    message = await ctx.send(embed=disnake.Embed(title="⏳ Открываем пак...", color=disnake.Color.dark_grey()))
    view = ResultView(ctx.author.id, ctx.author, {c.hero_id for c in reply.cards})
    view.message = await play_open_animation(lambda **kw: message.edit(**kw), reply, view)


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

    async def cog_load(self):
        self.auction_loop.start()

    def cog_unload(self):
        self.auction_loop.cancel()

    @tasks.loop(minutes=1)
    async def auction_loop(self):
        """Закриває лоти за часом і оголошує результат у каналі, де лот створили."""
        for channel_id, text in auction.close_expired():
            channel = self.bot.get_channel(channel_id)
            if channel is None:
                continue
            try:
                await channel.send(text)
            except (disnake.Forbidden, disnake.HTTPException):
                pass

    @auction_loop.before_loop
    async def before_auction_loop(self):
        await self.bot.wait_until_ready()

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
        await _show_slash(inter, reply)

    @cards.sub_command(name="daily", description="Бесплатная карточка раз в сутки")
    async def daily(self, inter: disnake.ApplicationCommandInteraction):
        await inter.response.defer()
        reply = await open_daily(inter.author)
        await _show_slash(inter, reply)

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

    # ---------- Аукціон (слеш) ----------
    @cards.sub_command_group(name="auction", description="Аукцион редких карточек")
    async def auction_group(self, inter: disnake.ApplicationCommandInteraction):
        pass

    @auction_group.sub_command(name="list", description="Активные лоты")
    async def auction_list(self, inter: disnake.ApplicationCommandInteraction):
        await inter.response.send_message(embed=_auction_embed())

    @auction_group.sub_command(name="create", description="Выставить карточку на аукцион")
    async def auction_create(
        self,
        inter: disnake.ApplicationCommandInteraction,
        hero: str = commands.Param(description="Имя героя"),
        start_price: int = commands.Param(ge=1, description="Стартовая цена"),
        buyout: int = commands.Param(default=0, ge=0, description="Цена мгновенного выкупа (необязательно)"),
    ):
        found, _ = find_hero(hero)
        text = auction.create_lot(inter.author.id, inter.author.display_name, found["heroId"], start_price, buyout,
                                  inter.channel_id) if found else "❌ Герой не найден."
        await inter.response.send_message(text, ephemeral=text.startswith("❌"))

    @auction_group.sub_command(name="bid", description="Сделать ставку на лот")
    async def auction_bid(
        self,
        inter: disnake.ApplicationCommandInteraction,
        lot: int = commands.Param(ge=1, description="Номер лота"),
        amount: int = commands.Param(ge=1, description="Ставка"),
    ):
        text = auction.place_bid(lot, inter.author.id, inter.author.display_name, amount)
        await inter.response.send_message(text, ephemeral=text.startswith(("❌", "ℹ️")))

    @auction_group.sub_command(name="buyout", description="Выкупить лот по цене выкупа")
    async def auction_buyout(
        self, inter: disnake.ApplicationCommandInteraction, lot: int = commands.Param(ge=1, description="Номер лота"),
    ):
        text = auction.place_bid(lot, inter.author.id, inter.author.display_name, buyout=True)
        await inter.response.send_message(text, ephemeral=text.startswith("❌"))

    @auction_group.sub_command(name="cancel", description="Снять свой лот (если нет ставок)")
    async def auction_cancel(
        self, inter: disnake.ApplicationCommandInteraction, lot: int = commands.Param(ge=1, description="Номер лота"),
    ):
        text = auction.cancel_lot(lot, inter.author.id)
        await inter.response.send_message(text, ephemeral=text.startswith("❌"))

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
        await _show_prefix(ctx, reply)

    @cards_prefix.command(name="daily")
    async def daily_prefix(self, ctx: commands.Context):
        """Безкоштовна щоденна картка: !cards daily"""
        async with ctx.typing():
            reply = await open_daily(ctx.author)
        await _show_prefix(ctx, reply)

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

    @cards_prefix.group(name="auction", aliases=["ah"], invoke_without_command=True)
    async def auction_prefix(self, ctx: commands.Context):
        """Список лотів: !cards auction"""
        await ctx.send(embed=_auction_embed())

    @auction_prefix.command(name="create")
    async def auction_create_prefix(self, ctx: commands.Context, start_price: int, buyout: int, *, hero: str):
        """Виставити картку: !cards auction create <старт> <викуп або 0> <герой>"""
        found, _ = find_hero(hero)
        await ctx.send(auction.create_lot(ctx.author.id, ctx.author.display_name, found["heroId"], start_price, buyout,
                                          ctx.channel.id) if found else "❌ Герой не найден.")

    @auction_prefix.command(name="bid")
    async def auction_bid_prefix(self, ctx: commands.Context, lot: int, amount: int):
        """Ставка: !cards auction bid <лот> <сума>"""
        await ctx.send(auction.place_bid(lot, ctx.author.id, ctx.author.display_name, amount))

    @auction_prefix.command(name="buyout")
    async def auction_buyout_prefix(self, ctx: commands.Context, lot: int):
        """Викуп: !cards auction buyout <лот>"""
        await ctx.send(auction.place_bid(lot, ctx.author.id, ctx.author.display_name, buyout=True))

    @auction_prefix.command(name="cancel")
    async def auction_cancel_prefix(self, ctx: commands.Context, lot: int):
        """Зняти лот: !cards auction cancel <лот>"""
        await ctx.send(auction.cancel_lot(lot, ctx.author.id))

    @cards_prefix.command(name="sell")
    async def sell_prefix(self, ctx: commands.Context):
        """Продати дублікати: !cards sell"""
        await _sell(ctx, ctx.author, None, slash=False)


def _auction_embed() -> disnake.Embed:
    lots = auction.active_lots()
    return disnake.Embed(
        title="🔨 Аукцион карточек",
        description="\n".join(auction.lot_line(lot) for lot in lots[:15]) or "Активных лотов нет.",
        color=disnake.Color.orange(),
    )


def setup(bot: commands.Bot):
    bot.add_cog(CardsCog(bot))
