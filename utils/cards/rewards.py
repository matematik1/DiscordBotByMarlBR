"""Нагороди: стрік щоденних карток і одноразові бонуси за колекцію."""
from datetime import date, timedelta

import disnake

from utils.config import (
    CARD_COLLECTION_MILESTONES, CARD_COMPLETE_ROLE_ID, CARD_SET_REWARDS, CARD_STREAK_REWARDS,
)
from utils.economy.currency import fmt_money
from utils.storage import add_user_money
from . import storage
from .data import CARDS, CARDS_BY_RARITY, RARITIES, RARITY_RU

STREAK_CYCLE = max(CARD_STREAK_REWARDS) if CARD_STREAK_REWARDS else 30


def advance_streak(user_id: int, today: str) -> tuple[int, tuple | None]:
    """Збільшує стрік щоденних карток (пропуск дня обнуляє). Повертає (стрік, нагорода за цей день або None)."""
    count, last = storage.get_streak(user_id)
    yesterday = (date.fromisoformat(today) - timedelta(days=1)).isoformat()
    count = count + 1 if last == yesterday else 1
    storage.set_streak(user_id, count, today)
    return count, CARD_STREAK_REWARDS.get((count - 1) % STREAK_CYCLE + 1)


def next_streak_reward(streak: int) -> tuple[int, tuple] | None:
    """Найближча нагорода за стрік: (через скільки днів, нагорода)."""
    day = streak % STREAK_CYCLE + 1
    for d in sorted(CARD_STREAK_REWARDS):
        if d >= day:
            return d - day + 1, CARD_STREAK_REWARDS[d]
    first = min(CARD_STREAK_REWARDS)
    return STREAK_CYCLE - day + 1 + first, CARD_STREAK_REWARDS[first]


def describe_reward(reward: tuple) -> str:
    kind, value = reward
    return {"coins": f"{fmt_money(value)}", "cards": f"+{value} карточка", "premium": f"{value} премиум-пак"}[kind]


async def check_collection_rewards(member: disnake.Member) -> list[str]:
    """Видає нові одноразові бонуси за відсоток колекції та повні набори рідкостей. Повертає рядки для повідомлення."""
    owned = storage.owned_ids(member.id)
    claimed = storage.get_claimed(member.id)
    lines = []

    def pay(key: str, coins: int, text: str):
        storage.add_claimed(member.id, key)
        add_user_money(member.id, coins, member.display_name)
        lines.append(f"{text}: {fmt_money(coins)}")

    percent = len(owned) / len(CARDS) * 100 if CARDS else 0
    for threshold, coins in sorted(CARD_COLLECTION_MILESTONES.items()):
        if percent >= threshold and f"pct_{threshold}" not in claimed:
            pay(f"pct_{threshold}", coins, f"📚 Собрано {threshold}% коллекции")
    for rarity in RARITIES:
        pool = CARDS_BY_RARITY[rarity]
        if pool and rarity in CARD_SET_REWARDS and f"set_{rarity}" not in claimed \
                and all(c.hero_id in owned for c in pool):
            pay(f"set_{rarity}", CARD_SET_REWARDS[rarity], f"🏅 Полный набор «{RARITY_RU[rarity]}»")
    if CARD_COMPLETE_ROLE_ID and percent >= 100 and "role" not in claimed and getattr(member, "guild", None):
        role = member.guild.get_role(CARD_COMPLETE_ROLE_ID)
        if role is not None:
            try:
                await member.add_roles(role, reason="Полная коллекция карточек")
                storage.add_claimed(member.id, "role")
                lines.append(f"👑 Роль-титул {role.mention}")
            except (disnake.Forbidden, disnake.HTTPException):
                pass
    return lines
