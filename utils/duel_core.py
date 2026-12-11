"""Ядро дуелей: ставки (ескроу), статистика перемог/поразок і рейтинг.

Зберігання ізольоване в _load/_save (data/duel_stats.json, запис через тимчасовий файл),
щоб за потреби легко перейти на спільний атомарний/блокований JSON-хелпер.
Баланс монет іде через utils.storage (try_spend_money / add_user_money).
"""
import json
import os

import disnake

from utils.config import DUEL_MAX_BET, DUEL_MIN_BET, DUEL_TOP_LIMIT
from utils.economy.currency import fmt_money
from utils.storage import add_user_money, get_user_money, try_spend_money

STATS_FILE = os.path.join("data", "duel_stats.json")


# ---------------- зберігання (єдине місце роботи з файлом) ----------------
def _load() -> dict:
    if not os.path.exists(STATS_FILE):
        return {}
    try:
        with open(STATS_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    except (json.JSONDecodeError, OSError):
        return {}


def _save(data: dict) -> None:
    os.makedirs(os.path.dirname(STATS_FILE), exist_ok=True)
    tmp = STATS_FILE + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=4, ensure_ascii=False)
    os.replace(tmp, STATS_FILE)  # атомарна заміна: файл не лишиться напівзаписаним


# ---------------- статистика ----------------
def _entry(data: dict, member) -> dict:
    e = data.setdefault(str(member.id), {"wins": 0, "losses": 0, "coins_won": 0, "coins_lost": 0})
    e["username"] = member.display_name
    return e


def record_result(winner, loser, bet: int) -> None:
    """Записує результат дуелі (синхронно, тож між читанням і записом нічого не втручається)."""
    data = _load()
    w, l = _entry(data, winner), _entry(data, loser)
    w["wins"] += 1
    l["losses"] += 1
    w["coins_won"] += bet
    l["coins_lost"] += bet
    _save(data)


def get_stats(user_id: int) -> dict:
    e = _load().get(str(user_id), {})
    return {"wins": e.get("wins", 0), "losses": e.get("losses", 0),
            "coins_won": e.get("coins_won", 0), "coins_lost": e.get("coins_lost", 0),
            "username": e.get("username", "Unknown")}


def get_top(limit: int = DUEL_TOP_LIMIT) -> list[dict]:
    rows = [{"user_id": uid, **v} for uid, v in _load().items()]
    # Спершу за перемогами, потім за чистим виграшем монет
    rows.sort(key=lambda r: (r.get("wins", 0), r.get("coins_won", 0) - r.get("coins_lost", 0)), reverse=True)
    return rows[:limit]


# ---------------- ставки ----------------
def validate_bet(bet: int) -> str | None:
    """Повертає текст помилки або None, якщо ставка допустима."""
    if bet == 0:
        return None
    if bet < DUEL_MIN_BET or bet > DUEL_MAX_BET:
        return f"❌ Ставка должна быть 0 (без ставки) или от {DUEL_MIN_BET} до {DUEL_MAX_BET}."
    return None


def can_challenge_bot(author, opponent, bot_user) -> bool:
    """Тестова дуель: лише адмін може викликати самого бота (він приймає автоматично)."""
    perms = getattr(author, "guild_permissions", None)
    return bool(opponent.bot and bot_user is not None and opponent.id == bot_user.id
                and perms is not None and perms.administrator)


def check_balances(a, b, bet: int) -> str | None:
    """Перевіряє, що в обох вистачає монет (на момент виклику)."""
    if bet <= 0:
        return None
    for m in (a, b):
        if m.bot:
            continue  # у бота балансу немає (тестова дуель)
        if get_user_money(m.id).get("money", 0) < bet:
            return f"❌ У {m.mention} не хватает монет для ставки {fmt_money(bet)}."
    return None


def escrow(a, b, bet: int) -> str | None:
    """Знімає ставки з обох. Якщо в когось не вийшло, повертає вже зняте й дає текст помилки."""
    if bet <= 0:
        return None
    spent = []
    for m in (a, b):
        if m.bot:
            continue
        if not try_spend_money(m.id, bet, m.display_name):
            for done in spent:  # повертаємо вже зняте
                add_user_money(done.id, bet, done.display_name)
            return f"❌ У {m.mention} не хватает монет для ставки {fmt_money(bet)}."
        spent.append(m)
    return None


def refund(a, b, bet: int) -> None:
    for m in (a, b):
        if bet > 0 and not m.bot:
            add_user_money(m.id, bet, m.display_name)


def settle(winner, loser, bet: int) -> None:
    """Виплачує банк переможцю (ставки вже зняті в escrow) і записує статистику.

    Тестова дуель із ботом: монети не створюються (переможець-людина лише повертає свою ставку),
    у рейтинг такі дуелі не потрапляють.
    """
    if winner.bot or loser.bot:
        if bet > 0 and not winner.bot:
            add_user_money(winner.id, bet, winner.display_name)
        return
    if bet > 0:
        add_user_money(winner.id, bet * 2, winner.display_name)
    record_result(winner, loser, bet)


def bet_text(bet: int) -> str:
    return f"💰 Ставка: **{fmt_money(bet)}** с каждого, банк **{fmt_money(bet * 2)}**" if bet > 0 else "Без ставки"


def payout_text(bet: int, vs_bot: bool = False) -> str:
    if vs_bot:
        return "\n🧪 Тестовая дуэль с ботом: в рейтинг не идёт" + (
            f", победитель лишь возвращает ставку **{fmt_money(bet)}**" if bet > 0 else "")
    return f"\n💰 Победитель забирает банк: **{fmt_money(bet * 2)}**" if bet > 0 else ""


# ---------------- embed-и ----------------
def build_top_embed() -> disnake.Embed:
    rows = get_top()
    embed = disnake.Embed(title="🏆 Рейтинг дуэлянтов", color=disnake.Color.gold())
    if not rows:
        embed.description = "Пока никто не дрался. Бросьте вызов: `/duel shootout`."
        return embed
    medals = ["🥇", "🥈", "🥉"]
    lines = []
    for i, r in enumerate(rows):
        total = r.get("wins", 0) + r.get("losses", 0)
        wr = round(r.get("wins", 0) * 100 / total) if total else 0
        net = r.get("coins_won", 0) - r.get("coins_lost", 0)
        sign = "+" if net >= 0 else "−"
        lines.append(f"{medals[i] if i < 3 else f'`{i + 1}.`'} **{r.get('username', 'Unknown')}** "
                     f"— {r.get('wins', 0)}П / {r.get('losses', 0)}Х ({wr}%), {sign}{abs(net)} монет")
    embed.description = "\n".join(lines)
    embed.set_footer(text="Сортировка: победы, затем чистый выигрыш")
    return embed


def build_stats_embed(member) -> disnake.Embed:
    s = get_stats(member.id)
    total = s["wins"] + s["losses"]
    wr = round(s["wins"] * 100 / total) if total else 0
    net = s["coins_won"] - s["coins_lost"]
    embed = disnake.Embed(title=f"⚔️ Дуэли: {member.display_name}", color=disnake.Color.blurple())
    embed.set_thumbnail(url=member.display_avatar.url)
    embed.add_field(name="Победы", value=str(s["wins"]))
    embed.add_field(name="Поражения", value=str(s["losses"]))
    embed.add_field(name="Винрейт", value=f"{wr}%")
    embed.add_field(name="Выиграно", value=fmt_money(s["coins_won"]))
    embed.add_field(name="Проиграно", value=fmt_money(s["coins_lost"]))
    embed.add_field(name="Итого", value=("+" if net >= 0 else "−") + fmt_money(abs(net)))
    return embed
