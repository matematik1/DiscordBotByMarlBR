import disnake

from utils.commands.adm.subcom.money_cmd import build_money_embed
from utils.economy.admin_money import MoneyInputError, apply_admin_money


async def handle_give_money(inter: disnake.ApplicationCommandInteraction, user: disnake.Member, amount: int):
    """amount > 0 — видати, amount < 0 — забрати."""
    try:
        result = apply_admin_money(user.id, amount, username=user.display_name)
    except MoneyInputError as e:
        await inter.response.send_message(f"❌ {e}", ephemeral=True)
        return
    await inter.response.send_message(embed=build_money_embed(user, result))


async def handle_take_money(inter: disnake.ApplicationCommandInteraction, user: disnake.Member, amount: int):
    if amount <= 0:
        await inter.response.send_message("❌ Amount of coins must be greater than 0!", ephemeral=True)
        return
    await handle_give_money(inter, user, -amount)
