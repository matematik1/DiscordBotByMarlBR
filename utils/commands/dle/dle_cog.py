import disnake
from disnake.ext import commands

from utils.config import DLE_REWARD_MAX, DLE_REWARD_MIN
from utils.economy.currency import fmt_money
from utils.event.dle.views import DLEView


def build_dle_embed() -> disnake.Embed:
    """Embed панелі DLE (спільний для префіксної та слеш-команди)."""
    return disnake.Embed(
        title="🎮 DLE: Dota Daily Guess",
        description=(
            "Угадай героя дня! Нажми кнопку и введи имя героя, "
            "бот подскажет, какие признаки совпали.\n\n"
            f"Награда: от **{fmt_money(DLE_REWARD_MIN)}** до **{fmt_money(DLE_REWARD_MAX)}**. "
            "Чем меньше попыток, тем больше награда."
        ),
        color=disnake.Color.blurple(),
    )


class DLECog(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot

    @commands.command(name="dle", aliases=["daily_hero"])
    async def dle(self, ctx: commands.Context):
        """Показує панель DLE: !dle"""
        await ctx.send(embed=build_dle_embed(), view=DLEView())

    @commands.command(name="dle_gh", aliases=["dlegh"])
    @commands.has_permissions(administrator=True)
    async def dle_gh(self, ctx: commands.Context):
        """Генерація нового щоденного героя (для адміністраторів): !dle_gh"""
        dle_cog = self.bot.get_cog("DLEEventCog")
        if dle_cog:
            dle_cog.generate_daily_hero()
            # Імʼя героя не показуємо, щоб не спойлерити гру
            await ctx.send("🔄 Новый герой дня загадан, попытки сброшены.", delete_after=10)
        else:
            await ctx.send("DLEEventCog не загружен.")
