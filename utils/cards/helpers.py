"""Логіка карток: відкриття паків, щоденний пак, колекція, продаж дублікатів, embed-и."""
import asyncio
from dataclasses import dataclass

import disnake

from utils.config import CARD_DAILY_COUNT, CARD_PACK_PRICE, CARD_PACK_SIZE, CARD_RARITY_WEIGHTS, CARD_SELL_PRICES
from utils.economy.currency import fmt_money, fmt_plain
from utils.economy.helpers import final_price, get_balance, price_text
from utils.event.dle.storage import current_date
from utils.storage import add_user_money, try_spend_money
from . import storage
from .data import (
    ATTRIBUTE_RU, CARDS, CARDS_BY_RARITY, RARITIES, RARITY_COLOR, RARITY_EMOJI, RARITY_RU,
    Card, rarity_rank, roll_card,
)
from .render import card_png, pack_png

PAGE_SIZE = 12


@dataclass
class CardReply:
    """Готова відповідь команди: або текст помилки, або embed з картинкою."""
    text: str | None = None
    embed: disnake.Embed | None = None
    file: disnake.File | None = None
    ephemeral: bool = False
    cards: list | None = None        # картки паку (для анімації відкриття)
    lines: list | None = None        # рядки опису карток у порядку паку


def _error(text: str) -> CardReply:
    return CardReply(text=text, ephemeral=True)


def _sorted_cards(ids) -> list[Card]:
    """Картки від найрідкісніших до найпростіших, за назвою в межах рідкості."""
    return sorted((CARDS[i] for i in ids), key=lambda c: (-rarity_rank(c.rarity), c.name))


def _pack_embed(title: str, cards: list[Card], is_new: dict[int, bool], user_id: int) -> tuple[disnake.Embed, list[str]]:
    lines = []
    for card in cards:
        mark = "🆕 новая" if is_new.get(card.hero_id) else "дубликат"
        lines.append(f"{RARITY_EMOJI[card.rarity]} **{card.name}** · {RARITY_RU[card.rarity]} ({mark})")
        is_new[card.hero_id] = False  # повторна картка в тому ж паці вже дубль
    best = max(cards, key=lambda c: rarity_rank(c.rarity))
    embed = disnake.Embed(title=title, description="\n".join(lines), color=disnake.Color.from_rgb(*RARITY_COLOR[best.rarity]))
    embed.set_image(url="attachment://pack.png")
    embed.set_footer(text=f"Коллекция: {len(storage.get_collection(user_id))}/{len(CARDS)} · Баланс: {fmt_plain(get_balance(user_id))}")
    return embed, lines


async def _grant(user_id: int, count: int, title: str) -> CardReply:
    """Розігрує картки, додає в колекцію й малює зображення (Pillow в окремому потоці)."""
    cards = [roll_card() for _ in range(count)]
    is_new = storage.add_cards(user_id, [c.hero_id for c in cards])
    image = await asyncio.to_thread(pack_png, cards)
    embed, lines = _pack_embed(title, cards, is_new, user_id)
    return CardReply(embed=embed, file=disnake.File(image, filename="pack.png"), cards=cards, lines=lines)


# ---------- Анімація відкриття ----------
# Discord не грає свої анімації, тому "анімація" це послідовні редагування одного повідомлення.
# Пауза між редагуваннями ≥ 1 с, щоб не впиратися в ліміти Discord на редагування.
FRAME_DELAY = 1.1


def _frame(title: str, text: str, color: disnake.Color) -> disnake.Embed:
    return disnake.Embed(title=title, description=text, color=color)


async def play_open_animation(edit, reply: CardReply, title: str) -> None:
    """Анімація паку через edit(**kwargs): запечатаний пак, струс, спалах, розкриття карток по черзі.

    Для легендарних і міфічних карток спалах довший, з особливим текстом.
    Фінальне редагування додає картинку з усіма картками.
    """
    cards, lines = reply.cards, reply.lines
    best = max(cards, key=lambda c: rarity_rank(c.rarity))
    color = disnake.Color.from_rgb(*RARITY_COLOR[best.rarity])
    frames: list[disnake.Embed] = [
        _frame(title, "📦 Запечатанный пак...", disnake.Color.dark_grey()),
        _frame(title, "📦 〰️ Пак трясётся...", disnake.Color.dark_grey()),
        _frame(title, "📦💫 〰️〰️ Что-то происходит!", disnake.Color.light_grey()),
    ]
    if best.rarity == "mythic":
        frames += [
            _frame(title, "🌌 Небо темнеет...", disnake.Color.dark_red()),
            _frame(title, "🔴🔴🔴 **МИФИЧЕСКАЯ КАРТОЧКА!!!** 🔴🔴🔴", color),
        ]
    elif best.rarity == "legendary":
        frames += [_frame(title, "🟡✨ **ЛЕГЕНДАРНАЯ КАРТОЧКА!** ✨🟡", color)]
    else:
        frames += [_frame(title, f"{RARITY_EMOJI[best.rarity]} Вспышка! Лучшая находка: **{RARITY_RU[best.rarity]}**", color)]

    # Розкриваємо від простіших до найкращої (інтрига), але рядки лишаються в порядку паку
    order = sorted(range(len(cards)), key=lambda i: rarity_rank(cards[i].rarity))
    shown: set[int] = set()
    for i in order:
        shown.add(i)
        text = "\n".join(lines[j] if j in shown else "❔ ???" for j in range(len(cards)))
        frames.append(_frame(title, text, color))

    try:
        for frame in frames:
            await edit(embed=frame)
            await asyncio.sleep(FRAME_DELAY)
    except disnake.HTTPException:
        pass  # якщо анімація зламалась (ліміти, видалене повідомлення), просто покажемо результат
    await edit(embed=reply.embed, file=reply.file)


async def open_pack(member: disnake.Member) -> CardReply:
    """Купує й відкриває пак за монети (з урахуванням знижки верифікованих)."""
    price = final_price(member.id, CARD_PACK_PRICE)
    if not try_spend_money(member.id, price, member.display_name):
        return _error(f"❌ Не хватает монет. Пак стоит {fmt_money(price)}, у вас {fmt_money(get_balance(member.id))}.")
    try:
        return await _grant(member.id, CARD_PACK_SIZE, f"🎁 {member.display_name} открывает пак")
    except Exception:
        # Якщо щось зламалося до видачі карток, повертаємо гроші
        add_user_money(member.id, price, member.display_name)
        raise


async def open_daily(member: disnake.Member) -> CardReply:
    """Безкоштовний щоденний пак (раз на добу за київським часом)."""
    today = current_date()
    if storage.get_last_daily(member.id) == today:
        return _error("⏳ Бесплатная карточка уже получена сегодня. Приходите завтра!")
    storage.set_last_daily(member.id, today)
    return await _grant(member.id, CARD_DAILY_COUNT, f"🎁 {member.display_name}: ежедневная карточка")


def build_collection_embed(member: disnake.Member, page: int = 0) -> tuple[disnake.Embed, int]:
    """Сторінка колекції. Повертає (embed, кількість сторінок)."""
    owned = storage.get_collection(member.id)
    cards = _sorted_cards(owned)
    pages = max(1, -(-len(cards) // PAGE_SIZE))
    page = min(max(page, 0), pages - 1)

    progress = "  ".join(
        f"{RARITY_EMOJI[r]} {sum(1 for c in CARDS_BY_RARITY[r] if c.hero_id in owned)}/{len(CARDS_BY_RARITY[r])}"
        for r in RARITIES
    )
    embed = disnake.Embed(
        title=f"🃏 Коллекция: {member.display_name}",
        description=f"Собрано **{len(owned)}/{len(CARDS)}**\n{progress}",
        color=disnake.Color.blurple(),
    )
    chunk = cards[page * PAGE_SIZE:(page + 1) * PAGE_SIZE]
    if chunk:
        embed.add_field(
            name="Карточки",
            value="\n".join(
                f"{RARITY_EMOJI[c.rarity]} {c.name}" + (f" ×{owned[c.hero_id]}" if owned[c.hero_id] > 1 else "")
                for c in chunk
            ),
            inline=False,
        )
    else:
        embed.add_field(name="Пусто", value="Откройте первый пак: `/cards open` или `/cards daily`.", inline=False)
    embed.set_thumbnail(url=member.display_avatar.url)
    embed.set_footer(text=f"Страница {page + 1}/{pages}")
    return embed, pages


async def show_card(member: disnake.Member, query: str) -> CardReply:
    """Показує одну картку з колекції за назвою героя (приймає скорочення, як DLE)."""
    from utils.event.dle.game import find_hero  # імпорт тут, щоб не тягнути DLE при завантаженні модуля

    hero, suggestions = find_hero(query)
    if hero is None:
        hint = f" Похожие: {', '.join(suggestions)}." if suggestions else ""
        return _error(f"❌ Герой не найден.{hint}")
    card = CARDS.get(hero["heroId"])
    count = storage.get_collection(member.id).get(hero["heroId"], 0)
    if card is None or count == 0:
        return _error(f"❌ У вас нет карточки **{hero['championName']}**.")
    image = await asyncio.to_thread(card_png, card, count)
    embed = disnake.Embed(
        title=f"{RARITY_EMOJI[card.rarity]} {card.name}",
        description=f"{RARITY_RU[card.rarity]} · {ATTRIBUTE_RU.get(card.attribute, card.attribute)}\nКопий: **{count}**",
        color=disnake.Color.from_rgb(*RARITY_COLOR[card.rarity]),
    )
    embed.set_image(url="attachment://card.png")
    return CardReply(embed=embed, file=disnake.File(image, filename="card.png"))


def duplicates_value(user_id: int, rarities: set[str] | None = None) -> tuple[int, int]:
    """(скільки зайвих копій, за скільки монет їх можна продати)."""
    total = coins = 0
    for hero_id, count in storage.get_collection(user_id).items():
        card = CARDS[hero_id]
        if count > 1 and (not rarities or card.rarity in rarities):
            total += count - 1
            coins += (count - 1) * CARD_SELL_PRICES[card.rarity]
    return total, coins


def sell_all_duplicates(member: disnake.Member, rarities: set[str] | None = None) -> tuple[int, int]:
    """Продає дублікати (лишає по одній копії). Повертає (скільки копій, скільки монет отримано)."""
    sold = storage.sell_duplicates(member.id, rarities)
    copies = sum(sold.values())
    coins = sum(n * CARD_SELL_PRICES[CARDS[h].rarity] for h, n in sold.items())
    if coins:
        add_user_money(member.id, coins, member.display_name)
    return copies, coins


def build_info_embed(user_id: int) -> disnake.Embed:
    """Довідка: ціна паку, шанси рідкостей і ціни продажу."""
    chances = "\n".join(
        f"{RARITY_EMOJI[r]} {RARITY_RU[r]}: **{CARD_RARITY_WEIGHTS[r]}%** · героев {len(CARDS_BY_RARITY[r])} · "
        f"продажа дубликата {fmt_money(CARD_SELL_PRICES[r])}"
        for r in RARITIES
    )
    return disnake.Embed(
        title="🃏 Карточки героев Dota",
        description=(
            f"Пак: **{CARD_PACK_SIZE}** карточки за {price_text(user_id, CARD_PACK_PRICE)}.\n"
            f"Раз в сутки бесплатно {CARD_DAILY_COUNT} карточка.\n\n{chances}\n\n"
            "`/cards open` · `/cards daily` · `/cards collection` · `/cards view` · `/cards sell`"
        ),
        color=disnake.Color.gold(),
    )
