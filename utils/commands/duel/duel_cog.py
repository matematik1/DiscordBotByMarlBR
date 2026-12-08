import disnake
from disnake.ext import commands
from utils.help import build_section_embed

from .subcom.shootout_cmd import handle_shootout
from .subcom.roulette_cmd import handle_roulette

class DuelCog(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot

    @commands.command(name="duel", aliases=["du"])
    async def duel(self, ctx: commands.Context, mode_or_user: str = None, target: disnake.Member = None):
        # 1. Довідка
        if not mode_or_user or mode_or_user.lower() in ("help", "h"):
            await ctx.send(embed=build_section_embed("duel", ctx.author))
            return

        # 2. Російська рулетка: !duel r @user або !duel roulette @user
        if mode_or_user.lower() in ("r", "roulette"):
            opponent = target or (ctx.message.mentions[0] if ctx.message.mentions else None)
            if not opponent:
                await ctx.send("❌ You must mention an opponent: `!duel r <@user>`")
                return
            await handle_roulette(ctx, opponent)
            return

        # 3. Швидкий shootout: !duel @user
        opponent = target or (ctx.message.mentions[0] if ctx.message.mentions else None)
        if opponent:
            await handle_shootout(ctx, opponent)
            return

        await ctx.send("❌ Invalid format! Use `!duel <@user>` or `!duel r <@user>`.")

def setup(bot: commands.Bot):
    bot.add_cog(DuelCog(bot))