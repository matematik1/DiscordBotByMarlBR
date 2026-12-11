"""Логіка колеса фортуни: вибір призу за шансами, нарахування, embed-и та показ анімації."""
import asyncio
import os
import random
from dataclasses import dataclass

import disnake
from PIL import Image, ImageSequence

from utils.cards import storage as cards_storage
from utils.config import WHEEL_ANIMATION, WHEEL_ANIMATION_MAX_MB, WHEEL_EMBED_COLOR, WHEEL_PRIZES
from utils.economy.currency import fmt_money
from utils.event.dle.storage import current_date
from utils.event.exp_sustem.helpers import check_level_up
from utils.storage import add_user_exp, add_user_money, update_user_exp_and_lvl
from . import storage

FRAME_PAUSE = 0.6   # додаткова пауза після GIF, щоб останній кадр (спалах) встиг показатися

PACK_NAMES = {"standard": "обычный пак", "premium": "премиум-пак"}
KIND_COLORS = {"coins": (240, 190, 40), "xp": (130, 90, 230), "pack": (60, 130, 230)}


@dataclass
class WheelReply:
    """Результат команди: або текст помилки, або приз з готовим embed."""
    text: str | None = None
    embed: disnake.Embed | None = None
    prize: dict | None = None


def _prizes() -> list[dict]:
    return [p for p in WHEEL_PRIZES if p.get("weight", 0) > 0]


def chance_percent(prize: dict) -> float:
    total = sum(p["weight"] for p in _prizes())
    return 100.0 * prize["weight"] / total if total else 0.0


def pick_prize(rng: random.Random | None = None) -> dict:
    prizes = _prizes()
    return (rng or random).choices(prizes, weights=[p["weight"] for p in prizes], k=1)[0]


def describe_prize(prize: dict) -> str:
    amount = int(prize["amount"])
    if prize["kind"] == "coins":
        return fmt_money(amount)
    if prize["kind"] == "xp":
        return f"{amount} XP"
    name = PACK_NAMES.get(prize.get("pack", "standard"), "пак")
    return f"{name} карточек" + (f" ×{amount}" if amount > 1 else "")


def _fmt_chance(value: float) -> str:
    return f"{value:.1f}".rstrip("0").rstrip(".") + "%"


def build_info_embed() -> disnake.Embed:
    """Таблиця призів і шансів з конфігу."""
    lines = [f"{_icon(p)}{describe_prize(p)}: **{_fmt_chance(chance_percent(p))}**"
             for p in sorted(_prizes(), key=lambda p: -p["weight"])]
    embed = disnake.Embed(
        title="🎡 Колесо фортуны",
        description="Одно бесплатное вращение в сутки (обновляется в полночь по Киеву): `/wheel spin` или `!wheel`.\n\n"
                    + "\n".join(lines),
        color=disnake.Color.from_rgb(*WHEEL_EMBED_COLOR),
    )
    embed.set_footer(text="Паки карточек попадают в запас: открыть их можно через /cards open")
    return embed


def _icon(prize: dict) -> str:
    """Емодзі перед призом у списку (монети вже мають емодзі валюти в описі)."""
    return {"xp": "✨ ", "pack": "📦 "}.get(prize["kind"], "")


def _grant_xp(member: disnake.Member, amount: int) -> tuple[bool, int]:
    """Нараховує досвід і перераховує рівень. Повертає (чи піднявся рівень, новий рівень)."""
    data = add_user_exp(member.id, amount, username=member.display_name)
    left, lvl, leveled = check_level_up(data.get("xp", 0), data.get("lvl", 1))
    if leveled:
        update_user_exp_and_lvl(member.id, left, lvl, username=member.display_name)
    return leveled, lvl


def spin_wheel(member: disnake.Member) -> WheelReply:
    """Одне обертання на добу. Приз вибирається й нараховується одразу, до показу анімації."""
    today = current_date()
    if storage.get_last_spin(member.id) == today:
        return WheelReply(text="⏳ Сегодня вы уже крутили колесо. Приходите завтра!")
    if not _prizes():
        return WheelReply(text="❌ Колесо пока не настроено.")
    prize = pick_prize()
    amount = int(prize["amount"])
    note = ""
    if prize["kind"] == "coins":
        add_user_money(member.id, amount, member.display_name)
        stat = "coins"
    elif prize["kind"] == "xp":
        leveled, lvl = _grant_xp(member, amount)
        stat = "xp"
        if leveled:
            note = f"\n🎉 Новый уровень: **{lvl}**!"
    else:
        cards_storage.add_packs(member.id, prize.get("pack", "standard"), amount)
        stat = "packs"
        note = "\n📦 Пак лежит в запасе: откройте его командой `/cards open`."
    storage.record_spin(member.id, today, stat, amount)
    embed = disnake.Embed(
        title="🎡 Колесо фортуны",
        description=f"{member.mention} выиграл: **{describe_prize(prize)}**{note}",
        color=disnake.Color.from_rgb(*KIND_COLORS[prize["kind"]]),
    )
    embed.set_footer(text=f"Шанс приза: {_fmt_chance(chance_percent(prize))} · Следующее вращение завтра")
    return WheelReply(embed=embed, prize=prize)


def animation() -> tuple[str, float] | None:
    """(шлях, тривалість у секундах) універсальної GIF або None, якщо її немає / вона завелика."""
    path = WHEEL_ANIMATION
    if not os.path.isfile(path) or os.path.getsize(path) > WHEEL_ANIMATION_MAX_MB * 1024 * 1024:
        return None
    try:
        with Image.open(path) as gif:
            ms = sum(gif.info.get("duration", 100) for _ in ImageSequence.Iterator(gif))
        return path, min(max(ms / 1000, 1.0), 15.0)
    except OSError:
        return None


async def play_spin_animation(edit, reply: WheelReply):
    """Через edit(**kwargs): спочатку GIF колеса, потім embed з виграшем. Повертає останнє повідомлення."""
    anim = animation()
    if anim:
        path, duration = anim
        try:
            intro = disnake.Embed(title="🎡 Крутим колесо...", color=disnake.Color.from_rgb(*WHEEL_EMBED_COLOR))
            intro.set_image(url="attachment://spin.gif")
            await edit(content=None, embed=intro, file=disnake.File(path, filename="spin.gif"))
            await asyncio.sleep(duration + FRAME_PAUSE)
        except disnake.HTTPException:
            pass  # анімація не вдалась: просто покажемо результат
    return await edit(content=None, embed=reply.embed, attachments=[])
