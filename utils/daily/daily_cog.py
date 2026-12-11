"""Єдина щоденна панель: /daily (слеш) та !daily (префікс, для локальних тестів)."""
import disnake
from disnake.ext import commands

from .helpers import build_panel_embed, claim_all_bonus
from .views import DailyView


class DailyCog(commands.Cog):
    """Панель щоденних активностей: картка, колесо, DLE і бонус за «все за день»."""

    def __init__(self, bot: commands.Bot):
        self.bot = bot

    @commands.slash_command(name="daily", description="Ежедневные задания: карточка, колесо, DLE и бонус за всё сразу")
    async def daily(self, inter: disnake.ApplicationCommandInteraction):
        # Бонус міг стати доступним раніше (наприклад, DLE вгадано окремо), тому перевіряємо при відкритті
        bonus = claim_all_bonus(inter.author)
        view = DailyView(inter.author)
        await inter.response.send_message(embed=build_panel_embed(inter.author, bonus=bonus), view=view)
        view.message = await inter.original_response()

    @commands.command(name="daily", aliases=["dailies", "today"])
    async def daily_prefix(self, ctx: commands.Context):
        """Щоденна панель: !daily"""
        bonus = claim_all_bonus(ctx.author)
        view = DailyView(ctx.author)
        view.message = await ctx.send(embed=build_panel_embed(ctx.author, bonus=bonus), view=view)


def setup(bot: commands.Bot):
    bot.add_cog(DailyCog(bot))
