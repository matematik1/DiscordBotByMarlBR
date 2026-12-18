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
        await channel.send(embed=build_idea_embed(user, text), view=IdeaApproveView())
    except disnake.HTTPException:
        return "❌ Не удалось отправить идею, попробуй позже."
    mark_sent(user.id)
    return "✅ Спасибо! Твоя идея отправлена."


# ---------------------- Схвалення ідей ----------------------
import os
import re

from utils.event.exp_sustem.helpers import check_level_up
from utils.jsonstore import update_json
from utils.storage import add_user_exp, add_user_money, update_user_exp_and_lvl

IDEA_REWARD_COINS = 10_000
IDEA_REWARD_XP = 15_000
IDEAS_FILE = os.path.join("data", "ideas.json")
APPROVE_BUTTON_ID = "idea_approve"
REJECT_BUTTON_ID = "idea_reject"


def parse_message_id(raw: str) -> int | None:
    """Приймає ID повідомлення або посилання на нього (береться останнє число)."""
    m = re.search(r"(\d{15,25})\s*/?\s*$", (raw or "").strip())
    return int(m.group(1)) if m else None


def author_id_from_embed(embed: disnake.Embed) -> int | None:
    for f in embed.fields:
        if f.name == "От":
            m = re.search(r"<@!?(\d+)>", f.value)
            if m:
                return int(m.group(1))
    return None


def claim_approval(message_id: int, author_id: int, admin_id: int, status: str = "approved") -> bool:
    """Атомарно фіксує рішення по ідеї (схвалено/відхилено). False — якщо рішення вже ухвалене."""
    os.makedirs("data", exist_ok=True)
    with update_json(IDEAS_FILE, default={}) as data:
        key = str(message_id)
        if key in data:
            return False
        data[key] = {"author_id": author_id, "admin_id": admin_id, "status": status}
        if status == "approved":
            data[key].update(coins=IDEA_REWARD_COINS, xp=IDEA_REWARD_XP)
        return True


def decided_ids() -> set[int]:
    from utils.jsonstore import read_json
    return {int(k) for k in read_json(IDEAS_FILE, default={})}


def grant_reward(user_id: int, username: str | None = None) -> None:
    add_user_money(user_id, IDEA_REWARD_COINS, username=username)
    data = add_user_exp(user_id, IDEA_REWARD_XP, username=username)
    xp, lvl, changed = check_level_up(data.get("xp", 0), data.get("lvl", 1))
    if changed:
        update_user_exp_and_lvl(user_id, xp, lvl, username=username)


def approved_embed(embed: disnake.Embed, admin) -> disnake.Embed:
    new = disnake.Embed.from_dict(embed.to_dict())
    new.title = "✅ Идея одобрена"
    new.color = disnake.Color.green()
    new.add_field(name="Награда", value=f"{IDEA_REWARD_COINS:,} монет и {IDEA_REWARD_XP:,} XP".replace(",", " "), inline=False)
    new.set_footer(text=f"Одобрил: {admin.display_name}")
    return new


class IdeaApproveView(disnake.ui.View):
    """Persistent-кнопка під ідеєю (працює і після перезапуску бота)."""

    def __init__(self):
        super().__init__(timeout=None)

    @disnake.ui.button(label="Одобрить (+10к монет, +15к XP)", style=disnake.ButtonStyle.success,
                       emoji="✅", custom_id=APPROVE_BUTTON_ID)
    async def approve(self, button: disnake.ui.Button, inter: disnake.MessageInteraction):
        if not inter.permissions.administrator:
            await inter.response.send_message("❌ Только администраторы могут одобрять идеи.", ephemeral=True)
            return
        await inter.response.defer(ephemeral=True)
        result = await approve_idea(inter.bot, inter.message, inter.author)
        await inter.edit_original_response(content=result)


def rejected_embed(embed: disnake.Embed, admin) -> disnake.Embed:
    new = disnake.Embed.from_dict(embed.to_dict())
    new.title = "❌ Идея отклонена"
    new.color = disnake.Color.red()
    # Закреслюємо кожен рядок окремо, щоб ~~ працювало і в багаторядковому тексті
    new.description = "\n".join(f"~~{line}~~" if line.strip() else line for line in (embed.description or "").split("\n"))
    new.set_footer(text=f"Отклонил: {admin.display_name}")
    return new


async def reject_idea(bot, message: disnake.Message, admin) -> str:
    """Відхиляє ідею: закреслює текст, знімає кнопки. Без нагороди."""
    if not message.embeds or message.author.id != bot.user.id or not message.embeds[0].fields:
        return "❌ Это не сообщение с идеей."
    embed = message.embeds[0]
    author_id = author_id_from_embed(embed)
    if author_id is None:
        return "❌ Не удалось определить автора идеи."
    if not claim_approval(message.id, author_id, admin.id, status="rejected"):
        return "⚠️ По этой идее решение уже принято."
    await message.edit(embed=rejected_embed(embed, admin), view=None)
    return "✅ Идея отклонена."


async def approve_idea(bot, message: disnake.Message, admin) -> str:
    """Схвалює ідею: нагорода, оновлення ембеда, ЛС автору (або повідомлення в чаті)."""
    if not message.embeds or message.author.id != bot.user.id or not message.embeds[0].fields:
        return "❌ Это не сообщение с идеей."
    embed = message.embeds[0]
    author_id = author_id_from_embed(embed)
    if author_id is None:
        return "❌ Не удалось определить автора идеи."
    if not claim_approval(message.id, author_id, admin.id):
        return "⚠️ По этой идее решение уже принято."

    guild = message.guild
    member = guild.get_member(author_id) if guild else None
    grant_reward(author_id, member.display_name if member else None)

    await message.edit(embed=approved_embed(embed, admin), view=None)

    text = (f"🎉 Твоя идея для бота одобрена! Награда: **{IDEA_REWARD_COINS:,}** монет и "
            f"**{IDEA_REWARD_XP:,}** XP. Спасибо!").replace(",", " ")
    try:
        user = bot.get_user(author_id) or await bot.fetch_user(author_id)
        await user.send(text)
        return "✅ Идея одобрена, награда выдана, автору отправлено сообщение в ЛС."
    except (disnake.HTTPException, AttributeError):
        await message.channel.send(f"<@{author_id}> {text}")
        return "✅ Идея одобрена, награда выдана. ЛС закрыто, написал автору в канале."
