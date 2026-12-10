"""Команди колеса фортуни: /wheel (слеш) та !wheel (префіксна версія)."""
import disnake
from disnake.ext import commands

from .helpers import WheelReply, build_info_embed, play_spin_animation, spin_wheel


class WheelCog(commands.Cog):
    """Колесо фортуни: безкоштовне обертання раз на добу (монети, XP, паки карток)."""

    def __init__(self, bot: commands.Bot):
        self.bot = bot

    # ---------- Слеш-команди ----------
    @commands.slash_command(name="wheel", description="Колесо фортуны: бесплатный приз раз в сутки")
    async def wheel(self, inter: disnake.ApplicationCommandInteraction):
        pass

    @wheel.sub_command(name="spin", description="Крутить колесо (раз в сутки)")
    async def spin(self, inter: disnake.ApplicationCommandInteraction):
        await inter.response.defer()
        reply: WheelReply = spin_wheel(inter.author)
        if reply.text:
            await inter.edit_original_response(content=reply.text)
            return
        await play_spin_animation(lambda **kw: inter.edit_original_response(**kw), reply)

    @wheel.sub_command(name="info", description="Призы колеса и шансы")
    async def info(self, inter: disnake.ApplicationCommandInteraction):
        await inter.response.send_message(embed=build_info_embed(), ephemeral=True)

    # ---------- Префіксні команди ----------
    @commands.group(name="wheel", aliases=["fortune", "spin"], invoke_without_command=True)
    async def wheel_prefix(self, ctx: commands.Context):
        """Крутити колесо фортуни: !wheel"""
        reply = spin_wheel(ctx.author)
        if reply.text:
            await ctx.send(reply.text)
            return
        message = await ctx.send(embed=disnake.Embed(title="🎡 Крутим колесо...", color=disnake.Color.dark_grey()))
        await play_spin_animation(lambda **kw: message.edit(**kw), reply)

    @wheel_prefix.command(name="info", aliases=["help", "prizes"])
    async def info_prefix(self, ctx: commands.Context):
        """Призы и шансы: !wheel info"""
        await ctx.send(embed=build_info_embed())


def setup(bot: commands.Bot):
    bot.add_cog(WheelCog(bot))
