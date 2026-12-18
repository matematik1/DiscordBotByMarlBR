"""Команда /idea (слеш із модальним вікном) та !idea <текст> (префікс): ідеї для бота летять в окремий канал."""
import disnake
from disnake.ext import commands

from .helpers import IDEA_MAX_LEN, IDEA_MIN_LEN, IdeaApproveView, cooldown_left, submit_idea


class IdeaModal(disnake.ui.Modal):
    def __init__(self, bot: commands.Bot):
        self.bot = bot
        super().__init__(
            title="Идея для бота",
            custom_id="idea_modal",
            components=[
                disnake.ui.TextInput(
                    label="Твоя идея",
                    custom_id="idea_text",
                    style=disnake.TextInputStyle.paragraph,
                    min_length=IDEA_MIN_LEN,
                    max_length=IDEA_MAX_LEN,
                    placeholder="Что добавить или улучшить в боте?",
                )
            ],
        )

    async def callback(self, inter: disnake.ModalInteraction):
        msg = await submit_idea(self.bot, inter.author, inter.text_values["idea_text"])
        await inter.response.send_message(msg, ephemeral=True)


class IdeaCog(commands.Cog):
    """Предложения для бота."""

    def __init__(self, bot: commands.Bot):
        self.bot = bot

    async def cog_load(self):
        # View створюється тут, коли цикл подій уже працює (в __init__ це падає: no running event loop)
        self.bot.add_view(IdeaApproveView())

    @commands.slash_command(name="idea", description="Предложить идею для бота")
    async def idea(self, inter: disnake.ApplicationCommandInteraction):
        left = cooldown_left(inter.author.id)
        if left:
            await inter.response.send_message(f"⏳ Подожди {left} сек. перед следующей идеей.", ephemeral=True)
            return
        await inter.response.send_modal(IdeaModal(self.bot))

    @commands.command(name="idea", aliases=["idea_bot", "suggest"])
    async def idea_prefix(self, ctx: commands.Context, *, text: str = ""):
        """Предложить идею для бота: !idea <текст>"""
        if not text.strip():
            await ctx.send("Напиши идею после команды: `!idea <текст>` (или используй `/idea`).")
            return
        msg = await submit_idea(self.bot, ctx.author, text)
        await ctx.send(msg, delete_after=15)
        if msg.startswith("✅"):
            try:
                await ctx.message.delete()
            except disnake.HTTPException:
                pass


def setup(bot: commands.Bot):
    bot.add_cog(IdeaCog(bot))
