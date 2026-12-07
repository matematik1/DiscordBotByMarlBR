"""Допоміжні функції економіки: баланс, знижки, embed-и балансу та магазину."""
import time

import disnake

from utils.config import (
    NICKNAME_PRICE, POLL_PRICE, SHOP_ROLES, VERIFIED_DISCOUNT_PERCENT,
    XP_BOOST_HOURS, XP_BOOST_MULTIPLIER, XP_BOOST_PRICE,
)
from utils.storage import get_all_money_data, get_user_money, get_user_steam_id
from .currency import fmt_money
from .state import get_boost_expiry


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
        embed.add_field(name="⚡ Буст опыта", value=f"до <t:{int(boost)}:R>")
    embed.set_thumbnail(url=member.display_avatar.url)
    return embed


def build_shop_embed(user_id: int) -> disnake.Embed:
    """Embed магазину: ціни беруться з utils/config.py з урахуванням знижки."""
    verified = is_verified(user_id)
    footer = (f"Скидка {VERIFIED_DISCOUNT_PERCENT}% применена: Steam привязан ✅" if verified
              else f"Привяжите Steam через /dota connect и получите скидку {VERIFIED_DISCOUNT_PERCENT}%")
    embed = disnake.Embed(
        title="🛒 Магазин сервера",
        description=f"Ваш баланс: **{fmt_money(get_balance(user_id))}**\n"
                    "Выберите роль в списке ниже или нажмите кнопку нужного товара.",
        color=disnake.Color.green(),
    )
    for item in SHOP_ROLES:
        status = "" if item["role_id"] else " *(скоро в продаже)*"
        term = f" · на {item['duration_days']} дн." if item.get("duration_days") else ""
        embed.add_field(
            name=f"{item['name']}{term}{status}",
            value=f"{price_text(user_id, item['price'])}\n{item['description']}",
            inline=False,
        )
    embed.add_field(name="📊 Опрос",
                    value=f"{price_text(user_id, POLL_PRICE)}\nСвой опрос с вариантами ответа в текущем канале.",
                    inline=False)
    embed.add_field(name=f"⚡ Буст опыта x{XP_BOOST_MULTIPLIER} на {XP_BOOST_HOURS} ч.",
                    value=f"{price_text(user_id, XP_BOOST_PRICE)}\nУдвоенный опыт за текст и голос.",
                    inline=False)
    embed.add_field(name="✏️ Смена ника",
                    value=f"{price_text(user_id, NICKNAME_PRICE)}\nНовый ник на сервере.",
                    inline=False)
    embed.set_footer(text=footer)
    return embed
