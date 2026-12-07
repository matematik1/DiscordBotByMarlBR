"""Логіка карток: відкриття паків, щоденний пак, колекція, продаж дублікатів, embed-и."""
import asyncio
import os
from dataclasses import dataclass

import disnake
from PIL import Image, ImageSequence

from utils.config import (
    CARD_ANIMATION_DIR, CARD_ANIMATION_MAX_MB, CARD_ANIMATION_VIDEO_SECONDS, CARD_DAILY_COUNT,
    CARD_PACK_PRICE, CARD_PACK_SIZE, CARD_RARITY_WEIGHTS, CARD_SELL_PRICES,
)
from utils.economy.currency import fmt_money, fmt_plain
from utils.economy.helpers import final_price, get_balance, price_text
from utils.event.dle.storage import current_date
from utils.storage import add_user_money, try_spend_money
from . import storage
from .data import (
    ATTRIBUTE_RU, CARDS, CARDS_BY_RARITY, RARITIES, RARITY_COLOR, RARITY_EMOJI, RARITY_RU,
    Card, rarity_rank, roll_card,
)
from .render import card_png, pack_png, render_open_gif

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
    embed = disnake.Embed(title=title, description="Вы получили:\n" + "\n".join(lines), color=disnake.Color.from_rgb(*RARITY_COLOR[best.rarity]))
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
# Discord не грає свої анімації, тому показуємо GIF (пак відкривається, картки перевертаються),
# а коли він програє, редагуємо те саме повідомлення на результат з картинкою та кнопками.
FRAME_PAUSE = 0.6   # запас після GIF, щоб він встиг доіграти на клієнті


_VIDEO_EXT = (".mp4", ".webm", ".mov")


def find_custom_animation(rarity: str) -> tuple[str, float, bool] | None:
    """Шукає готову анімацію для рідкості: (шлях, тривалість у секундах, це_відео).

    Порядок: <рідкість>.*, потім default.*; GIF мають пріоритет над відео. Файли більші за
    CARD_ANIMATION_MAX_MB пропускаються (Discord їх не прийме).
    """
    for name in (rarity, "default"):
        for ext in (".gif", *_VIDEO_EXT):
            path = os.path.join(CARD_ANIMATION_DIR, name + ext)
            if not os.path.isfile(path):
                continue
            if os.path.getsize(path) > CARD_ANIMATION_MAX_MB * 1024 * 1024:
                print(f"[Cards] {path} більший за {CARD_ANIMATION_MAX_MB} МБ, пропускаю")
                continue
            if ext in _VIDEO_EXT:
                return path, float(CARD_ANIMATION_VIDEO_SECONDS), True
            try:
                with Image.open(path) as gif:
                    ms = sum(gif.info.get("duration", 100) for _ in ImageSequence.Iterator(gif))
                return path, min(max(ms / 1000, 1.0), 15.0), False
            except OSError:
                print(f"[Cards] {path} не вдалося прочитати, пропускаю")
    return None


async def play_open_animation(edit, reply: CardReply, view: disnake.ui.View | None = None):
    """Анімація через edit(**kwargs): спочатку GIF, потім результат (embed, картинка карток, кнопки).

    Повертає повідомлення з останнього редагування.
    """
    best = max(reply.cards, key=lambda c: rarity_rank(c.rarity))
    color = disnake.Color.from_rgb(*RARITY_COLOR[best.rarity])
    try:
        custom = find_custom_animation(best.rarity)
        if custom and custom[2]:
            # Відео Discord грає лише як вкладення повідомлення, не всередині embed
            path, duration, _ = custom
            await edit(content="⏳ Открываем пак...", embed=None,
                       file=disnake.File(path, filename="open" + os.path.splitext(path)[1]))
        else:
            if custom:
                path, duration, _ = custom
                source, filename = path, "open.gif"
            else:
                source, duration = await asyncio.to_thread(render_open_gif, reply.cards)
                filename = "open.gif"
            intro = disnake.Embed(title="⏳ Открываем пак...", color=color)
            intro.set_image(url="attachment://" + filename)
            await edit(content=None, embed=intro, file=disnake.File(source, filename=filename))
        await asyncio.sleep(duration + FRAME_PAUSE)
    except disnake.HTTPException:
        pass  # анімація не вдалась (ліміти, видалене повідомлення): просто покажемо результат
    return await edit(content=None, embed=reply.embed, file=reply.file, attachments=[], view=view or disnake.utils.MISSING)


async def open_pack(member: disnake.Member) -> CardReply:
    """Купує й відкриває пак за монети (з урахуванням знижки верифікованих)."""
    price = final_price(member.id, CARD_PACK_PRICE)
    if not try_spend_money(member.id, price, member.display_name):
        return _error(f"❌ Не хватает монет. Пак стоит {fmt_money(price)}, у вас {fmt_money(get_balance(member.id))}.")
    try:
        return await _grant(member.id, CARD_PACK_SIZE, "Результаты открытия пака")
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
    return await _grant(member.id, CARD_DAILY_COUNT, "Результаты: ежедневная карточка")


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


def duplicates_value(user_id: int, rarities: set[str] | None = None, hero_ids: set[int] | None = None) -> tuple[int, int]:
    """(скільки зайвих копій, за скільки монет їх можна продати)."""
    total = coins = 0
    for hero_id, count in storage.get_collection(user_id).items():
        card = CARDS[hero_id]
        if count > 1 and (not rarities or card.rarity in rarities) and (hero_ids is None or hero_id in hero_ids):
            total += count - 1
            coins += (count - 1) * CARD_SELL_PRICES[card.rarity]
    return total, coins


def sell_all_duplicates(member: disnake.Member, rarities: set[str] | None = None,
                        hero_ids: set[int] | None = None) -> tuple[int, int]:
    """Продає дублікати (лишає по одній копії). Повертає (скільки копій, скільки монет отримано)."""
    sold = storage.sell_duplicates(member.id, rarities, hero_ids)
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
