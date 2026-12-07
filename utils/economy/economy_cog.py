"""Команди економіки: баланс, топ багатіїв і магазин (слеш та префіксні)."""
import disnake
from disnake.ext import commands

from utils.storage import get_money_top_users
from .helpers import build_balance_embed, build_shop_embed, fmt_money, get_balance
from .views import ShopView


def build_baltop_embed() -> disnake.Embed:
    users = get_money_top_users(10)
    medals = ["🥇", "🥈", "🥉"]
    lines = [
        f"{medals[i] if i < 3 else f'`{i + 1}.`'} **{u.get('username', 'Unknown')}** · {fmt_money(u.get('money', 0))}"
        for i, u in enumerate(users)
    ]
    return disnake.Embed(
        title="🏆 Самые богатые участники",
        description="\n".join(lines) or "Пока никто ничего не заработал.",
        color=disnake.Color.gold(),
    )


class EconomyCog(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot

    # ---------- Слеш-команди ----------
    @commands.slash_command(name="balance", description="Показать баланс монет")
    async def balance(
        self,
        inter: disnake.ApplicationCommandInteraction,
        user: disnake.Member = commands.Param(default=None, description="Участник (по умолчанию вы)"),
    ):
        member = user or inter.author
        if member.bot:
            await inter.response.send_message("❌ У ботов нет баланса.", ephemeral=True)
            return
        await inter.response.send_message(embed=build_balance_embed(member))

    @commands.slash_command(name="baltop", description="Топ участников по монетам")
    async def baltop(self, inter: disnake.ApplicationCommandInteraction):
        await inter.response.send_message(embed=build_baltop_embed())

    @commands.slash_command(name="shop", description="Магазин: роли и опрос за монеты")
    async def shop(self, inter: disnake.ApplicationCommandInteraction):
        await inter.response.send_message(
            embed=build_shop_embed(get_balance(inter.author.id)), view=ShopView(), ephemeral=True
        )

    # ---------- Префіксні команди ----------
    @commands.command(name="balance", aliases=["bal", "money"])
    async def balance_prefix(self, ctx: commands.Context, member: disnake.Member = None):
        """Баланс: !balance або !balance @user"""
        member = member or ctx.author
        if member.bot:
            await ctx.send("❌ У ботов нет баланса.")
            return
        await ctx.send(embed=build_balance_embed(member))

    @commands.command(name="baltop", aliases=["richest"])
    async def baltop_prefix(self, ctx: commands.Context):
        """Топ багатіїв: !baltop"""
        await ctx.send(embed=build_baltop_embed())


def setup(bot: commands.Bot):
    bot.add_cog(EconomyCog(bot))
