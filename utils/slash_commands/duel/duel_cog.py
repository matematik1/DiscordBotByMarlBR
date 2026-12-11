import disnake
from disnake.ext import commands

from .subcom.shootout_cmd import handle_shootout
from .subcom.roulette_cmd import handle_roulette
from utils import duel_core
from utils.config import DUEL_MAX_BET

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
        user: disnake.Member = commands.Param(description="Кого вызвать на дуэль"),
        bet: int = commands.Param(0, ge=0, le=DUEL_MAX_BET, description="Ставка в монетах (0 = без ставки)")
    ):
        await handle_shootout(inter, user, bet)

    @duel.sub_command(name="roulette", description="Русская рулетка по очереди (проигравший молчит 60 с)")
    async def roulette(
        self,
        inter: disnake.ApplicationCommandInteraction,
        user: disnake.Member = commands.Param(description="Кого вызвать на рулетку"),
        bet: int = commands.Param(0, ge=0, le=DUEL_MAX_BET, description="Ставка в монетах (0 = без ставки)")
    ):
        await handle_roulette(inter, user, bet)

    @duel.sub_command(name="top", description="Рейтинг дуэлянтов по победам")
    async def top(self, inter: disnake.ApplicationCommandInteraction):
        await inter.response.send_message(embed=duel_core.build_top_embed())

    @duel.sub_command(name="stats", description="Статистика дуэлей игрока")
    async def stats(
        self,
        inter: disnake.ApplicationCommandInteraction,
        user: disnake.Member = commands.Param(None, description="Чья статистика (по умолчанию ваша)")
    ):
        await inter.response.send_message(embed=duel_core.build_stats_embed(user or inter.author))