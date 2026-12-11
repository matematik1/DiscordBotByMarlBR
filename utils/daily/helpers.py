"""Логіка панелі /daily: статус щоденних активностей, бонус за «все за день», embed панелі.

Нічого не переписує: статус береться зі сховищ існуючих систем (картки, колесо, DLE),
а нагорода за повний день нараховується тут і запамʼятовується у data/daily_panel.json.
"""
from dataclasses import dataclass

import disnake

from utils.cards import storage as cards_storage
from utils.config import DAILY_ALL_BONUS_COINS, DAILY_STREAK_PACK, DAILY_STREAK_PACK_DAYS
from utils.economy.currency import fmt_money
from utils.event.dle import storage as dle_storage
from utils.event.dle.storage import current_date
from utils.storage import add_user_money
from utils.wheel import storage as wheel_storage
from . import storage

PACK_NAMES = {"standard": "обычный пак", "premium": "премиум-пак"}


@dataclass
class Activity:
    key: str          # card | wheel | dle
    emoji: str
    title: str
    hint: str         # що робить кнопка
    done: bool


@dataclass
class BonusResult:
    coins: int
    streak: int
    pack: tuple[str, int] | None = None   # (тип паку, кількість), якщо випала нагорода за серію


def get_activities(user_id: int, today: str | None = None) -> list[Activity]:
    """Стан активностей на сьогодні. Кожна перевіряється через сховище своєї системи."""
    today = today or current_date()
    # DLE: нагорода рахується лише якщо файл стану належить сьогоднішньому герою
    dle_done = dle_storage.get_daly_date() == today and dle_storage.get_user_reward(user_id) is not None
    return [
        Activity("card", "🃏", "Ежедневная карточка", "бесплатная карточка + бонусы за серию",
                 cards_storage.get_last_daily(user_id) == today),
        Activity("wheel", "🎡", "Колесо фортуны", "бесплатное вращение раз в сутки",
                 wheel_storage.get_last_spin(user_id) == today),
        Activity("dle", "🎯", "DLE: угадай героя", "угадайте героя дня",
                 dle_done),
    ]


def claim_all_bonus(member: disnake.Member, today: str | None = None) -> BonusResult | None:
    """Видає бонус, якщо виконано все й за сьогодні його ще не видавали. Інакше None."""
    today = today or current_date()
    if not all(a.done for a in get_activities(member.id, today)):
        return None
    streak = storage.mark_full_day(member.id, today)
    if streak is None:
        return None
    add_user_money(member.id, DAILY_ALL_BONUS_COINS, member.display_name)
    pack = None
    if DAILY_STREAK_PACK_DAYS > 0 and streak % DAILY_STREAK_PACK_DAYS == 0:
        kind, count = DAILY_STREAK_PACK
        cards_storage.add_packs(member.id, kind, count)
        pack = (kind, count)
    return BonusResult(coins=DAILY_ALL_BONUS_COINS, streak=streak, pack=pack)


def describe_bonus(bonus: BonusResult) -> str:
    text = f"🏆 Всё сделано за день! Бонус: **{fmt_money(bonus.coins)}**. Серия полных дней: **{bonus.streak}**."
    if bonus.pack:
        kind, count = bonus.pack
        text += (f"\n🎁 Серия {DAILY_STREAK_PACK_DAYS} дней: +{count} {PACK_NAMES.get(kind, 'пак')} в запас "
                 "(открыть: `/cards open`).")
    return text


def build_panel_embed(member: disnake.Member, today: str | None = None, bonus: BonusResult | None = None) -> disnake.Embed:
    today = today or current_date()
    activities = get_activities(member.id, today)
    state = storage.get_state(member.id)
    done = sum(a.done for a in activities)
    lines = []
    for a in activities:
        mark = "✅" if a.done else "⬜"
        status = "выполнено" if a.done else a.hint
        lines.append(f"{mark} {a.emoji} **{a.title}** — {status}")
    all_done = done == len(activities)
    streak = state["streak"] if state["last_full"] in (today, _yesterday(today)) else 0
    embed = disnake.Embed(
        title=f"📅 Ежедневные задания: {member.display_name}",
        description="\n".join(lines),
        color=disnake.Color.green() if all_done else disnake.Color.from_rgb(230, 160, 30),
    )
    embed.add_field(name="Прогресс", value=f"{_bar(done, len(activities))} **{done}/{len(activities)}**", inline=False)
    reward = f"Закройте всё за день: **+{fmt_money(DAILY_ALL_BONUS_COINS)}**"
    if DAILY_STREAK_PACK_DAYS > 0:
        kind, count = DAILY_STREAK_PACK
        reward += (f"\nКаждые {DAILY_STREAK_PACK_DAYS} дней подряд: **+{count} {PACK_NAMES.get(kind, 'пак')}**")
    embed.add_field(name="Награды", value=reward, inline=False)
    embed.add_field(name="Серия полных дней", value=f"🔥 {streak}", inline=True)
    if all_done:
        embed.add_field(name="Сегодня", value="Бонус за день получен. Приходите завтра!", inline=True)
    if bonus:
        embed.add_field(name="Бонус", value=describe_bonus(bonus), inline=False)
    embed.set_footer(text="Обновление в полночь по Киеву")
    return embed


def _bar(done: int, total: int, width: int = 10) -> str:
    filled = round(width * done / total) if total else 0
    return "🟩" * filled + "⬛" * (width - filled)


def _yesterday(today: str) -> str:
    return storage._yesterday(today)
