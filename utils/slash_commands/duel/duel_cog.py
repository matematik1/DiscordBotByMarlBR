import disnake
from disnake.ext import commands

from .subcom.shootout_cmd import handle_shootout
from .subcom.roulette_cmd import handle_roulette

class DuelSlashCog(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot

    @commands.slash_command(name="duel", description="Дуэли: перестрелка 50/50 и русская рулетка")
    async def duel(self, inter: disnake.ApplicationCommandInteraction):
        pass

    @duel.sub_command(name="shootout", description="Быстрая дуэль 50/50")
    async def shootout(
        self,
        inter: disnake.ApplicationCommandInteraction,
        user: disnake.Member = commands.Param(description="Кого вызвать на дуэль")
    ):
        await handle_shootout(inter, user)

    @duel.sub_command(name="roulette", description="Русская рулетка по очереди (проигравший молчит 60 с)")
    async def roulette(
        self,
        inter: disnake.ApplicationCommandInteraction,
        user: disnake.Member = commands.Param(description="Кого вызвать на рулетку")
    ):
        await handle_roulette(inter, user)