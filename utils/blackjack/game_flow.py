"""З'єднує правила, економіку та картинки: ембед стану, виплати, показ анімацій."""
import asyncio
import io
import logging

import disnake

from utils.config import BLACKJACK_ANIMATIONS
from utils.economy.currency import fmt_money
from utils.storage import add_user_money
from . import render
from .logic import BLACKJACK, DONE, INSURANCE, PUSH, RESULT_TEXT, SURRENDER, WIN, Game, hand_value

log = logging.getLogger(__name__)

COLORS = {"playing": (30, 120, 80), "win": (46, 170, 96), "lose": (190, 56, 60), "push": (90, 120, 180)}
_counter = 0


def _fname(ext: str) -> str:
    """Унікальне ім'я вкладення, щоб Discord не показував кешовану стару картинку."""
    global _counter
    _counter += 1
    return f"bj{_counter}.{ext}"


def pay_out(game: Game, member) -> None:
    """Нараховує виплату гри (повертає ставку / виграш / страховку). Викликати рівно один раз."""
    if game.payout_total > 0:
        add_user_money(member.id, game.payout_total, member.display_name)


def hand_lines(game: Game, show_result: bool = True) -> str:
    lines = []
    for i, h in enumerate(game.hands, 1):
        name = f"Рука {i}" if len(game.hands) > 1 else "Рука"
        res = f" · **{RESULT_TEXT[h.result]}**" if (h.result and show_result) else ""
        extra = " (удвоено)" if h.doubled else ""
        lines.append(f"{name}: {hand_value(h.cards)[0]} · ставка {fmt_money(h.bet)}{extra}{res}")
    return "\n".join(lines)


def result_summary(game: Game) -> str:
    net = game.net
    parts = []
    if game.insurance:
        parts.append("🛡️ Страховка " + ("сыграла" if game.dealer_blackjack else "сгорела"))
    if net > 0:
        parts.append(f"💰 Выигрыш: **+{fmt_money(net)}**")
    elif net < 0:
        parts.append(f"💸 Проигрыш: **{fmt_money(-net)}**")
    else:
        parts.append("🤝 Ставка возвращена")
    return "\n".join(parts)


def build_embed(game: Game, member, image_name: str, status: str | None = None, balance: int | None = None) -> disnake.Embed:
    done = game.phase == DONE
    key = game.outcome if done else "playing"
    title = {"win": "🃏 Блэкджек: победа!", "lose": "🃏 Блэкджек: дилер победил", "push": "🃏 Блэкджек: ничья",
             "playing": "🃏 Блэкджек"}[key]
    desc = hand_lines(game)
    if status:
        desc += f"\n\n{status}"
    if done:
        desc += "\n\n" + result_summary(game)
    embed = disnake.Embed(title=title, description=desc, color=disnake.Color.from_rgb(*COLORS[key]))
    embed.set_image(url=f"attachment://{image_name}")
    embed.set_author(name=member.display_name, icon_url=member.display_avatar.url)
    if not done and balance is not None:
        embed.set_footer(text=f"Баланс: {balance} монет · на ход {game_timeout_text()}")
    return embed


def game_timeout_text() -> str:
    from utils.config import BLACKJACK_TURN_TIMEOUT
    return f"{BLACKJACK_TURN_TIMEOUT} с"


def dealer_embed(game: Game, member, image_name: str, dealer_count: int, text: str) -> disnake.Embed:
    """Embed для ходів дилера: руки гравця без результату, очки дилера з тими картами, що вже відкриті."""
    shown = game.dealer[:dealer_count]
    desc = f"{hand_lines(game, show_result=False)}\nДилер: {hand_value(shown)[0]}\n\n{text}"
    embed = disnake.Embed(title="🃏 Блэкджек", description=desc, color=disnake.Color.from_rgb(*COLORS["playing"]))
    embed.set_image(url=f"attachment://{image_name}")
    embed.set_author(name=member.display_name, icon_url=member.display_avatar.url)
    return embed


def png_file(data: bytes) -> disnake.File:
    """Новий File з готових байтів PNG (щоразу з унікальним іменем)."""
    return disnake.File(io.BytesIO(data), filename=_fname("png"))


async def render_result_png(game: Game, dealer_count: int | None = None, tags: bool = False) -> bytes:
    return (await asyncio.to_thread(lambda: render.to_png(render.render_result(game, dealer_count, tags)).getvalue()))


async def render_png(game: Game) -> disnake.File:
    buf = await asyncio.to_thread(lambda: render.to_png(render.render_state(game)))
    return disnake.File(buf, filename=_fname("png"))


async def render_deal_gif(game: Game) -> tuple[disnake.File, float] | None:
    if not BLACKJACK_ANIMATIONS:
        return None
    try:
        buf, dur = await asyncio.to_thread(render.deal_animation, game)
    except Exception:
        log.exception("blackjack: не вдалось намалювати анімацію роздачі")
        return None
    return disnake.File(buf, filename=_fname("gif")), dur


async def render_finish_gif(game: Game) -> tuple[disnake.File, float] | None:
    """(GIF підсумку, тривалість у с) або None (анімації вимкнені / помилка): тоді просто лишається картинка."""
    if not BLACKJACK_ANIMATIONS:
        return None
    try:
        buf, duration = await asyncio.to_thread(render.finish_animation, game, None, 600)
    except Exception:
        log.exception("blackjack: не вдалось намалювати фінальну анімацію")
        return None
    return disnake.File(buf, filename=_fname("gif")), duration
