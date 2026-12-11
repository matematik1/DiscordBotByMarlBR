import random
import asyncio
import disnake
from utils import duel_core
from ..helpers import DuelInviteView, GIFS_DUEL_START, GIFS_DUEL_SHOOT

async def handle_shootout(inter: disnake.ApplicationCommandInteraction, opponent: disnake.Member, bet: int = 0):
    if opponent.id == inter.author.id:
        await inter.response.send_message("❌ You cannot duel yourself!", ephemeral=True)
        return

    vs_bot = opponent.bot
    if vs_bot and not duel_core.can_challenge_bot(inter.author, opponent, inter.bot.user):
        await inter.response.send_message("❌ You cannot duel bots!", ephemeral=True)
        return

    err = duel_core.validate_bet(bet) or duel_core.check_balances(inter.author, opponent, bet)
    if err:
        await inter.response.send_message(err, ephemeral=True)
        return

    invite_view = DuelInviteView(challenger=inter.author, opponent=opponent)
    embed = disnake.Embed(
        title="⚔️ Western Shootout Challenge!",
        description=(
            f"{opponent.mention}, you have been challenged to a **Western Shootout** by {inter.author.mention}!\n\n"
            "> Click **Accept Duel** below to draw your revolvers."
        ),
        color=disnake.Color.gold()
    )
    embed.add_field(name="Ставка", value=duel_core.bet_text(bet), inline=False)
    embed.set_thumbnail(url=inter.author.display_avatar.url)
    embed.set_footer(text="Challenge expires in 45 seconds.")

    if vs_bot:
        await inter.response.send_message(content=opponent.mention, embed=embed)
    else:
        await inter.response.send_message(content=opponent.mention, embed=embed, view=invite_view)

    if not vs_bot:  # бот у тестовій дуелі приймає виклик автоматично
        timed_out = await invite_view.wait()
        if timed_out or not invite_view.accepted:
            return

    # Ставки знімаємо в момент прийняття: перевіряємо баланс ще раз
    err = duel_core.escrow(inter.author, opponent, bet)
    if err:
        await inter.edit_original_response(content=err, embed=None, view=None)
        return

    # Анимация дуэли
    anim_embed = disnake.Embed(
        title="🤠 Duel Started! Draw!",
        description=f"**{inter.author.display_name}** and **{opponent.display_name}** step 10 paces apart...",
        color=disnake.Color.dark_gray()
    )
    anim_embed.set_image(url=random.choice(GIFS_DUEL_START))
    await inter.edit_original_response(content=None, embed=anim_embed, view=None)

    await asyncio.sleep(3.5)

    winner = random.choice([inter.author, opponent])
    loser = opponent if winner.id == inter.author.id else inter.author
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

    await inter.edit_original_response(embed=final_embed)