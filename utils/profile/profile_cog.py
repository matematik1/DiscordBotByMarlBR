"""Профіль гравця: /me [@user] (слеш) та !me [@user] (префіксна версія): одна картинка зі статистикою."""
import asyncio
import logging

import disnake
from disnake.ext import commands

from .collect import collect_profile
from .render import render_profile

log = logging.getLogger(__name__)


async def _build(member: disnake.Member) -> disnake.File:
    """Збирає дані, тягне аватар і малює картинку (Pillow в окремому потоці, щоб не гальмувати бота)."""
    data = collect_profile(member)
    avatar = None
    try:
        avatar = await asyncio.wait_for(member.display_avatar.replace(size=256, format="png").read(), timeout=5)
    except Exception:
        log.warning("profile: не вдалося завантажити аватар %s", member.id)
    image = await asyncio.to_thread(render_profile, data, avatar)
    return disnake.File(image, filename="profile.png")


class ProfileCog(commands.Cog):
    """Профіль з рівнем, балансом, картками, дуелями та досягненнями."""

    def __init__(self, bot: commands.Bot):
        self.bot = bot

    @commands.slash_command(name="me", description="Профиль: уровень, баланс, карточки, дуэли и достижения")
    async def me(
        self,
        inter: disnake.ApplicationCommandInteraction,
        user: disnake.Member = commands.Param(default=None, description="Участник (по умолчанию вы)"),
    ):
        member = user or inter.author
        if member.bot:
            await inter.response.send_message("❌ У ботов нет профиля.", ephemeral=True)
            return
        await inter.response.defer()
        await inter.edit_original_response(file=await _build(member))

    @commands.command(name="me", aliases=["profile", "профиль"])
    async def me_prefix(self, ctx: commands.Context, member: disnake.Member = None):
        """Профиль: !me [@user]"""
        member = member or ctx.author
        if member.bot:
            await ctx.send("❌ У ботов нет профиля.")
            return
        async with ctx.typing():
            file = await _build(member)
        await ctx.send(file=file)


def setup(bot: commands.Bot):
    bot.add_cog(ProfileCog(bot))
