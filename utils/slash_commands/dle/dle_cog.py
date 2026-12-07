import disnake
from disnake.ext import commands

from utils.commands.dle.dle_cog import build_dle_embed
from utils.event.dle.views import DLEView


class DLESlashCog(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot

    @commands.slash_command(name="dle", description="Игра: угадай героя Dota 2 дня и получи монеты")
    async def dle(self, inter: disnake.ApplicationCommandInteraction):
        await inter.response.send_message(embed=build_dle_embed(), view=DLEView())
