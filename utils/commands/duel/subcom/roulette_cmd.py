import random
import disnake
from disnake.ext import commands
from utils import duel_core
from ..helpers import DuelInviteView, RussianRouletteView, GIFS_ROULETTE_SPIN

async def handle_roulette(ctx: commands.Context, opponent: disnake.Member, bet: int = 0):
    if opponent.id == ctx.author.id:
        await ctx.send("❌ You cannot play Russian Roulette against yourself!")
        return

    vs_bot = opponent.bot
    if vs_bot and not duel_core.can_challenge_bot(ctx.author, opponent, ctx.bot.user):
        await ctx.send("❌ You cannot challenge bots!")
        return

    err = duel_core.validate_bet(bet) or duel_core.check_balances(ctx.author, opponent, bet)
    if err:
        await ctx.send(err)
        return

    invite_view = DuelInviteView(challenger=ctx.author, opponent=opponent)
    embed = disnake.Embed(
        title="🎰 Russian Roulette Challenge!",
        description=(
            f"{opponent.mention}, you have been challenged to **Russian Roulette** by {ctx.author.mention}!\n\n"
            "> ⚠️ **Warning:** The loser receives a 60-second server timeout!\n"
            "> Click **Accept Duel** below to spin the cylinder."
        ),
        color=disnake.Color.dark_red()
    )
    embed.add_field(name="Ставка", value=duel_core.bet_text(bet), inline=False)
    embed.set_thumbnail(url=ctx.author.display_avatar.url)
    embed.set_footer(text="Challenge expires in 45 seconds.")

    if vs_bot:
        msg = await ctx.send(content=opponent.mention, embed=embed)
    else:
        msg = await ctx.send(content=opponent.mention, embed=embed, view=invite_view)

    if not vs_bot:  # бот у тестовій дуелі приймає виклик автоматично
        timed_out = await invite_view.wait()
        if timed_out or not invite_view.accepted:
            return

    # Ставки знімаємо в момент прийняття: перевіряємо баланс ще раз
    err = duel_core.escrow(ctx.author, opponent, bet)
    if err:
        await msg.edit(content=err, embed=None, view=None)
        return

    roulette_view = RussianRouletteView(ctx.author, opponent, bet)
    r_embed = disnake.Embed(
        title="🎰 Russian Roulette Initiated!",
        description=(
            "The cylinder has been spun with **1 live round** in **6 chambers**.\n\n"
            f"🎲 Coin flip decided: **{roulette_view.turn.mention}** pulls first!\n"
            "> Click the **Pull Trigger** button when ready."
        ),
        color=disnake.Color.dark_red()
    )
    r_embed.set_image(url=random.choice(GIFS_ROULETTE_SPIN))
    await msg.edit(content=None, embed=r_embed, view=roulette_view)