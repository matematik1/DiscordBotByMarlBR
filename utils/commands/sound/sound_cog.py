import disnake
from disnake.ext import commands
from utils.help import build_section_embed

from .subcom.user_sound_cmd import handle_sound_menu, handle_play_named
from .subcom.stop_cmd import handle_stop_sound


class SoundCog(commands.Cog):
    """Prefix sound commands: !sound / !s."""

    def __init__(self, bot: commands.Bot):
        self.bot = bot

    @commands.command(name="sound", aliases=["s"])
    async def sound(self, ctx: commands.Context, action: str = None, *args):
        if not action:
            await handle_sound_menu(ctx, self.bot)
            return

        action_l = action.casefold()

        if action_l in ("help", "h"):
            await ctx.send(embed=build_section_embed("sound", ctx.author))
            return

        if action_l in ("stop", "leave", "dc"):
            await handle_stop_sound(ctx)
            return

        if action_l in ("play", "p"):
            if not args:
                await ctx.send("❌ Usage: `!sound play <name>`")
                return
            await handle_play_named(ctx, self.bot, " ".join(args))
            return

        await handle_play_named(
            ctx,
            self.bot,
            " ".join((action, *args)),
        )


def setup(bot: commands.Bot):
    bot.add_cog(SoundCog(bot))
