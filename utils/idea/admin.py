"""Схвалення ідеї командою: /adm idea_approve та !adm idea_approve."""
import disnake

from .helpers import IDEA_CHANNEL_ID, approve_idea, decided_ids, parse_message_id, reject_idea


async def handle_idea_approve(bot, admin, raw: str) -> str:
    message_id = parse_message_id(raw)
    if message_id is None:
        return "❌ Укажи ID сообщения с идеей или ссылку на него."
    try:
        channel = bot.get_channel(IDEA_CHANNEL_ID) or await bot.fetch_channel(IDEA_CHANNEL_ID)
        message = await channel.fetch_message(message_id)
    except disnake.HTTPException:
        return "❌ Сообщение с такой идеей не найдено в канале идей."
    return await approve_idea(bot, message, admin)


async def handle_idea_reject(bot, admin, raw: str) -> str:
    message = await _fetch_idea_message(bot, raw)
    if isinstance(message, str):
        return message
    return await reject_idea(bot, message, admin)


async def _fetch_idea_message(bot, raw: str):
    message_id = parse_message_id(raw)
    if message_id is None:
        return "❌ Укажи ID сообщения с идеей или ссылку на него."
    try:
        channel = bot.get_channel(IDEA_CHANNEL_ID) or await bot.fetch_channel(IDEA_CHANNEL_ID)
        return await channel.fetch_message(message_id)
    except disnake.HTTPException:
        return "❌ Сообщение с такой идеей не найдено в канале идей."


async def find_pending_ideas(bot) -> list:
    """Усі ідеї в каналі, по яких ще немає рішення (ні схвалено, ні відхилено)."""
    channel = bot.get_channel(IDEA_CHANNEL_ID) or await bot.fetch_channel(IDEA_CHANNEL_ID)
    decided = decided_ids()
    pending = []
    async for m in channel.history(limit=None):
        if m.author.id != bot.user.id or not m.embeds or m.id in decided:
            continue
        e = m.embeds[0]
        if (e.title or "").startswith("💡") and e.fields:
            pending.append(m)
    return pending


async def reject_all_ideas(bot, admin, pending: list) -> int:
    done = 0
    for m in pending:
        if (await reject_idea(bot, m, admin)).startswith("✅"):
            done += 1
    return done


class ConfirmRejectAll(disnake.ui.View):
    def __init__(self, bot, admin, pending: list):
        super().__init__(timeout=60)
        self.bot, self.admin, self.pending = bot, admin, pending

    async def interaction_check(self, inter: disnake.MessageInteraction) -> bool:
        if inter.author.id != self.admin.id:
            await inter.response.send_message("Это подтверждение не для тебя.", ephemeral=True)
            return False
        return True

    @disnake.ui.button(label="Да, отклонить все", style=disnake.ButtonStyle.danger)
    async def yes(self, button, inter: disnake.MessageInteraction):
        await inter.response.edit_message(content="⏳ Отклоняю…", view=None)
        n = await reject_all_ideas(self.bot, self.admin, self.pending)
        await inter.edit_original_response(content=f"✅ Отклонено идей: **{n}**.")
        self.stop()

    @disnake.ui.button(label="Отмена", style=disnake.ButtonStyle.secondary)
    async def no(self, button, inter: disnake.MessageInteraction):
        await inter.response.edit_message(content="Отменено.", view=None)
        self.stop()


async def start_reject_all(bot, admin):
    """Повертає (текст, view|None): запит підтвердження або повідомлення, що відхиляти нічого."""
    pending = await find_pending_ideas(bot)
    if not pending:
        return "Нет идей, ожидающих решения.", None
    return (f"Отклонить все идеи без решения: **{len(pending)}** шт.? Пользователям ничего не отправляется.",
            ConfirmRejectAll(bot, admin, pending))
