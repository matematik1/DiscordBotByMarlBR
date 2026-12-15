"""Команда /rainbow (слеш) та !rainbow (префікс): видає роль, показує аватар у кольорах веселки."""
import asyncio
import logging

import disnake
from disnake.ext import commands

from utils.config import RAINBOW_ROLE_ID
from .render import rainbow_avatar

log = logging.getLogger(__name__)

FOOTER = "Попробуй отметить своих друзей, выполняя эту команду!"


async def give_role(member: disnake.Member) -> str | None:
    """Видає роль, якщо її ще немає. Повертає текст помилки або None, якщо все гаразд."""
    role = member.guild.get_role(RAINBOW_ROLE_ID)
    if role is None:
        return "❌ Роль не найдена на сервере. Сообщите администратору."
    if role in member.roles:
        return None                       # роль уже є: просто показуємо результат
    try:
        await member.add_roles(role, reason="Команда rainbow")
    except disnake.Forbidden:
        return "❌ У меня нет прав выдать эту роль: она выше моей роли или нет права «Управлять ролями»."
    except disnake.HTTPException:
        log.exception("rainbow: не вдалось видати роль %s", member.id)
        return "❌ Не удалось выдать роль, попробуйте позже."
    return None


async def build_reply(member: disnake.Member) -> tuple[disnake.Embed, disnake.File]:
    try:
        data = await asyncio.wait_for(member.display_avatar.replace(size=512, format="png").read(), timeout=8)
    except Exception:
        log.warning("rainbow: не вдалося завантажити аватар %s", member.id)
        data = None
    image = await asyncio.to_thread(rainbow_avatar, data)
    embed = disnake.Embed(title="🌈 Радуга", description=f"{member.mention} теперь поддерживает ЛГБТ+!",
                          color=disnake.Color.from_rgb(228, 3, 3))
    embed.set_image(url="attachment://rainbow.png")
    embed.set_footer(text=f"{member.display_name} ｜{FOOTER}", icon_url=member.display_avatar.url)
    return embed, disnake.File(image, filename="rainbow.png")


class RainbowCog(commands.Cog):
    """🌈 Роль поддержки ЛГБТ+ и радужный аватар."""

    def __init__(self, bot: commands.Bot):
        self.bot = bot

    @commands.slash_command(name="rainbow", description="Получить радужную роль и радужный аватар")
    @commands.guild_only()
    async def rainbow(self, inter: disnake.ApplicationCommandInteraction):
        await inter.response.defer()
        error = await give_role(inter.author)
        if error:
            await inter.edit_original_response(content=error)
            return
        embed, file = await build_reply(inter.author)
        await inter.edit_original_response(embed=embed, file=file)

    @commands.command(name="rainbow", aliases=["радуга", "pride"])
    @commands.guild_only()
    async def rainbow_prefix(self, ctx: commands.Context):
        """Радужная роль и аватар: !rainbow"""
        async with ctx.typing():
            error = await give_role(ctx.author)
            if error:
                await ctx.send(error)
                return
            embed, file = await build_reply(ctx.author)
        await ctx.send(embed=embed, file=file)


def setup(bot: commands.Bot):
    bot.add_cog(RainbowCog(bot))
