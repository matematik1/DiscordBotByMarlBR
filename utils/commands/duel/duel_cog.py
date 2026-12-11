import disnake
from disnake.ext import commands
from utils.help import build_section_embed

from .subcom.shootout_cmd import handle_shootout
from .subcom.roulette_cmd import handle_roulette
from utils import duel_core

class DuelCog(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot

    @commands.command(name="duel", aliases=["du"])
    async def duel(self, ctx: commands.Context, *args: str):
        # 1. Довідка
        if not args or args[0].lower() in ("help", "h"):
            await ctx.send(embed=build_section_embed("duel", ctx.author))
            return

        mode = args[0].lower()

        # 2. Рейтинг і статистика: !duel top, !duel stats [@user]
        if mode in ("top", "t"):
            await ctx.send(embed=duel_core.build_top_embed())
            return
        if mode in ("stats", "s"):
            target = ctx.message.mentions[0] if ctx.message.mentions else ctx.author
            await ctx.send(embed=duel_core.build_stats_embed(target))
            return

        # 3. Ставка: перше ціле число в аргументах (0 = без ставки)
        bet = 0
        for a in args:
            if a.isdigit():
                bet = int(a)
                break

        opponent = ctx.message.mentions[0] if ctx.message.mentions else None
        if not opponent:
            await ctx.send("❌ Укажите соперника: `!duel @user [ставка]`, `!duel r @user [ставка]`, `!duel top`.")
            return

        # 4. Російська рулетка: !duel r @user [ставка]; інакше shootout: !duel @user [ставка]
        if mode in ("r", "roulette"):
            await handle_roulette(ctx, opponent, bet)
        else:
            await handle_shootout(ctx, opponent, bet)

def setup(bot: commands.Bot):
    bot.add_cog(DuelCog(bot))