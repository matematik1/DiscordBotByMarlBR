"""Логіка карток: відкриття паків, щоденний пак, колекція, продаж дублікатів, embed-и."""
import asyncio
import os
import random
from dataclasses import dataclass

import disnake
from PIL import Image, ImageSequence

from utils.config import (
    CARD_FOIL_CRAFT_CHANCE, CARD_FOIL_CRAFT_SAME_CHANCE, CARD_FOIL_SELL_HIGH_FROM, CARD_FOIL_SELL_MULT_HIGH,
    CARD_FOIL_SELL_MULT_LOW, CARD_BULK_MAX_DISCOUNT, CARD_BULK_MAX_QTY, CARD_BULK_STEP, CARD_CRAFT_COST, CARD_FEATURED_CHANCE, CARD_FOIL_CHANCE, CARD_PREMIUM_MIN_RARITY, CARD_PITY, CARD_PREMIUM_PRICE, CARD_FOIL_SCORE_BONUS, CARD_SCORE, CARD_STREAK_REWARDS, CARD_RANK_DAILY_BONUS, CARD_RANK_DAILY_MIN_TIER, DOTA_RANK_ID,
    CARD_ANIMATION_BY_RARITY, CARD_ANIMATION_DIR, CARD_HOLO_DIR, CARD_HOLO_ENABLED, CARD_PREMIUM_DIR, CARD_PREMIUM_HOLO_DIR, CARD_ANIMATION_EMBED_COLOR, CARD_ANIMATION_MAX_MB, CARD_ANIMATION_VIDEO_SECONDS, CARD_DAILY_COUNT,
    CARD_PACK_PRICE, CARD_PACK_SIZE, CARD_RARITY_WEIGHTS, CARD_SELL_PRICES,
)
from utils.economy.currency import fmt_money, fmt_plain
from utils.economy.helpers import final_price, get_balance, price_text
from utils.event.dle.storage import current_date
from utils.storage import add_user_money, try_spend_money
from . import storage
from .rewards import advance_streak, check_collection_rewards, describe_reward, next_streak_reward
from utils.profile.stats import record_pack_opened
from .rolls import active_event, featured_hero, roll_pack
from .data import (
    ATTRIBUTE_RU, CARDS, CARDS_BY_RARITY, RARITIES, RARITY_COLOR, RARITY_EMOJI, RARITY_RU,
    Card, rarity_rank,
)
from .render import album_pages, card_png, pack_png, render_album, render_open_gif

@dataclass
class CardReply:
    """Готова відповідь команди: або текст помилки, або embed з картинкою."""
    text: str | None = None
    embed: disnake.Embed | None = None
    file: disnake.File | None = None
    ephemeral: bool = False
    cards: list | None = None        # картки паку (для анімації відкриття)
    lines: list | None = None        # рядки опису карток у порядку паку
    foils: list | None = None        # які картки пака foil
    premium: bool = False            # преміум-пак (для кнопки «Открыть ещё»)


def _error(text: str) -> CardReply:
    return CardReply(text=text, ephemeral=True)


def _sorted_cards(ids) -> list[Card]:
    """Картки від найрідкісніших до найпростіших, за назвою в межах рідкості."""
    return sorted((CARDS[i] for i in ids), key=lambda c: (-rarity_rank(c.rarity), c.name))


def _pack_embed(title: str, cards: list[Card], foils: list[bool], is_new: dict[int, bool], user_id: int,
                bonus: list[str]) -> tuple[disnake.Embed, list[str]]:
    lines = []
    for card, foil in zip(cards, foils):
        mark = "🆕 новая" if is_new.get(card.hero_id) else "дубликат"
        lines.append(f"{RARITY_EMOJI[card.rarity]} **{card.name}** · {RARITY_RU[card.rarity]}"
                     f"{' · ✨ FOIL' if foil else ''} ({mark})")
        is_new[card.hero_id] = False  # повторна картка в тому ж паці вже дубль
    best = max(cards, key=lambda c: rarity_rank(c.rarity))
    embed = disnake.Embed(title=title, description="Вы получили:\n" + "\n".join(lines), color=disnake.Color.from_rgb(*RARITY_COLOR[best.rarity]))
    if bonus:
        embed.add_field(name="🎉 Бонусы", value="\n".join(bonus), inline=False)
    embed.set_image(url="attachment://pack.png")
    packs = storage.get_packs(user_id)
    embed.set_footer(text=f"Коллекция: {len(storage.owned_ids(user_id))}/{len(CARDS)} · Баланс: {fmt_plain(get_balance(user_id))}"
                          f" · Паков осталось: {packs['standard']} обычных, {packs['premium']} премиум")
    return embed, lines


async def _grant(member: disnake.Member, rolls: list[tuple[Card, bool]], title: str, bonus: list[str] | None = None) -> CardReply:
    """Додає картки в колекцію, перевіряє бонуси колекції й малює зображення (Pillow в окремому потоці)."""
    cards = [c for c, _ in rolls]
    foils = [f for _, f in rolls]
    is_new = storage.add_cards(member.id, [c.hero_id for c in cards], foils)
    bonus = list(bonus or []) + await check_collection_rewards(member)
    image = await asyncio.to_thread(pack_png, cards, 3, foils)
    embed, lines = _pack_embed(title, cards, foils, is_new, member.id, bonus)
    return CardReply(embed=embed, file=disnake.File(image, filename="pack.png"), cards=cards, lines=lines, foils=foils)


# ---------- Анімація відкриття ----------
# Discord не грає свої анімації, тому показуємо GIF (пак відкривається, картки перевертаються),
# а коли він програє, редагуємо те саме повідомлення на результат з картинкою та кнопками.
FRAME_PAUSE = 0.6   # запас після GIF, щоб він встиг доіграти на клієнті


_VIDEO_EXT = (".mp4", ".webm", ".mov")


def find_custom_animation(rarity: str, directory: str | None = None) -> tuple[str, float, bool] | None:
    """Шукає готову анімацію для рідкості: (шлях, тривалість у секундах, це_відео).

    Порядок: <рідкість>.*, потім default.*; GIF мають пріоритет над відео. Файли більші за
    CARD_ANIMATION_MAX_MB пропускаються (Discord їх не прийме).
    """
    for name in ((rarity, "default") if CARD_ANIMATION_BY_RARITY else ("default",)):
        for ext in (".gif", *_VIDEO_EXT):
            path = os.path.join(directory or CARD_ANIMATION_DIR, name + ext)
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
    try:
        custom = None
        foil_cards = [c for c, f in zip(reply.cards, reply.foils or []) if f]
        holo_best = max(foil_cards, key=lambda c: rarity_rank(c.rarity)) if CARD_HOLO_ENABLED and foil_cards else None
        # преміум+голо -> преміум -> голо -> звичайна (рідкість за найкращою карткою, для голо за найкращою голо-карткою)
        if reply.premium and holo_best:
            custom = find_custom_animation(holo_best.rarity, CARD_PREMIUM_HOLO_DIR)
        if not custom and reply.premium:
            custom = find_custom_animation(best.rarity, CARD_PREMIUM_DIR)
        if not custom and holo_best:
            custom = find_custom_animation(holo_best.rarity, CARD_HOLO_DIR)
        custom = custom or find_custom_animation(best.rarity)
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
            intro = disnake.Embed(title="⏳ Открываем пак...", color=disnake.Color.from_rgb(*CARD_ANIMATION_EMBED_COLOR))
            intro.set_image(url="attachment://" + filename)
            await edit(content=None, embed=intro, file=disnake.File(source, filename=filename))
        await asyncio.sleep(duration + FRAME_PAUSE)
    except disnake.HTTPException:
        pass  # анімація не вдалась (ліміти, видалене повідомлення): просто покажемо результат
    return await edit(content=None, embed=reply.embed, file=reply.file, attachments=[], view=view or disnake.utils.MISSING)


def bulk_discount(qty: int) -> int:
    """Знижка в % за кількість паків у покупці: 1% за кожні CARD_BULK_STEP, максимум CARD_BULK_MAX_DISCOUNT."""
    return min(CARD_BULK_MAX_DISCOUNT, qty // CARD_BULK_STEP)


def packs_price(user_id: int, kind: str, qty: int) -> tuple[int, int]:
    """(підсумкова ціна, знижка % за кількість) для покупки паків; знижка верифікованих додається зверху."""
    unit = CARD_PREMIUM_PRICE if kind == "premium" else CARD_PACK_PRICE
    discount = bulk_discount(qty)
    return final_price(user_id, unit * qty * (100 - discount) // 100), discount


def buy_packs(member: disnake.Member, kind: str, qty: int) -> str:
    """Купує паки в інвентар (для магазину та /cards buy). Повертає текст відповіді."""
    if not 1 <= qty <= CARD_BULK_MAX_QTY:
        return f"❌ Количество паков: от 1 до {CARD_BULK_MAX_QTY}."
    price, discount = packs_price(member.id, kind, qty)
    if not try_spend_money(member.id, price, member.display_name):
        return f"❌ Не хватает монет. {qty} шт. стоят {fmt_money(price)}, у вас {fmt_money(get_balance(member.id))}."
    storage.add_packs(member.id, kind, qty)
    name = "премиум-паков" if kind == "premium" else "паков"
    left = storage.get_packs(member.id)[kind]
    return (f"🛒 Куплено {qty} {name} за {fmt_money(price)}" + (f" (скидка {discount}%)" if discount else "")
            + f". В запасе: **{left}**. Открывайте: `/cards open`.")


async def open_pack(member: disnake.Member, premium: bool = False) -> CardReply:
    """Відкриває пак: спочатку з інвентаря (куплені в магазині), інакше купує один за монети."""
    kind = "premium" if premium else "standard"
    paid = 0
    if not storage.use_pack(member.id, kind):
        paid = final_price(member.id, CARD_PREMIUM_PRICE if premium else CARD_PACK_PRICE)
        if not try_spend_money(member.id, paid, member.display_name):
            return _error(f"❌ Нет паков в запасе, а на покупку не хватает монет: пак стоит {fmt_money(paid)}, "
                          f"у вас {fmt_money(get_balance(member.id))}. Паки можно купить в `/shop`.")
    try:
        reply = await _grant(member, roll_pack(member.id, CARD_PACK_SIZE, premium),
                             "Результаты открытия премиум-пака" if premium else "Результаты открытия пака")
        reply.premium = premium
        from utils.quests.core import safe_record  # тижневі квести: пак відкрито
        safe_record(member.id, "pack_open", 1, member.display_name)
        record_pack_opened(member.id)   # лічильник для профілю й досягнень
        return reply
    except Exception:
        # Якщо щось зламалося до видачі карток, повертаємо пак або гроші
        if paid:
            add_user_money(member.id, paid, member.display_name)
        else:
            storage.add_packs(member.id, kind, 1)
        raise


def _rank_bonus(member: disnake.Member) -> int:
    """Додаткові щоденні картки за ранг Dota (роль рангу CARD_RANK_DAILY_MIN_TIER і вище)."""
    role_ids = {r.id for r in getattr(member, "roles", [])}
    return CARD_RANK_DAILY_BONUS if any(
        tier >= CARD_RANK_DAILY_MIN_TIER and rid in role_ids for tier, rid in DOTA_RANK_ID.items()) else 0


async def open_daily(member: disnake.Member) -> CardReply:
    """Безкоштовний щоденний пак (раз на добу за київським часом): стрік, ранг і подія додають картки."""
    today = current_date()
    if storage.get_last_daily(member.id) == today:
        return _error("⏳ Бесплатная карточка уже получена сегодня. Приходите завтра!")
    storage.set_last_daily(member.id, today)
    count = CARD_DAILY_COUNT
    bonus: list[str] = []
    event = active_event()
    if event and event.get("daily_packs"):
        storage.add_packs(member.id, "standard", event["daily_packs"])
        bonus.append(f"🎄 Событие «{event['name']}»: +{event['daily_packs']} пака в запас (`/cards open`)")
    if rank_extra := _rank_bonus(member):
        count += rank_extra
        bonus.append(f"🎖️ Бонус за ранг Dota: +{rank_extra} карточка")
    streak, reward = advance_streak(member.id, today)
    bonus.append(f"🔥 Стрик: {streak} дн.")
    rolls = roll_pack(member.id, count)
    if reward:
        kind, value = reward
        if kind == "coins":
            add_user_money(member.id, value, member.display_name)
        elif kind == "cards":
            rolls += roll_pack(member.id, value)
        elif kind == "premium":
            rolls += roll_pack(member.id, CARD_PACK_SIZE * value, premium=True)
        bonus.append(f"🎁 Награда за стрик: {describe_reward(reward)}")
    return await _grant(member, rolls, "Результаты: ежедневная награда", bonus)


async def build_collection(member: disnake.Member, page: int = 0) -> tuple[disnake.Embed, disnake.File, int]:
    """Сторінка колекції як зображення-альбом. Повертає (embed, файл, кількість сторінок)."""
    owned = storage.get_collection(member.id)
    foils = storage.get_foils(member.id)
    pages = album_pages(len(foils))
    page = min(max(page, 0), pages - 1)
    have = set(owned) | set(foils)
    progress = "  ".join(
        f"{RARITY_EMOJI[r]} {sum(1 for c in CARDS_BY_RARITY[r] if c.hero_id in have)}/{len(CARDS_BY_RARITY[r])}"
        for r in RARITIES
    )
    embed = disnake.Embed(
        title=f"🃏 Коллекция: {member.display_name}",
        description=f"Собрано **{len(have)}/{len(CARDS)}** · ✨ foil: {len(foils)}\n{progress}",
        color=disnake.Color.blurple(),
    )
    image = await asyncio.to_thread(render_album, owned, page, foils)
    embed.set_image(url="attachment://album.png")
    embed.set_thumbnail(url=member.display_avatar.url)
    embed.set_footer(text=f"Страница {page + 1}/{pages} · закрытые карточки ещё не собраны")
    return embed, disnake.File(image, filename="album.png"), pages


async def show_card(member: disnake.Member, query: str) -> CardReply:
    """Показує одну картку з колекції за назвою героя (приймає скорочення, як DLE)."""
    from utils.event.dle.game import find_hero  # імпорт тут, щоб не тягнути DLE при завантаженні модуля

    hero, suggestions = find_hero(query)
    if hero is None:
        hint = f" Похожие: {', '.join(suggestions)}." if suggestions else ""
        return _error(f"❌ Герой не найден.{hint}")
    card = CARDS.get(hero["heroId"])
    count = storage.get_collection(member.id).get(hero["heroId"], 0)
    foil = storage.get_foils(member.id).get(hero["heroId"], 0) > 0
    if card is None or (count == 0 and not foil):
        return _error(f"❌ У вас нет карточки **{hero['championName']}**.")
    image = await asyncio.to_thread(card_png, card, count, foil and count == 0)
    embed = disnake.Embed(
        title=f"{RARITY_EMOJI[card.rarity]} {card.name}",
        description=f"{RARITY_RU[card.rarity]} · {ATTRIBUTE_RU.get(card.attribute, card.attribute)}\nКопий: **{count}**"
                    + (" · ✨ есть FOIL" if foil else ""),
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
            f"Пак: **{CARD_PACK_SIZE}** карточки за {price_text(user_id, CARD_PACK_PRICE)}, "
            f"премиум (минимум «{RARITY_RU[CARD_PREMIUM_MIN_RARITY]}», больше шанс на epic+) за {price_text(user_id, CARD_PREMIUM_PRICE)}.\n"
            f"Раз в сутки бесплатно {CARD_DAILY_COUNT} карточка + бонусы за стрик. Шанс foil: {CARD_FOIL_CHANCE}%.\n\n{chances}\n\n"
            "Все команды и подробности: `/help cards`"
        ),
        color=disnake.Color.gold(),
    )



# ---------- Крафт, рейтинг, профіль ----------
def next_rarity(rarity: str) -> str | None:
    """Наступна рідкість (None для найвищої)."""
    index = RARITIES.index(rarity) + 1
    return RARITIES[index] if index < len(RARITIES) else None


async def craft(member: disnake.Member, rarity: str, hero_id: int | None = None) -> CardReply:
    """Крафт: зайві копії однієї рідкості (різних карток) → випадкова картка наступної рідкості.

    Якщо вказана картка (hero_id), беруться копії лише її, і шанс foil вищий (CARD_FOIL_CRAFT_SAME_CHANCE).
    """
    need, target = CARD_CRAFT_COST.get(rarity), next_rarity(rarity)
    if not need or not target:
        return _error(f"❌ Карточки редкости «{RARITY_RU[rarity]}» нельзя крафтить.")
    if not storage.take_duplicates(member.id, rarity, need, hero_id):
        pool = [(h, n - 1) for h, n in storage.get_collection(member.id).items()
                if CARDS[h].rarity == rarity and n > 1 and (hero_id is None or h == hero_id)]
        return _error(f"❌ Нужно {need} лишних копий"
                      f"{' этой карточки' if hero_id else ''} редкости «{RARITY_RU[rarity]}», у вас {sum(n for _, n in pool)}.")
    card = random.choice(CARDS_BY_RARITY[target])
    chance = CARD_FOIL_CRAFT_SAME_CHANCE if hero_id else CARD_FOIL_CRAFT_CHANCE
    foil = random.random() * 100 < chance
    is_new = storage.add_cards(member.id, [card.hero_id], [foil])
    bonus = await check_collection_rewards(member)
    image = await asyncio.to_thread(card_png, card, 0, foil)
    embed = disnake.Embed(
        title="⚒️ Крафт",
        description=f"{need} × {RARITY_EMOJI[rarity]} → {RARITY_EMOJI[target]} **{card.name}** ({RARITY_RU[target]})"
                    f"{' · ✨ FOIL' if foil else ''} · {'🆕 новая' if is_new[card.hero_id] else 'дубликат'}",
        color=disnake.Color.from_rgb(*RARITY_COLOR[target]),
    )
    embed.set_footer(text=f"Шанс foil при таком крафте: {chance}%")
    if bonus:
        embed.add_field(name="🎉 Бонусы", value="\n".join(bonus), inline=False)
    embed.set_image(url="attachment://craft.png")
    return CardReply(embed=embed, file=disnake.File(image, filename="craft.png"))


def foil_sell_price(rarity: str) -> int:
    """Ціна продажу foil: базова ціна рідкості × множник (epic і вище дешевший множник)."""
    mult = CARD_FOIL_SELL_MULT_HIGH if rarity_rank(rarity) >= rarity_rank(CARD_FOIL_SELL_HIGH_FROM) else CARD_FOIL_SELL_MULT_LOW
    return int(CARD_SELL_PRICES[rarity] * mult)


def sell_foil(member: disnake.Member, hero_id: int) -> str:
    """Продає одну foil-копію (навіть якщо вона єдина). Повертає текст відповіді."""
    card = CARDS.get(hero_id)
    if card is None or not storage.remove_foil(member.id, hero_id):
        return "❌ У вас нет такой foil-карточки."
    price = foil_sell_price(card.rarity)
    add_user_money(member.id, price, member.display_name)
    return f"💰 Foil «{card.name}» продана за {fmt_money(price)}."


def collection_score(owned: set[int], foils: set[int]) -> int:
    """Очки колекціонера: очки рідкості за кожну унікальну картку, foil дає ще +CARD_FOIL_SCORE_BONUS%."""
    return sum(CARD_SCORE[CARDS[h].rarity] for h in owned) \
        + sum(CARD_SCORE[CARDS[h].rarity] * CARD_FOIL_SCORE_BONUS // 100 for h in foils)


def build_top_embed(viewer_id: int) -> disnake.Embed:
    """Рейтинг колекціонерів за очками (топ-10 і місце того, хто питає)."""
    ranking = sorted(((collection_score(ids, foil), len(ids), uid) for uid, (ids, foil) in storage.all_collections().items()),
                     reverse=True)
    medals = ["🥇", "🥈", "🥉"]
    lines = [f"{medals[i] if i < 3 else f'`{i + 1}.`'} <@{uid}> · **{score}** очк. · {unique}/{len(CARDS)}"
             for i, (score, unique, uid) in enumerate(ranking[:10])]
    place = next((i + 1 for i, (_, _, uid) in enumerate(ranking) if uid == viewer_id), None)
    embed = disnake.Embed(title="🏆 Рейтинг коллекционеров", description="\n".join(lines) or "Пока пусто.",
                          color=disnake.Color.gold())
    embed.set_footer(text=(f"Ваше место: #{place}" if place else "Вас пока нет в рейтинге")
                     + " · очки: " + ", ".join(f"{RARITY_RU[r]} {CARD_SCORE[r]}" for r in RARITIES) + f" · foil +{CARD_FOIL_SCORE_BONUS}%")
    return embed


def build_profile_embed(member: disnake.Member) -> disnake.Embed:
    """Профіль колекціонера: гарант, стрік, прогрес, бонуси, герой тижня та подія."""
    owned = storage.owned_ids(member.id)
    pity = storage.get_pity(member.id)
    streak, last = storage.get_streak(member.id)
    embed = disnake.Embed(title=f"🃏 Профиль: {member.display_name}", color=disnake.Color.blurple())
    embed.add_field(name="Коллекция", value=f"{len(owned)}/{len(CARDS)} · ✨ foil: {len(storage.get_foils(member.id))}\n"
                                            f"Очки: **{collection_score(owned, set(storage.get_foils(member.id)))}**")
    pity_lines = [f"{RARITY_EMOJI[r]} {RARITY_RU[r]}+: {pity[r]}/{n}" for r, n in CARD_PITY.items() if n]
    embed.add_field(name="Гарантия (карточек до)", value="\n".join(pity_lines) or "выключена")
    next_reward = next_streak_reward(streak) if CARD_STREAK_REWARDS else None
    embed.add_field(name="Стрик", value=f"🔥 {streak} дн." + (f"\nСледующая награда через {next_reward[0]} дн.: "
                                                           f"{describe_reward(next_reward[1])}" if next_reward else ""))
    packs = storage.get_packs(member.id)
    embed.add_field(name="Паки в запасе", value=f"Обычных: **{packs['standard']}**\nПремиум: **{packs['premium']}**")
    featured, event = featured_hero(), active_event()
    extra = f"⭐ Герой недели: **{featured.name}** (шанс {CARD_FEATURED_CHANCE}% в каждом слоте)" if featured else ""
    if event:
        extra += f"\n🎄 Событие: **{event['name']}**"
    if extra:
        embed.add_field(name="События", value=extra, inline=False)
    claimed = storage.get_claimed(member.id)
    embed.set_footer(text=f"Получено бонусов за коллекцию: {len(claimed)}")
    embed.set_thumbnail(url=member.display_avatar.url)
    return embed
