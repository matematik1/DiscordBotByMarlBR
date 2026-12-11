"""Команди тижневих квестів: /quests (слеш) і !quests (префікс)."""
import logging

import disnake
from disnake.ext import commands, tasks

from utils.config import QUEST_TOP_ROLE_ID
from . import core
from .embeds import build_quests_embed, build_top_embed

log = logging.getLogger(__name__)


class QuestsCog(commands.Cog):
    """Тижневі квести, очки активності та топ."""

    def __init__(self, bot: commands.Bot):
        self.bot = bot
        self.role_loop.start()

    def cog_unload(self):
        self.role_loop.cancel()

    @commands.slash_command(name="quests", description="Квесты недели и топ активности")
    async def quests(self, inter: disnake.ApplicationCommandInteraction,
                     section: str = commands.Param("my", name="section", description="Что показать",
                                                   choices={"Мои квесты": "my", "Топ недели": "top"})):
        embed = build_top_embed() if section == "top" else build_quests_embed(inter.author.id, inter.author.display_name)
        await inter.response.send_message(embed=embed)

    @commands.command(name="quests", aliases=["quest", "квесты"])
    async def quests_prefix(self, ctx: commands.Context, section: str = "my"):
        """Квесты недели: !quests, топ: !quests top"""
        if section.lower() in ("top", "топ"):
            await ctx.send(embed=build_top_embed())
        else:
            await ctx.send(embed=build_quests_embed(ctx.author.id, ctx.author.display_name))

    # ---------- Необовʼязкова роль-титул для топ-3 минулого тижня ----------
    @tasks.loop(minutes=30)
    async def role_loop(self):
        if not QUEST_TOP_ROLE_ID:
            return
        winners = {int(r["user_id"]) for r in (core.get_last_week_top() or {}).get("top", [])}
        for guild in self.bot.guilds:
            role = guild.get_role(QUEST_TOP_ROLE_ID)
            if role is None:
                continue
            try:
                for m in list(role.members):
                    if m.id not in winners:
                        await m.remove_roles(role, reason="Квесты: не в топ-3 прошлой недели")
                for uid in winners:
                    m = guild.get_member(uid)
                    if m and role not in m.roles:
                        await m.add_roles(role, reason="Квесты: топ-3 прошлой недели")
            except disnake.HTTPException:
                log.exception("Квести: не вдалося синхронізувати роль топу")

    @role_loop.before_loop
    async def before_role_loop(self):
        await self.bot.wait_until_ready()


def setup(bot: commands.Bot):
    bot.add_cog(QuestsCog(bot))
