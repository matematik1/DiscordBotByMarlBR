import random
import asyncio
import disnake
from disnake.ext import commands
from utils import duel_core
from ..helpers import DuelInviteView, GIFS_DUEL_START, GIFS_DUEL_SHOOT

async def handle_shootout(ctx: commands.Context, opponent: disnake.Member, bet: int = 0):
    if opponent.id == ctx.author.id:
        await ctx.send("❌ You cannot duel yourself!")
        return

    vs_bot = opponent.bot
    if vs_bot and not duel_core.can_challenge_bot(ctx.author, opponent, ctx.bot.user):
        await ctx.send("❌ You cannot duel bots!")
        return

    err = duel_core.validate_bet(bet) or duel_core.check_balances(ctx.author, opponent, bet)
    if err:
        await ctx.send(err)
        return

    invite_view = DuelInviteView(challenger=ctx.author, opponent=opponent)
    embed = disnake.Embed(
        title="⚔️ Western Shootout Challenge!",
        description=(
            f"{opponent.mention}, you have been challenged to a **Western Shootout** by {ctx.author.mention}!\n\n"
            "> Click **Accept Duel** below to draw your revolvers."
        ),
        color=disnake.Color.gold()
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

    anim_embed = disnake.Embed(
        title="🤠 Duel Started! Draw!",
        description=f"**{ctx.author.display_name}** and **{opponent.display_name}** step 10 paces apart...",
        color=disnake.Color.dark_gray()
    )
    anim_embed.set_image(url=random.choice(GIFS_DUEL_START))
    await msg.edit(content=None, embed=anim_embed, view=None)

    await asyncio.sleep(3.5)

    winner = random.choice([ctx.author, opponent])
    loser = opponent if winner.id == ctx.author.id else ctx.author
    duel_core.settle(winner, loser, bet)

    final_embed = disnake.Embed(
        title="💥 Quickdraw Result!",
        description=(
            f"**{winner.mention}** drew faster and hit the mark!\n\n"
            f"🏆 **Winner:** {winner.mention}\n"
            f"💀 **Fallen:** {loser.mention}"
            + duel_core.payout_text(bet, vs_bot)
        ),
        color=disnake.Color.green()
    )
    final_embed.set_image(url=random.choice(GIFS_DUEL_SHOOT))
    final_embed.set_footer(text="Honor restored on the battlefield.")

    await msg.edit(embed=final_embed)