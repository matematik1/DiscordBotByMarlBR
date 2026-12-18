"""Схвалення ідеї командою: /adm idea_approve та !adm idea_approve."""
import disnake

from .helpers import IDEA_CHANNEL_ID, approve_idea, parse_message_id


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
