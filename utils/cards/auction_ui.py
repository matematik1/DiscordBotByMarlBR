"""Інтерфейс аукціону: embed лота з картинкою, кнопки «Ставка»/«Выкуп», оголошення результату."""
import asyncio

import disnake

from utils.config import AUCTION_COMMISSION_PERCENT, AUCTION_MIN_RARITY
from utils.economy.currency import fmt_money
from . import auction, storage
from .data import CARDS, RARITIES, RARITY_COLOR, RARITY_EMOJI, RARITY_RU, rarity_rank
from .render import card_png, render_lots_board

BID_ID, BUY_ID, BUYOK_ID = "auction:bid:", "auction:buy:", "auction:buyok:"


def lot_embed(lot: dict, closed_text: str | None = None) -> disnake.Embed:
    """Embed лота: велика картка, ціни, поточна ставка, час закінчення, продавець."""
    card = CARDS[lot["hero_id"]]
    embed = disnake.Embed(
        title=f"🔨 Лот #{lot['id']}: {card.name}",
        description=f"{RARITY_EMOJI[card.rarity]} {RARITY_RU[card.rarity]} карточка",
        color=disnake.Color.from_rgb(*RARITY_COLOR[card.rarity]),
    )
    embed.add_field(name="Стартовая цена", value=fmt_money(lot["start_price"]))
    embed.add_field(name="Выкуп", value=fmt_money(lot["buyout"]) if lot["buyout"] else "—")
    bid = f"{fmt_money(lot['bid'])}\n<@{lot['bidder_id']}>" if lot["bid"] else "Ставок пока нет"
    embed.add_field(name="Текущая ставка", value=bid)
    ends = int(lot["ends"])
    embed.add_field(name="Закончится", value=f"<t:{ends}:f>\n(<t:{ends}:R>)")
    embed.add_field(name="Продавец", value=f"<@{lot['seller_id']}>")
    embed.add_field(name="Следующая ставка от", value=fmt_money(auction.min_next_bid(lot)))
    embed.set_image(url="attachment://lot.png")
    embed.set_footer(text=f"Комиссия аукциона {AUCTION_COMMISSION_PERCENT}%")
    if closed_text:
        embed.title += " (закрыт)"
        embed.description += f"\n\n{closed_text}"
        embed.color = disnake.Color.dark_grey()
    return embed


def lot_components(lot_id: int) -> list:
    return [
        disnake.ui.Button(label="Ставка", emoji="💰", style=disnake.ButtonStyle.success, custom_id=f"{BID_ID}{lot_id}"),
        disnake.ui.Button(label="Выкуп", emoji="⚡", style=disnake.ButtonStyle.primary, custom_id=f"{BUY_ID}{lot_id}"),
    ]


async def lot_file(lot: dict) -> disnake.File:
    image = await asyncio.to_thread(card_png, CARDS[lot["hero_id"]])
    return disnake.File(image, filename="lot.png")


async def refresh_lot_message(bot: disnake.Client, lot: dict, closed_text: str | None = None) -> None:
    """Оновлює повідомлення лота після ставки або закриття (помилки ігноруємо)."""
    if not lot or not lot.get("message_id"):
        return
    channel = bot.get_channel(lot["channel_id"])
    if channel is None:
        return
    try:
        message = await channel.fetch_message(lot["message_id"])
        await message.edit(embed=lot_embed(lot, closed_text), components=[] if closed_text else lot_components(lot["id"]))
    except (disnake.NotFound, disnake.Forbidden, disnake.HTTPException):
        pass


async def post_lot(inter: disnake.ApplicationCommandInteraction | disnake.abc.Messageable, lot: dict, slash: bool):
    """Публікує повідомлення лота з картинкою та кнопками й запамʼятовує його id."""
    file = await lot_file(lot)
    kwargs = {"embed": lot_embed(lot), "file": file, "components": lot_components(lot["id"])}
    if slash:
        await inter.followup.send(**kwargs)
        message = await inter.original_response()
    else:
        message = await inter.send(**kwargs)
    auction.set_lot_message(lot["id"], message.id)


def auction_list_embed(lots: list[dict]) -> tuple[disnake.Embed, disnake.File | None]:
    """Список лотів: сітка картинок із цінами та короткі рядки з часом закінчення."""
    embed = disnake.Embed(title="🔨 Аукцион карточек", color=disnake.Color.orange())
    if not lots:
        embed.description = "Активных лотов нет. Выставить карточку: `/cards auction create`."
        return embed, None
    shown = lots[:8]
    lines = []
    for lot in shown:
        card = CARDS[lot["hero_id"]]
        price = f"ставка **{fmt_money(lot['bid'])}**" if lot["bid"] else f"старт **{fmt_money(lot['start_price'])}**"
        buyout = f" · выкуп {fmt_money(lot['buyout'])}" if lot["buyout"] else ""
        lines.append(f"`#{lot['id']}` {RARITY_EMOJI[card.rarity]} **{card.name}** · {price}{buyout}\n"
                     f"　до <t:{int(lot['ends'])}:f> (<t:{int(lot['ends'])}:R>) · <@{lot['seller_id']}>")
    embed.description = "\n".join(lines) + "\n\nСтавка: `/cards auction bid`, выкуп: `/cards auction buyout` или кнопки под лотом."
    embed.set_image(url="attachment://lots.png")
    if len(lots) > len(shown):
        embed.set_footer(text=f"Показаны ближайшие {len(shown)} из {len(lots)}")
    return embed, shown


async def list_reply(lots: list[dict]) -> tuple[disnake.Embed, disnake.File | None]:
    embed, shown = auction_list_embed(lots)
    if not shown:
        return embed, None
    image = await asyncio.to_thread(render_lots_board, shown)
    return embed, disnake.File(image, filename="lots.png")


async def announce_result(bot: disnake.Client, lot: dict, text: str) -> None:
    """Закриває повідомлення лота та публікує результат із картинкою картки."""
    await refresh_lot_message(bot, lot, closed_text=text)
    channel = bot.get_channel(lot["channel_id"])
    if channel is None:
        return
    card = CARDS[lot["hero_id"]]
    embed = disnake.Embed(title=f"🏁 Лот #{lot['id']}: {card.name}", description=text,
                          color=disnake.Color.from_rgb(*RARITY_COLOR[card.rarity]))
    embed.set_thumbnail(url="attachment://lot.png")
    try:
        await channel.send(embed=embed, file=await lot_file(lot))
    except (disnake.Forbidden, disnake.HTTPException):
        pass


def owned_tradable(user_id: int, query: str) -> dict[str, str]:
    """Варіанти для автодоповнення: власні картки рідкості AUCTION_MIN_RARITY і вище. {підпис: id героя}."""
    owned = storage.get_collection(user_id)
    cards = sorted((CARDS[h] for h in owned if rarity_rank(CARDS[h].rarity) >= rarity_rank(AUCTION_MIN_RARITY)),
                   key=lambda c: (-rarity_rank(c.rarity), c.name))
    query = query.lower()
    return {
        f"{RARITY_EMOJI[c.rarity]} {c.name} ({RARITY_RU[c.rarity]})" + (f" x{owned[c.hero_id]}" if owned[c.hero_id] > 1 else ""): str(c.hero_id)
        for c in cards if query in c.name.lower()
    }
