"""Допоміжні функції економіки: форматування сум, embed-и балансу та магазину."""
import disnake

from utils.config import CURRENCY_SYMBOL, POLL_PRICE, SHOP_ROLES
from utils.storage import get_all_money_data, get_user_money


def fmt_money(amount: int) -> str:
    """Форматує суму з символом валюти: 1 500 🪙."""
    return f"{amount:,}".replace(",", " ") + f" {CURRENCY_SYMBOL}"


def get_balance(user_id: int) -> int:
    return int(get_user_money(user_id).get("money", 0))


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
    embed.set_thumbnail(url=member.display_avatar.url)
    return embed


def build_shop_embed(balance: int) -> disnake.Embed:
    """Embed магазину: список ролей і опитування з цінами з utils/config.py."""
    embed = disnake.Embed(
        title="🛒 Магазин сервера",
        description=f"Ваш баланс: **{fmt_money(balance)}**\nВыберите роль в списке ниже или купите опрос.",
        color=disnake.Color.green(),
    )
    for item in SHOP_ROLES:
        status = "" if item["role_id"] else " *(скоро в продаже)*"
        embed.add_field(
            name=f"{item['name']} · {fmt_money(item['price'])}{status}",
            value=item["description"],
            inline=False,
        )
    embed.add_field(
        name=f"📊 Опрос · {fmt_money(POLL_PRICE)}",
        value="Запустите собственный опрос с вариантами ответа в текущем канале.",
        inline=False,
    )
    return embed
