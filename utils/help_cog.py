import disnake
from disnake.ext import commands

from utils.help import SECTION_CHOICES, HelpView, resolve_section


class HelpCog(commands.Cog):
    """Главная справка: /help [раздел] и !help [раздел]."""

    def __init__(self, bot: commands.Bot):
        self.bot = bot

    @commands.slash_command(name="help", description="Справка по командам бота: выберите раздел в меню")
    async def help_slash(
        self,
        inter: disnake.ApplicationCommandInteraction,
        section: str = commands.Param(default=None, choices=SECTION_CHOICES, description="Раздел справки (необязательно)"),
    ):
        view = HelpView(inter.author, section)
        await inter.response.send_message(embed=view.embed(), view=view, ephemeral=True)
        view.message = await inter.original_response()

    @commands.command(name="help", aliases=["h", "помощь"])
    async def help_prefix(self, ctx: commands.Context, section: str = None):
        """Справка: !help [раздел], например !help cards"""
        key = resolve_section(section)
        if section and key is None:
            await ctx.send(f"❌ Раздела «{section}» нет. Откройте `!help` и выберите раздел в меню.")
            return
        view = HelpView(ctx.author, key)
        view.message = await ctx.send(embed=view.embed(), view=view)


def setup(bot: commands.Bot):
    bot.add_cog(HelpCog(bot))
