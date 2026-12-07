"""Економіка: баланс, топ, переказ, магазин, монети за текст і зняття тимчасових ролей."""
import random
import time

import disnake
from disnake.ext import commands, tasks

from utils.config import (
    TEXT_COIN_CHOICES, TEXT_COIN_COOLDOWN, TEXT_COIN_DAILY_CAP,
    TEXT_COIN_MIN_LENGTH, TEXT_COIN_WEIGHTS,
)
from utils.event.dle.storage import current_date
from utils.storage import add_user_money, get_money_top_users, try_spend_money
from .currency import fmt_money, resolve_currency_symbol
from .helpers import build_balance_embed, build_shop_embed, get_balance
from .state import pop_expired_roles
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


async def do_transfer(sender: disnake.Member, target: disnake.Member, amount: int) -> str:
    """Переказ монет. Повертає текст відповіді (успіх або причина відмови)."""
    if target.bot or target.id == sender.id:
        return "❌ Нельзя переводить монеты себе или ботам."
    if amount < 1:
        return "❌ Сумма должна быть больше нуля."
    if not try_spend_money(sender.id, amount, sender.display_name):
        return f"❌ Не хватает монет. У вас {fmt_money(get_balance(sender.id))}."
    add_user_money(target.id, amount, target.display_name)
    return f"💸 {sender.mention} перевел {fmt_money(amount)} участнику {target.mention}."


class EconomyCog(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot
        self._text_cooldowns: dict[int, float] = {}       # user_id -> час останнього нарахування
        self._text_earned: dict[int, tuple[str, int]] = {}  # user_id -> (дата, зароблено за добу)

    async def cog_load(self):
        self.expire_roles_loop.start()

    def cog_unload(self):
        self.expire_roles_loop.cancel()

    @commands.Cog.listener()
    async def on_ready(self):
        # Шукаємо кастомне емодзі валюти серед емодзі сервера
        resolve_currency_symbol(self.bot)

    # ---------- Монети за текст ----------
    @commands.Cog.listener()
    async def on_message(self, message: disnake.Message):
        """0-2 монети за повідомлення від 10 символів (кулдаун і добовий ліміт з config)."""
        if message.author.bot or message.guild is None:
            return
        if message.content.startswith(("!", "/", ".", "https:")):
            return
        if len(message.content.replace(" ", "")) < TEXT_COIN_MIN_LENGTH:
            return

        user_id = message.author.id
        now = time.time()
        if now - self._text_cooldowns.get(user_id, 0) < TEXT_COIN_COOLDOWN:
            return
        self._text_cooldowns[user_id] = now

        today = current_date()
        day, earned = self._text_earned.get(user_id, (today, 0))
        if day != today:
            earned = 0
        if earned >= TEXT_COIN_DAILY_CAP:
            return

        reward = random.choices(TEXT_COIN_CHOICES, weights=TEXT_COIN_WEIGHTS)[0]
        reward = min(reward, TEXT_COIN_DAILY_CAP - earned)
        self._text_earned[user_id] = (today, earned + reward)
        if reward > 0:
            add_user_money(user_id, reward, message.author.display_name)

    # ---------- Зняття тимчасових ролей ----------
    @tasks.loop(minutes=10)
    async def expire_roles_loop(self):
        for entry in pop_expired_roles():
            guild = self.bot.get_guild(entry["guild_id"])
            role = guild.get_role(entry["role_id"]) if guild else None
            if guild is None or role is None:
                continue
            try:
                member = guild.get_member(entry["user_id"]) or await guild.fetch_member(entry["user_id"])
                await member.remove_roles(role, reason="Срок роли из магазина истек")
            except disnake.NotFound:
                pass  # учасник вийшов із сервера
            except (disnake.Forbidden, disnake.HTTPException) as exc:
                print(f"[Shop] Не удалось снять роль {role.id} с {entry['user_id']}: {exc!r}")

    @expire_roles_loop.before_loop
    async def before_expire_roles_loop(self):
        await self.bot.wait_until_ready()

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

    @commands.slash_command(name="pay", description="Перевести монеты другому участнику")
    async def pay(
        self,
        inter: disnake.ApplicationCommandInteraction,
        user: disnake.Member = commands.Param(description="Кому перевести"),
        amount: int = commands.Param(description="Сколько монет", ge=1),
    ):
        text = await do_transfer(inter.author, user, amount)
        await inter.response.send_message(text, ephemeral=text.startswith("❌"))

    @commands.slash_command(name="shop", description="Магазин: роли, опрос, буст опыта, смена ника")
    async def shop(self, inter: disnake.ApplicationCommandInteraction):
        await inter.response.send_message(
            embed=build_shop_embed(inter.author.id), view=ShopView(inter.author.id), ephemeral=True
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

    @commands.command(name="pay", aliases=["give"])
    async def pay_prefix(self, ctx: commands.Context, member: disnake.Member, amount: int):
        """Переказ монет: !pay @user 100"""
        await ctx.send(await do_transfer(ctx.author, member, amount))

    @commands.command(name="shop", aliases=["store"])
    async def shop_prefix(self, ctx: commands.Context):
        """Магазин: !shop (меню працює лише для автора команди)"""
        await ctx.send(embed=build_shop_embed(ctx.author.id), view=ShopView(ctx.author.id, owner_id=ctx.author.id))

    @commands.command(name="baltop", aliases=["richest"])
    async def baltop_prefix(self, ctx: commands.Context):
        """Топ багатіїв: !baltop"""
        await ctx.send(embed=build_baltop_embed())


def setup(bot: commands.Bot):
    bot.add_cog(EconomyCog(bot))
