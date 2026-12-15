import disnake
from disnake.ext import commands

from utils.economy.admin_money import MoneyInputError, apply_admin_money
from utils.economy.currency import currency_name, fmt_money


def build_money_embed(user: disnake.Member, result) -> disnake.Embed:
    if result.applied >= 0:
        title, color = "💰 Coins Granted", disnake.Color.green()
        action = f"Successfully granted **{fmt_money(result.applied)}** to {user.mention}!"
    else:
        title, color = "💸 Coins Removed", disnake.Color.red()
        action = f"Successfully removed **{fmt_money(-result.applied)}** from {user.mention}!"
    if result.clamped:
        action += f"\n⚠️ Requested {fmt_money(abs(result.requested))}, but balance cannot go below 0."
    return disnake.Embed(
        title=title,
        description=(
            f"{action}\n\n"
            f"• **Before:** `{result.before}`\n"
            f"• **{currency_name()} balance:** `{result.after}`"
        ),
        color=color,
    )


async def handle_give_money(ctx: commands.Context, user: disnake.Member, amount: int):
    """amount > 0 — видати, amount < 0 — забрати."""
    try:
        result = apply_admin_money(user.id, amount, username=user.display_name)
    except MoneyInputError as e:
        await ctx.send(f"❌ {e}")
        return
    await ctx.send(embed=build_money_embed(user, result))


async def handle_take_money(ctx: commands.Context, user: disnake.Member, amount: int):
    """Забрати монети: amount — додатне число (скільки забрати)."""
    if amount <= 0:
        await ctx.send("❌ Amount of coins must be greater than 0!")
        return
    await handle_give_money(ctx, user, -amount)
