"""Адмін-команда say: надіслати повідомлення від імені бота в обраний канал.

/adm say <канал> [ping] [embed] — текст вводиться в модальному вікні (кілька рядків).
!adm say #канал [--here|--everyone] [--embed] <текст>
"""
import re

import disnake

TEXT_LIMIT = 2000      # ліміт Discord на звичайне повідомлення
EMBED_LIMIT = 4000     # ліміт опису embed
PING_PREFIX = {"here": "@here ", "everyone": "@everyone "}


def build_payload(text: str, ping: str, as_embed: bool) -> dict:
    """Збирає kwargs для channel.send. Дозволена лише обрана згадка (@here/@everyone)."""
    mention = PING_PREFIX.get(ping, "")
    payload = {
        "allowed_mentions": disnake.AllowedMentions(everyone=ping != "none", users=False, roles=False),
    }
    if as_embed:
        payload["content"] = mention.strip() or None
        payload["embed"] = disnake.Embed(description=text, color=disnake.Color.blurple())
    else:
        payload["content"] = f"{mention}{text}"
    return payload


def validate(text: str, as_embed: bool, ping: str = "none") -> str | None:
    if not text.strip():
        return "❌ Текст не может быть пустым."
    limit = EMBED_LIMIT if as_embed else TEXT_LIMIT - len(PING_PREFIX.get(ping, ""))
    if len(text) > limit:
        return f"❌ Слишком длинный текст: {len(text)} из {limit} символов."
    return None


async def send_as_bot(channel, text: str, ping: str, as_embed: bool) -> str:
    """Надсилає повідомлення; повертає текст підтвердження або помилки."""
    err = validate(text, as_embed, ping)
    if err:
        return err
    try:
        await channel.send(**build_payload(text, ping, as_embed))
    except disnake.Forbidden:
        return "❌ У бота нет прав писать в этот канал."
    except disnake.HTTPException as e:
        return f"❌ Не удалось отправить сообщение: {e}"
    return f"✅ Сообщение отправлено в <#{channel.id}>."


class SayModal(disnake.ui.Modal):
    def __init__(self, channel, ping: str, as_embed: bool):
        self.channel, self.ping, self.as_embed = channel, ping, as_embed
        super().__init__(
            title="Сообщение от имени бота",
            custom_id="adm_say_modal",
            components=[disnake.ui.TextInput(
                label="Текст", custom_id="text", style=disnake.TextInputStyle.paragraph,
                max_length=EMBED_LIMIT if as_embed else 1900, required=True,
            )],
        )

    async def callback(self, inter: disnake.ModalInteraction):
        await inter.response.defer(ephemeral=True)
        result = await send_as_bot(self.channel, inter.text_values.get("text", ""), self.ping, self.as_embed)
        await inter.edit_original_response(content=result)


async def handle_say(inter: disnake.ApplicationCommandInteraction, channel, ping: str, as_embed: bool):
    if not hasattr(channel, "send"):
        await inter.response.send_message("❌ Нужен текстовый канал.", ephemeral=True)
        return
    await inter.response.send_modal(SayModal(channel, ping, as_embed))


def parse_prefix(content: str, channel_id: int) -> tuple[str, str, bool]:
    """Розбирає `!adm say <#id> [--here|--everyone] [--embed] текст` з сирого тексту (зберігає переноси рядків)."""
    rest = content.split(f"<#{channel_id}>", 1)[1].strip()
    ping, as_embed = "none", False
    while True:
        m = re.match(r"--(here|everyone|embed)\b\s*", rest, re.I)
        if not m:
            break
        flag = m.group(1).lower()
        if flag == "embed":
            as_embed = True
        else:
            ping = flag
        rest = rest[m.end():]
    return rest, ping, as_embed
