"""Адмін-команда /adm update: публікує в канал анонс про оновлення бота (embed + @here або @everyone)."""
import disnake

from utils.config import UPDATE_EMOJI_NAME, UPDATE_FALLBACK_EMOJI

# Ліміт Discord на значення поля embed
FIELD_LIMIT = 1024

# (ключ поля модалки, заголовок секції в анонсі)
SECTIONS = [
    ("added", "✨ Добавлено"),
    ("changed", "🔧 Изменено"),
    ("fixed", "🐛 Исправлено"),
    ("removed", "🗑️ Удалено"),
]
PLACEHOLDERS = {
    "added": "Каждая строка — отдельный пункт",
    "changed": "Каждая строка — отдельный пункт",
    "fixed": "Каждая строка — отдельный пункт",
    "removed": "Каждая строка — отдельный пункт",
}


def _to_bullets(text: str) -> str:
    """Перетворює рядки тексту на маркований список (вже наявні маркери прибираємо)."""
    lines = [ln.strip().lstrip("-•*").strip() for ln in text.splitlines()]
    return "\n".join(f"• {ln}" for ln in lines if ln)


def _update_emoji(bot: disnake.Client) -> str:
    """Кастомне емодзі `data` з сервера, якщо його немає — запасне."""
    emoji = disnake.utils.get(bot.emojis, name=UPDATE_EMOJI_NAME)
    return str(emoji) if emoji else UPDATE_FALLBACK_EMOJI


class UpdateModal(disnake.ui.Modal):
    """Модальне вікно, де адмін вписує списки змін (кожен рядок — окремий пункт)."""

    def __init__(self, bot: disnake.Client, channel: disnake.abc.Messageable, ping: str = "here"):
        self.bot = bot
        self.ping = ping   # here | everyone | none
        self.channel = channel
        labels = {k: t.split(" ", 1)[1] for k, t in SECTIONS}
        components = [
            disnake.ui.TextInput(
                label=labels[key], custom_id=key, style=disnake.TextInputStyle.paragraph,
                placeholder=PLACEHOLDERS[key], required=False, max_length=900,
            )
            for key, _ in SECTIONS
        ]
        super().__init__(title="Анонс обновления бота", components=components, custom_id="adm_update_modal")

    async def callback(self, inter: disnake.ModalInteraction):
        # Одразу відкладаємо відповідь: інакше інтеракція спливає через 3 с (10062)
        await inter.response.defer(ephemeral=True)
        embed = disnake.Embed(
            title="Бот обновился!",
            color=disnake.Color.blurple(),
            timestamp=disnake.utils.utcnow(),
        )
        for key, title in SECTIONS:
            bullets = _to_bullets(inter.text_values.get(key, ""))
            if bullets:
                embed.add_field(name=title, value=bullets[:FIELD_LIMIT], inline=False)

        if not embed.fields:
            await inter.edit_original_response(content="❌ Заполни хотя бы одну секцию.")
            return

        embed.set_footer(text="MarlBR Bot")
        try:
            # Дозволяємо лише обрану згадку (@here або @everyone), ролі та юзери вимкнені
            mention = {"here": "@here ", "everyone": "@everyone "}.get(self.ping, "")
            await self.channel.send(
                content=f"{mention}{_update_emoji(self.bot)} **Бот обновился**",
                embed=embed,
                allowed_mentions=disnake.AllowedMentions(everyone=self.ping != "none", users=False, roles=False),
            )
        except disnake.Forbidden:
            await inter.edit_original_response(content="❌ У бота нет прав писать в этот канал.")
            return
        except disnake.HTTPException as e:
            await inter.edit_original_response(content=f"❌ Не удалось отправить сообщение: {e}")
            return
        await inter.edit_original_response(content=f"✅ Анонс отправлен в <#{self.channel.id}>.")


async def handle_update(inter: disnake.ApplicationCommandInteraction, bot: disnake.Client, channel_id: str, ping: str = "here"):
    # Перевіряємо ID каналу ще до показу модалки, щоб не втратити введений текст
    if not channel_id.strip().isdigit():
        await inter.response.send_message("❌ ID канала должен быть числом.", ephemeral=True)
        return
    channel = inter.guild.get_channel(int(channel_id)) if inter.guild else None
    if channel is None or not hasattr(channel, "send"):
        await inter.response.send_message("❌ Текстовый канал с таким ID не найден на сервере.", ephemeral=True)
        return
    await inter.response.send_modal(UpdateModal(bot, channel, ping))
