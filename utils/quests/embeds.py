"""Embed-и тижневих квестів і топу."""
import disnake

from utils.config import QUEST_ALL_DONE_PACKS, QUEST_EMBED_COLOR, QUEST_TOP_REWARDS, QUEST_TOP_TITLES
from utils.economy.currency import fmt_money
from . import core

MEDALS = ["🥇", "🥈", "🥉"]


def bar(done: int, total: int, width: int = 10) -> str:
    filled = round(width * min(done, total) / total) if total else 0
    return "▰" * filled + "▱" * (width - filled)


def _fmt_date(iso: str) -> str:
    y, m, d = iso.split("-")
    return f"{d}.{m}"


def build_quests_embed(user_id: int, display_name: str) -> disnake.Embed:
    s = core.get_user_weekly_stats(user_id)
    embed = disnake.Embed(
        title="📜 Квесты недели",
        description=f"Неделя до **{_fmt_date(s['ends'])}** (понедельник, 00:00 по Киеву). "
                    f"Выполнено: **{s['completed']}/{s['total']}**",
        color=disnake.Color.from_rgb(*QUEST_EMBED_COLOR),
    )
    for q in s["quests"]:
        mark = "✅" if q["done"] else "🔸"
        embed.add_field(
            name=f"{mark} {q['text']}: {q['target']}",
            value=f"`{bar(q['progress'], q['target'])}` **{q['progress']}/{q['target']}** · награда {fmt_money(q['coins'])}",
            inline=False,
        )
    if QUEST_ALL_DONE_PACKS:
        status = "получен ✅" if s["all_done"] else "за выполнение всех квестов"
        embed.add_field(name="🎁 Бонус недели", value=f"{QUEST_ALL_DONE_PACKS} пак в запас ({status})", inline=False)
    rank = f"#{s['rank']}" if s["rank"] else "пока вне топа"
    footer = f"{display_name} · очков активности: {int(s['points'])} · место: {rank}"
    if s["title"]:
        footer += f" · {s['title']}"
    embed.set_footer(text=footer)
    return embed


def build_top_embed() -> disnake.Embed:
    rows = core.get_weekly_top()
    embed = disnake.Embed(title="🏆 Топ активности недели", color=disnake.Color.gold())
    if not rows:
        embed.description = "Пока никто не набрал очков. Играйте в дуэли, DLE, открывайте паки и сидите в голосовом!"
    else:
        lines = [f"{MEDALS[i] if i < 3 else f'`{i + 1}.`'} <@{r['user_id']}> · **{int(r['points'])}** оч." for i, r in enumerate(rows)]
        embed.description = "\n".join(lines)
    last = core.get_last_week_top()
    if last and last.get("top"):
        titles = []
        for i, r in enumerate(last["top"]):
            reward = f" · {fmt_money(QUEST_TOP_REWARDS[i])}" if i < len(QUEST_TOP_REWARDS) and QUEST_TOP_REWARDS[i] > 0 else ""
            titles.append(f"{QUEST_TOP_TITLES[i] if i < len(QUEST_TOP_TITLES) else MEDALS[i]}: <@{r['user_id']}> ({int(r['points'])} оч.){reward}")
        embed.add_field(name=f"Лучшие прошлой недели ({_fmt_date(last['week'])})", value="\n".join(titles), inline=False)
    embed.set_footer(text="Очки: победа в дуэли, DLE, паки, голосовой, выполненные квесты. Топ-3 получают награды и титул.")
    return embed
