"""Команди карток героїв Dota: /cards (слеш) та !cards (префіксна версія)."""
import disnake
from disnake.ext import commands, tasks

from . import auction, auction_ui, storage, trade as trade_mod
from utils.help import build_section_embed
from utils.config import CARD_BULK_MAX_QTY, CARD_CRAFT_COST
from .data import CARDS, CATALOG, RARITIES, RARITY_EMOJI, RARITY_RU, rarity_rank
from utils.economy.currency import fmt_money
from utils.event.dle.game import find_hero
from .helpers import (
    CardReply, build_collection, buy_packs, foil_sell_price, sell_foil, build_info_embed, build_profile_embed, build_top_embed, craft, open_daily, open_pack, play_open_animation, show_card,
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
    view = ResultView(inter.author.id, inter.author, {c.hero_id for c in reply.cards}, reply.premium)
    view.message = await play_open_animation(lambda **kw: inter.edit_original_response(**kw), reply, view)


async def _show_prefix(ctx: commands.Context, reply: CardReply) -> None:
    """Префіксна відповідь: анімація редагуванням одного повідомлення."""
    if reply.text:
        await ctx.send(reply.text)
        return
    message = await ctx.send(embed=disnake.Embed(title="⏳ Открываем пак...", color=disnake.Color.dark_grey()))
    view = ResultView(ctx.author.id, ctx.author, {c.hero_id for c in reply.cards}, reply.premium)
    view.message = await play_open_animation(lambda **kw: message.edit(**kw), reply, view)


async def _collection(target, member: disnake.Member, viewer_id: int, slash: bool) -> None:
    embed, file, pages = await build_collection(member)
    view = CollectionView(viewer_id, member, pages)
    if slash:
        message = await target.followup.send(embed=embed, file=file, view=view)
    else:
        message = await target.send(embed=embed, file=file, view=view)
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


async def _card_autocomplete(inter: disnake.ApplicationCommandInteraction, query: str) -> dict[str, str]:
    """Підказки при виставленні лота: власні картки, які можна продавати на аукціоні (до 25)."""
    return dict(list(auction_ui.owned_tradable(inter.author.id, query).items())[:25])


async def _own_card_autocomplete(inter: disnake.ApplicationCommandInteraction, query: str) -> dict[str, str]:
    """Підказки для обміну: ваші звичайні картки (foil не обмінюються)."""
    owned = storage.get_collection(inter.author.id)
    query = query.lower()
    cards = sorted((CARDS[h] for h in owned if query in CARDS[h].name.lower()), key=lambda c: (-rarity_rank(c.rarity), c.name))
    return {f"{RARITY_EMOJI[c.rarity]} {c.name} (x{owned[c.hero_id]})": str(c.hero_id) for c in cards[:25]}


async def _dup_card_autocomplete(inter: disnake.ApplicationCommandInteraction, query: str) -> dict[str, str]:
    """Підказки для крафту: картки, у яких є зайві копії."""
    owned = storage.get_collection(inter.author.id)
    query = query.lower()
    cards = [CARDS[h] for h, n in owned.items() if n > 1 and CARDS[h].rarity in CARD_CRAFT_COST and query in CARDS[h].name.lower()]
    return {f"{RARITY_EMOJI[c.rarity]} {c.name} (лишних: {owned[c.hero_id] - 1})": str(c.hero_id) for c in cards[:25]}


async def _foil_autocomplete(inter: disnake.ApplicationCommandInteraction, query: str) -> dict[str, str]:
    """Підказки для продажу: ваші foil-картки з ціною."""
    foils = storage.get_foils(inter.author.id)
    query = query.lower()
    cards = sorted((CARDS[h] for h in foils if query in CARDS[h].name.lower()), key=lambda c: (-rarity_rank(c.rarity), c.name))
    return {f"✨ {c.name} · {foil_sell_price(c.rarity)} монет (x{foils[c.hero_id]})": str(c.hero_id) for c in cards[:25]}


async def _any_card_autocomplete(inter: disnake.ApplicationCommandInteraction, query: str) -> dict[str, str]:
    """Підказки для обміну: будь-яка картка з каталогу."""
    query = query.lower()
    cards = [c for c in CATALOG if query in c.name.lower()]
    return {f"{RARITY_EMOJI[c.rarity]} {c.name}": str(c.hero_id) for c in cards[:25]}


def _resolve_card(value: str) -> int | None:
    """Значення автодоповнення (id героя) або введена вручну назва героя."""
    if value.isdigit():
        return int(value)
    found, _ = find_hero(value)
    return found["heroId"] if found else None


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
        """Закриває лоти за часом, оновлює повідомлення лота й оголошує результат із картинкою."""
        for lot, text in auction.close_expired():
            await auction_ui.announce_result(self.bot, lot, text)

    @auction_loop.before_loop
    async def before_auction_loop(self):
        await self.bot.wait_until_ready()

    # ---------- Слеш-команди ----------
    @commands.slash_command(name="cards", description="Карточки героев Dota: паки, коллекция, обмен, аукцион")
    async def cards(self, inter: disnake.ApplicationCommandInteraction):
        pass

    @cards.sub_command(name="info", description="Цены, шансы выпадения и правила")
    async def info(self, inter: disnake.ApplicationCommandInteraction):
        await inter.response.send_message(embed=build_info_embed(inter.author.id), ephemeral=True)

    @cards.sub_command(name="help", description="Все команды карточек с описанием")
    async def help_slash(self, inter: disnake.ApplicationCommandInteraction):
        await inter.response.send_message(embed=build_section_embed("cards", inter.author), ephemeral=True)

    @cards.sub_command(name="open", description="Купить и открыть пак карточек")
    async def open(
        self,
        inter: disnake.ApplicationCommandInteraction,
        pack: str = commands.Param(default="standard", choices={"Обычный": "standard", "Премиум": "premium"},
                                   description="Тип пака"),
    ):
        await inter.response.defer()  # генерація картинки може тривати кілька секунд
        reply = await open_pack(inter.author, pack == "premium")
        await _show_slash(inter, reply)

    @cards.sub_command(name="daily", description="Бесплатная карточка раз в сутки (+ бонусы за серию)")
    async def daily(self, inter: disnake.ApplicationCommandInteraction):
        await inter.response.defer()
        reply = await open_daily(inter.author)
        await _show_slash(inter, reply)

    @cards.sub_command(name="collection", description="Показать коллекцию (свою или чужую)")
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

    @cards.sub_command(name="view", description="Показать свою карточку героя крупным планом")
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

    @cards.sub_command(name="profile", description="Ваш профиль коллекционера: гарантии, серия, бонусы")
    async def profile(self, inter: disnake.ApplicationCommandInteraction):
        await inter.response.send_message(embed=build_profile_embed(inter.author), ephemeral=True)

    @cards.sub_command(name="top", description="Рейтинг коллекционеров")
    async def top(self, inter: disnake.ApplicationCommandInteraction):
        await inter.response.send_message(embed=build_top_embed(inter.author.id))

    @cards.sub_command(name="craft", description="Крафт: лишние копии → карточка редкостью выше")
    async def craft_cmd(
        self,
        inter: disnake.ApplicationCommandInteraction,
        rarity: str = commands.Param(choices={RARITY_RU[r]: r for r in CARD_CRAFT_COST}, description="Из какой редкости"),
        card: str = commands.Param(default=None, autocomplete=_dup_card_autocomplete,
                                   description="Копии одной карточки: шанс foil выше (необязательно)"),
    ):
        hero_id = _resolve_card(card) if card else None
        if card and (hero_id not in CARDS or CARDS[hero_id].rarity != rarity):
            await inter.response.send_message("❌ Эта карточка другой редкости или не найдена.", ephemeral=True)
            return
        await inter.response.defer()
        reply = await craft(inter.author, rarity, hero_id)
        if reply.text:
            await inter.edit_original_response(content=reply.text)
        else:
            await inter.edit_original_response(embed=reply.embed, file=reply.file)

    @cards.sub_command(name="buy", description="Купить паки в запас (скидка за количество)")
    async def buy(
        self,
        inter: disnake.ApplicationCommandInteraction,
        quantity: int = commands.Param(ge=1, le=CARD_BULK_MAX_QTY, description="Сколько паков"),
        pack: str = commands.Param(default="standard", choices={"Обычный": "standard", "Премиум": "premium"}),
    ):
        text = buy_packs(inter.author, pack, quantity)
        await inter.response.send_message(text, ephemeral=text.startswith("❌"))

    @cards.sub_command(name="sellfoil", description="Продать foil-карточку (даже единственную)")
    async def sellfoil(
        self,
        inter: disnake.ApplicationCommandInteraction,
        card: str = commands.Param(description="Foil-карточка", autocomplete=_foil_autocomplete),
    ):
        hero_id = _resolve_card(card)
        text = sell_foil(inter.author, hero_id) if hero_id in CARDS else "❌ Выберите карточку из списка."
        await inter.response.send_message(text, ephemeral=text.startswith("❌"))

    @cards.sub_command(name="trade", description="Предложить обмен карточками 1 на 1")
    async def trade(
        self,
        inter: disnake.ApplicationCommandInteraction,
        user: disnake.Member = commands.Param(description="С кем меняетесь"),
        give: str = commands.Param(description="Ваша карточка", autocomplete=_own_card_autocomplete),
        want: str = commands.Param(description="Карточка собеседника", autocomplete=_any_card_autocomplete),
        coins: int = commands.Param(default=0, ge=0, description="Доплата монетами от вас (необязательно)"),
    ):
        give_id, want_id = _resolve_card(give), _resolve_card(want)
        if give_id is None or want_id is None or give_id not in CARDS or want_id not in CARDS:
            await inter.response.send_message("❌ Выберите карточки из списка.", ephemeral=True)
            return
        if user.bot:
            await inter.response.send_message("❌ С ботами меняться нельзя.", ephemeral=True)
            return
        error = trade_mod.validate_offer(inter.author.id, user.id, give_id, want_id, coins)
        if error:
            await inter.response.send_message(error, ephemeral=True)
            return
        view = trade_mod.TradeView(inter.author, user, give_id, want_id, coins)
        await inter.response.send_message(user.mention, embed=view.embed(), view=view)
        view.message = await inter.original_response()

    # ---------- Аукціон (слеш) ----------
    @cards.sub_command_group(name="auction", description="Аукцион редких карточек")
    async def auction_group(self, inter: disnake.ApplicationCommandInteraction):
        pass

    @auction_group.sub_command(name="list", description="Активные лоты")
    async def auction_list(self, inter: disnake.ApplicationCommandInteraction):
        await inter.response.defer()
        embed, file = await auction_ui.list_reply(auction.active_lots())
        await inter.edit_original_response(embed=embed, **({"file": file} if file else {}))

    @auction_group.sub_command(name="create", description="Выставить карточку на аукцион")
    async def auction_create(
        self,
        inter: disnake.ApplicationCommandInteraction,
        card: str = commands.Param(description="Ваша карточка", autocomplete=_card_autocomplete),
        start_price: int = commands.Param(ge=1, description="Стартовая цена"),
        buyout: int = commands.Param(default=0, ge=0, description="Цена мгновенного выкупа (необязательно)"),
    ):
        hero_id = _resolve_card(card)
        if hero_id is None:
            await inter.response.send_message("❌ Карточка не найдена. Выберите её из списка.", ephemeral=True)
            return
        text, lot = auction.create_lot(inter.author.id, inter.author.display_name, hero_id, start_price, buyout,
                                       inter.channel_id)
        if lot is None:
            await inter.response.send_message(text, ephemeral=True)
            return
        await inter.response.defer()
        await auction_ui.post_lot(inter, lot, slash=True)

    @auction_group.sub_command(name="bid", description="Сделать ставку на лот")
    async def auction_bid(
        self,
        inter: disnake.ApplicationCommandInteraction,
        lot: int = commands.Param(ge=1, description="Номер лота"),
        amount: int = commands.Param(ge=1, description="Ставка"),
    ):
        text = auction.place_bid(lot, inter.author.id, inter.author.display_name, amount)
        await inter.response.send_message(text, ephemeral=text.startswith(("❌", "ℹ️")))
        await self._sync_lot(lot, text)

    @auction_group.sub_command(name="buyout", description="Выкупить лот по цене выкупа")
    async def auction_buyout(
        self, inter: disnake.ApplicationCommandInteraction, lot: int = commands.Param(ge=1, description="Номер лота"),
    ):
        before = auction.get_lot(lot)
        text = auction.place_bid(lot, inter.author.id, inter.author.display_name, buyout=True)
        await inter.response.send_message(text, ephemeral=text.startswith("❌"))
        await self._sync_lot(lot, text, before)

    @auction_group.sub_command(name="cancel", description="Снять свой лот (если нет ставок)")
    async def auction_cancel(
        self, inter: disnake.ApplicationCommandInteraction, lot: int = commands.Param(ge=1, description="Номер лота"),
    ):
        before = auction.get_lot(lot)
        text = auction.cancel_lot(lot, inter.author.id)
        await inter.response.send_message(text, ephemeral=text.startswith("❌"))
        if before and not text.startswith("❌"):
            await auction_ui.refresh_lot_message(self.bot, before, closed_text="Лот снят продавцом.")

    async def _sync_lot(self, lot_id: int, text: str, before: dict | None = None) -> None:
        """Після ставки або викупу оновлює повідомлення лота (закрите, якщо лот уже зник зі сховища)."""
        current = auction.get_lot(lot_id)
        if current is not None:
            await auction_ui.refresh_lot_message(self.bot, current)
        elif before is not None and not text.startswith("❌"):
            await auction_ui.announce_result(self.bot, before, text)

    # ---------- Кнопки й модалка лота (працюють і після перезапуску бота) ----------
    @commands.Cog.listener()
    async def on_button_click(self, inter: disnake.MessageInteraction):
        cid = inter.component.custom_id or ""
        if cid.startswith(auction_ui.BID_ID):
            lot = auction.get_lot(int(cid.removeprefix(auction_ui.BID_ID)))
            if lot is None:
                await inter.response.send_message("❌ Лот уже закрыт.", ephemeral=True)
                return
            await inter.response.send_modal(
                title=f"Ставка на лот #{lot['id']}", custom_id=f"{auction_ui.BID_ID}{lot['id']}",
                components=[disnake.ui.TextInput(label="Ваша ставка (монет)", custom_id="amount", style=disnake.TextInputStyle.short,
                                                 value=str(auction.min_next_bid(lot)), max_length=9)],
            )
        elif cid.startswith(auction_ui.BUY_ID):
            lot = auction.get_lot(int(cid.removeprefix(auction_ui.BUY_ID)))
            if lot is None or not lot["buyout"]:
                await inter.response.send_message("❌ Лот закрыт или без выкупа.", ephemeral=True)
                return
            confirm = disnake.ui.Button(label=f"Подтвердить выкуп за {lot['buyout']}", style=disnake.ButtonStyle.danger,
                                        custom_id=f"{auction_ui.BUYOK_ID}{lot['id']}")
            await inter.response.send_message(f"Выкупить лот #{lot['id']} за {fmt_money(lot['buyout'])}?",
                                              components=[confirm], ephemeral=True)
        elif cid.startswith(auction_ui.BUYOK_ID):
            lot_id = int(cid.removeprefix(auction_ui.BUYOK_ID))
            before = auction.get_lot(lot_id)
            text = auction.place_bid(lot_id, inter.author.id, inter.author.display_name, buyout=True)
            await inter.response.edit_message(content=text, components=[])
            await self._sync_lot(lot_id, text, before)

    @commands.Cog.listener()
    async def on_modal_submit(self, inter: disnake.ModalInteraction):
        if not inter.custom_id.startswith(auction_ui.BID_ID):
            return
        lot_id = int(inter.custom_id.removeprefix(auction_ui.BID_ID))
        raw = inter.text_values.get("amount", "").replace(" ", "")
        if not raw.isdigit():
            await inter.response.send_message("❌ Введите число.", ephemeral=True)
            return
        text = auction.place_bid(lot_id, inter.author.id, inter.author.display_name, int(raw))
        await inter.response.send_message(text, ephemeral=True)
        await self._sync_lot(lot_id, text)

    # ---------- Префіксні команди ----------
    @commands.group(name="cards", aliases=["card", "pack"], invoke_without_command=True)
    async def cards_prefix(self, ctx: commands.Context):
        """Довідка по картках: !cards"""
        await ctx.send(embed=build_info_embed(ctx.author.id))

    @cards_prefix.command(name="help", aliases=["h"])
    async def help_prefix(self, ctx: commands.Context):
        """Подробная справка по карточкам: !cards help"""
        await ctx.send(embed=build_section_embed("cards", ctx.author))

    @cards_prefix.command(name="open")
    async def open_prefix(self, ctx: commands.Context, pack: str = "standard"):
        """Купити й відкрити пак: !cards open [premium]"""
        async with ctx.typing():
            reply = await open_pack(ctx.author, pack.lower() in ("premium", "prem", "p"))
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
        embed, file = await auction_ui.list_reply(auction.active_lots())
        await ctx.send(embed=embed, **({"file": file} if file else {}))

    @auction_prefix.command(name="create")
    async def auction_create_prefix(self, ctx: commands.Context, start_price: int, buyout: int, *, hero: str):
        """Виставити картку: !cards auction create <старт> <викуп або 0> <герой> (зручніше через /cards auction create)"""
        found, _ = find_hero(hero)
        if not found:
            await ctx.send("❌ Герой не найден.")
            return
        text, lot = auction.create_lot(ctx.author.id, ctx.author.display_name, found["heroId"], start_price, buyout,
                                       ctx.channel.id)
        if lot is None:
            await ctx.send(text)
            return
        await auction_ui.post_lot(ctx, lot, slash=False)

    @auction_prefix.command(name="bid")
    async def auction_bid_prefix(self, ctx: commands.Context, lot: int, amount: int):
        """Ставка: !cards auction bid <лот> <сума>"""
        text = auction.place_bid(lot, ctx.author.id, ctx.author.display_name, amount)
        await ctx.send(text)
        await self._sync_lot(lot, text)

    @auction_prefix.command(name="buyout")
    async def auction_buyout_prefix(self, ctx: commands.Context, lot: int):
        """Викуп: !cards auction buyout <лот>"""
        before = auction.get_lot(lot)
        text = auction.place_bid(lot, ctx.author.id, ctx.author.display_name, buyout=True)
        await ctx.send(text)
        await self._sync_lot(lot, text, before)

    @auction_prefix.command(name="cancel")
    async def auction_cancel_prefix(self, ctx: commands.Context, lot: int):
        """Зняти лот: !cards auction cancel <лот>"""
        before = auction.get_lot(lot)
        text = auction.cancel_lot(lot, ctx.author.id)
        await ctx.send(text)
        if before and not text.startswith("❌"):
            await auction_ui.refresh_lot_message(self.bot, before, closed_text="Лот снят продавцом.")

    @cards_prefix.command(name="buy")
    async def buy_prefix(self, ctx: commands.Context, quantity: int, pack: str = "standard"):
        """Купити паки в запас: !cards buy <кількість> [premium]"""
        await ctx.send(buy_packs(ctx.author, "premium" if pack.lower().startswith("prem") else "standard", quantity))

    @cards_prefix.command(name="profile")
    async def profile_prefix(self, ctx: commands.Context):
        """Профіль колекціонера: !cards profile"""
        await ctx.send(embed=build_profile_embed(ctx.author))

    @cards_prefix.command(name="top")
    async def top_prefix(self, ctx: commands.Context):
        """Рейтинг колекціонерів: !cards top"""
        await ctx.send(embed=build_top_embed(ctx.author.id))

    @cards_prefix.command(name="craft")
    async def craft_prefix(self, ctx: commands.Context, rarity: str):
        """Крафт: !cards craft <common|rare|epic>"""
        if rarity.lower() not in CARD_CRAFT_COST:
            await ctx.send("❌ Укажите редкость: " + ", ".join(CARD_CRAFT_COST))
            return
        async with ctx.typing():
            reply = await craft(ctx.author, rarity.lower())
        await _send(ctx, reply, slash=False)

    @cards_prefix.command(name="sell")
    async def sell_prefix(self, ctx: commands.Context):
        """Продати дублікати: !cards sell"""
        await _sell(ctx, ctx.author, None, slash=False)


def setup(bot: commands.Bot):
    bot.add_cog(CardsCog(bot))
