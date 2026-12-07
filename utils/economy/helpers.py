"""Допоміжні функції економіки: баланс, знижки, embed-и балансу та магазину."""
import time

import disnake

from utils.config import (
    DOTA_RANK_ID, NICKNAME_PRICE, POLL_PRICE, RANK_NAMES, RANK_PRICES, SHOP_ROLES,
    VERIFIED_DISCOUNT_PERCENT, XP_BOOST_MULTIPLIER, XP_BOOST_PRICES_SELF, XP_BOOST_SERVER_MULTIPLIER,
)
from utils.event.money_system.helpers import SALARY_CONFIG
from utils.storage import get_all_money_data, get_user_money, get_user_steam_id
from .currency import fmt_money, fmt_plain
from .state import get_boost_expiry, get_server_boost_expiry


def get_balance(user_id: int) -> int:
    return int(get_user_money(user_id).get("money", 0))


def is_verified(user_id: int) -> bool:
    """Верифікований = прив'язав Steam-акаунт через /dota connect."""
    return get_user_steam_id(user_id) is not None


def final_price(user_id: int, base_price: int) -> int:
    """Ціна з урахуванням знижки для верифікованих (мінімум 1 монета)."""
    if is_verified(user_id):
        return max(1, base_price * (100 - VERIFIED_DISCOUNT_PERCENT) // 100)
    return base_price


def price_text(user_id: int, base_price: int) -> str:
    """Ціна для показу: для верифікованих додається закреслена повна ціна."""
    final = final_price(user_id, base_price)
    if final != base_price:
        return f"~~{fmt_money(base_price)}~~ **{fmt_money(final)}**"
    return fmt_money(base_price)


def get_balance_place(user_id: int) -> int | None:
    """Місце гравця в рейтингу багатіїв (None, якщо в нього ще немає запису)."""
    data = get_all_money_data()
    if str(user_id) not in data:
        return None
    ranking = sorted(data.values(), key=lambda u: u.get("money", 0), reverse=True)
    for place, entry in enumerate(ranking, start=1):
        if entry.get("user_id") == user_id:
            return place
    return None


def build_balance_embed(member: disnake.Member) -> disnake.Embed:
    place = get_balance_place(member.id)
    embed = disnake.Embed(
        title=f"💰 Баланс: {member.display_name}",
        description=f"На счету: **{fmt_money(get_balance(member.id))}**",
        color=disnake.Color.gold(),
    )
    if place:
        embed.add_field(name="Место в рейтинге", value=f"#{place}")
    boost = get_boost_expiry(member.id)
    if boost:
        embed.add_field(name="⚡ Ваш буст опыта", value=f"до <t:{int(boost)}:R>")
    server_boost = get_server_boost_expiry()
    if server_boost:
        embed.add_field(name="🌐 Буст сервера", value=f"до <t:{int(server_boost)}:R>")
    embed.set_thumbnail(url=member.display_avatar.url)
    return embed


def daily_salary(role_id: int) -> int:
    """Скільки роль приносить зарплатою за добу (за SALARY_CONFIG)."""
    return sum(e["amount"] for e in SALARY_CONFIG if int(e["role_id"]) == int(role_id))


def rank_items() -> list[dict]:
    """Ролі рангів Dota. Ціни беруться з RANK_PRICES у конфігу."""
    items = []
    for tier, role_id in sorted(DOTA_RANK_ID.items()):
        items.append({
            "kind": "rank", "key": f"rank_{tier}", "name": f"Ранг {RANK_NAMES.get(tier, tier)}",
            "price": RANK_PRICES[tier], "emoji": "🎖️", "role_id": role_id,
            "description": f"Зарплата за этот ранг: {fmt_plain(daily_salary(role_id))} в сутки.",
        })
    return items


def current_rank_price(member: disnake.Member) -> int:
    """Ціна найдорожчої рангової ролі, яка вже є в учасника (0, якщо рангу немає)."""
    owned = {r.id for r in member.roles}
    return max((i["price"] for i in rank_items() if i["role_id"] in owned), default=0)


def boost_items() -> list[dict]:
    """Бустери XP: для себе та для всього сервера на 1, 3, 24 години."""
    items = []
    for scope in ("self", "server"):
        for hours, self_price in sorted(XP_BOOST_PRICES_SELF.items()):
            price = self_price * (XP_BOOST_SERVER_MULTIPLIER if scope == "server" else 1)
            who = "для себя" if scope == "self" else "для всего сервера"
            items.append({
                "kind": "boost", "key": f"boost_{scope}_{hours}", "scope": scope, "hours": hours,
                "name": f"x{XP_BOOST_MULTIPLIER} опыт на {hours} ч. {who}", "price": price,
                "emoji": "⚡" if scope == "self" else "🌐",
                "description": "Опыт за текст и голос." + (" Действует на всех участников." if scope == "server" else ""),
            })
    return items


def card_pack_items() -> list[dict]:
    """Паки карток героїв: купуються в запас (кількість задається у вікні), відкриваються командою /cards open."""
    from utils.config import CARD_BULK_MAX_DISCOUNT, CARD_BULK_STEP, CARD_PACK_PRICE, CARD_PACK_SIZE, CARD_PREMIUM_PRICE
    note = f"Скидка 1% за каждые {CARD_BULK_STEP} паков в покупке, максимум {CARD_BULK_MAX_DISCOUNT}%."
    return [
        {"kind": "cardpack", "key": "cardpack_standard", "pack": "standard", "name": "Пак карточек", "price": CARD_PACK_PRICE,
         "emoji": "🃏", "description": f"{CARD_PACK_SIZE} карточки героев. {note}"},
        {"kind": "cardpack", "key": "cardpack_premium", "pack": "premium", "name": "Премиум-пак карточек",
         "price": CARD_PREMIUM_PRICE, "emoji": "💎", "description": f"Минимум «Редкая», больше шанс на epic+. {note}"},
    ]


def page_items(page: str) -> list[dict]:
    """Товари сторінки магазину: main, ranks або boosts."""
    if page == "ranks":
        return rank_items()
    if page == "boosts":
        return boost_items()
    if page == "cards":
        return card_pack_items()
    items = [
        {"kind": "role", "key": r["key"], "name": r["name"], "price": r["price"], "emoji": "🎭",
         "description": r["description"], "role": r}
        for r in SHOP_ROLES if r["role_id"]  # ролі без ID (заглушки) не показуємо
    ]
    items += [
        {"kind": "poll", "key": "poll", "name": "Опрос", "price": POLL_PRICE, "emoji": "📊",
         "description": "Свой опрос с вариантами ответа в текущем канале."},
        {"kind": "nick", "key": "nick", "name": "Смена ника", "price": NICKNAME_PRICE, "emoji": "✏️",
         "description": "Новый ник на сервере."},
    ]
    return items


PAGE_TITLES = {
    "main": "🛒 Магазин сервера",
    "ranks": "🎖️ Магазин: ранги Dota",
    "boosts": "⚡ Магазин: бусты опыта",
    "cards": "🃏 Магазин: паки карточек",
}
PAGE_HINTS = {
    "main": "Нажмите кнопку нужного товара. Ранги Dota, бусты опыта и паки карточек на отдельных страницах.",
    "ranks": "Ранги можно получить бесплатно за привязку Steam (/dota connect) или купить. "
             "При покупке выше текущего ранга списывается только разница, "
             "старый ранг снимается.",
    "cards": "Купленные паки лежат в запасе: открывайте их командой /cards open (покажет, сколько осталось). "
             "Чем больше паков в одной покупке, тем больше скидка.",
    "boosts": "Бусты не складываются: действует один множитель. Буст сервера публично объявляется в канале.",
}


def build_shop_embed(user_id: int, page: str = "main") -> disnake.Embed:
    """Embed сторінки магазину: кожен товар окремим пунктом з ціною (зі знижкою)."""
    verified = is_verified(user_id)
    footer = (f"Скидка {VERIFIED_DISCOUNT_PERCENT}% применена: Steam привязан ✅" if verified
              else f"Привяжите Steam через /dota connect и получите скидку {VERIFIED_DISCOUNT_PERCENT}%")
    embed = disnake.Embed(
        title=PAGE_TITLES[page],
        description=f"Ваш баланс: **{fmt_money(get_balance(user_id))}**\n{PAGE_HINTS[page]}",
        color=disnake.Color.green(),
    )
    for item in page_items(page):
        extra = ""
        if item["kind"] == "role" and item["role"].get("duration_days"):
            extra = f" · на {item['role']['duration_days']} дн."
        embed.add_field(
            name=f"{item['emoji']} {item['name']}{extra}",
            value=f"Цена: {price_text(user_id, item['price'])}\n{item['description']}",
            inline=False,
        )
    embed.set_footer(text=footer)
    return embed
