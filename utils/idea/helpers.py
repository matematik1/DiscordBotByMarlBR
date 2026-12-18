"""Допоміжна логіка команди /idea: перевірка тексту, кулдаун, збірка ембеда (без залежності від Discord API)."""
import time
from datetime import datetime, timezone

import disnake

IDEA_CHANNEL_ID = 1552215853905346601
IDEA_COOLDOWN_SECONDS = 60
IDEA_MIN_LEN = 5
IDEA_MAX_LEN = 1000

_last_sent: dict[int, float] = {}


def clean_idea(text: str) -> str:
    return (text or "").strip()


def validate_idea(text: str) -> str | None:
    """Повертає текст помилки або None, якщо ідея підходить."""
    if len(text) < IDEA_MIN_LEN:
        return f"Идея слишком короткая (минимум {IDEA_MIN_LEN} символов)."
    if len(text) > IDEA_MAX_LEN:
        return f"Идея слишком длинная (максимум {IDEA_MAX_LEN} символов)."
    return None


def cooldown_left(user_id: int, now: float | None = None) -> int:
    """Скільки секунд лишилось до наступної ідеї (0 — можна слати)."""
    now = time.monotonic() if now is None else now
    last = _last_sent.get(user_id)
    if last is None:
        return 0
    return max(0, int(IDEA_COOLDOWN_SECONDS - (now - last) + 0.999))


def mark_sent(user_id: int, now: float | None = None) -> None:
    _last_sent[user_id] = time.monotonic() if now is None else now


def build_idea_embed(user, text: str, when: datetime | None = None) -> disnake.Embed:
    when = when or datetime.now(timezone.utc)
    embed = disnake.Embed(
        title="💡 Новая идея для бота",
        description=text,
        color=disnake.Color.gold(),
        timestamp=when,
    )
    embed.add_field(name="От", value=f"{user.mention} ({user.display_name})", inline=True)
    embed.add_field(name="Дата", value=f"<t:{int(when.timestamp())}:D>", inline=True)
    avatar = getattr(user, "display_avatar", None)
    if avatar is not None:
        embed.set_thumbnail(url=avatar.url)
    return embed


async def submit_idea(bot, user, text: str) -> str:
    """Валідує, ставить кулдаун і публікує ідею в канал. Повертає повідомлення для користувача."""
    text = clean_idea(text)
    error = validate_idea(text)
    if error:
        return f"❌ {error}"
    left = cooldown_left(user.id)
    if left:
        return f"⏳ Подожди {left} сек. перед следующей идеей."
    channel = bot.get_channel(IDEA_CHANNEL_ID)
    if channel is None:
        try:
            channel = await bot.fetch_channel(IDEA_CHANNEL_ID)
        except disnake.HTTPException:
            return "❌ Не удалось найти канал для идей, сообщи администрации."
    try:
        await channel.send(embed=build_idea_embed(user, text))
    except disnake.HTTPException:
        return "❌ Не удалось отправить идею, попробуй позже."
    mark_sent(user.id)
    return "✅ Спасибо! Твоя идея отправлена."
