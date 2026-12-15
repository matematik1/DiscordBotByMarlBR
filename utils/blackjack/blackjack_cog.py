"""Блекджек: /blackjack <ставка> (слеш) та !blackjack <ставка> (префікс). Гра картинками, кнопки під повідомленням."""
import asyncio
import logging

import disnake
from disnake.ext import commands

from utils.config import BLACKJACK_DECKS, BLACKJACK_MAX_BET, BLACKJACK_MIN_BET
from utils.economy.currency import fmt_money
from utils.storage import add_user_money, get_user_money, try_spend_money
from . import game_flow as flow
from .logic import DONE, Game
from .views import BlackjackView

log = logging.getLogger(__name__)

RULES_TEXT = (
    f"Ставка от **{BLACKJACK_MIN_BET}** до **{BLACKJACK_MAX_BET}** монет. Наберите больше дилера, но не больше 21.\n"
    "• Блэкджек (туз + 10 с двух карт) платит **3:2**, ничья возвращает ставку.\n"
    "• Дилер берёт карты до 17 и останавливается на любом 17.\n"
    "• **Удвоить** (две первые карты), **Сплит** (пара одинаковых карт), **Страховка** (когда у дилера туз, "
    "стоит половину ставки, платит 2:1), **Сдаться** (вернуть половину ставки, только первым действием)."
)


class BlackjackCog(commands.Cog):
    """Блэкджек со ставками в монетах."""

    def __init__(self, bot: commands.Bot):
        self.bot = bot
        self.active: dict[int, Game] = {}      # user_id -> гра (одна гра на гравця)

    def cog_unload(self):
        """При перезавантаженні бота повертаємо ставки незавершених ігор."""
        for user_id, game in list(self.active.items()):
            add_user_money(user_id, game.invested)
        self.active.clear()

    # ---------- спільна логіка ----------
    def _check_start(self, member: disnake.Member, bet: int) -> str | None:
        if bet < BLACKJACK_MIN_BET or bet > BLACKJACK_MAX_BET:
            return f"❌ Ставка должна быть от {BLACKJACK_MIN_BET} до {BLACKJACK_MAX_BET} монет."
        if member.id in self.active:
            return "❌ У вас уже идёт игра в блэкджек. Закончите её."
        if int(get_user_money(member.id).get("money", 0)) < bet:
            return f"❌ Не хватает монет для ставки {fmt_money(bet)}."
        return None

    async def _play(self, member: disnake.Member, bet: int, send, partial_of) -> None:
        """send(**kw) -> Message: показує/редагує стартове повідомлення; partial_of(message) -> PartialMessage."""
        # Реєструємо гру до першого await, щоб дві швидкі команди не створили дві гри
        game = Game(member.id, bet, decks=BLACKJACK_DECKS)
        self.active[member.id] = game
        if not try_spend_money(member.id, bet, member.display_name):
            self.active.pop(member.id, None)
            await send(content="❌ Не хватает монет для ставки.")
            return
        view = BlackjackView(game, member, self.active)
        try:
            deal = await flow.render_deal_gif(game)
            if deal:
                gif, duration = deal
                embed = disnake.Embed(title="🃏 Блэкджек: раздача карт...", color=disnake.Color.from_rgb(30, 120, 80))
                embed.set_image(url=f"attachment://{gif.filename}")
                embed.set_author(name=member.display_name, icon_url=member.display_avatar.url)
                message = partial_of(await send(embed=embed, file=gif))
                await asyncio.sleep(duration + 0.3)
                view.message = message
            else:
                png = await flow.render_png(game)
                first = await send(embed=disnake.Embed(title="🃏 Блэкджек"), file=png)
                view.message = partial_of(first)
            if game.phase == DONE:        # блекджек у когось одразу
                await view.finish()
                return
            status = "🛡️ У дилера туз. Хотите страховку?" if game.phase == "insurance" else None
            await view.refresh(status)
        except Exception:
            log.exception("blackjack: не вдалось почати гру")
            if view.message is None:
                self.active.pop(member.id, None)
                add_user_money(member.id, game.invested, member.display_name)
                await send(content="⚠️ Не удалось начать игру. Ставка возвращена.")
            else:
                await view.abort("⚠️ Не удалось начать игру. Ставка возвращена.")

    def _partial_message(self, channel, channel_id: int, message_id: int) -> disnake.PartialMessage:
        """PartialMessage для редагування ботом. Якщо канал не в кеші (PartialMessageable без типу),
        підставляємо канал із явним типом, інакше disnake кидає TypeError."""
        usable = (disnake.TextChannel, disnake.VoiceChannel, disnake.StageChannel, disnake.Thread)
        if not isinstance(channel, usable):
            channel = self.bot.get_partial_messageable(channel_id, type=disnake.ChannelType.text)
        return channel.get_partial_message(message_id)

    # ---------- слеш ----------
    @commands.slash_command(name="blackjack", description=f"Блэкджек: ставка {BLACKJACK_MIN_BET}-{BLACKJACK_MAX_BET} монет")
    @commands.guild_only()
    async def blackjack(
        self,
        inter: disnake.ApplicationCommandInteraction,
        bet: int = commands.Param(description=f"Ставка в монетах ({BLACKJACK_MIN_BET}-{BLACKJACK_MAX_BET})",
                                  ge=BLACKJACK_MIN_BET, le=BLACKJACK_MAX_BET),
    ):
        error = self._check_start(inter.author, bet)
        if error:
            await inter.response.send_message(error, ephemeral=True)
            return
        await inter.response.defer()

        async def send(**kw):
            return await inter.edit_original_response(**kw)

        def partial_of(message):
            return self._partial_message(inter.channel, inter.channel_id, message.id)

        await self._play(inter.author, bet, send, partial_of)

    # ---------- префікс ----------
    @commands.command(name="blackjack", aliases=["bj", "блэкджек", "блекджек"])
    @commands.guild_only()
    async def blackjack_prefix(self, ctx: commands.Context, bet: int = None):
        """Блэкджек: !blackjack <ставка>"""
        if bet is None:
            await ctx.send(embed=disnake.Embed(title="🃏 Блэкджек", description=RULES_TEXT + "\n\nИграть: `!blackjack <ставка>`",
                                               color=disnake.Color.from_rgb(30, 120, 80)))
            return
        error = self._check_start(ctx.author, bet)
        if error:
            await ctx.send(error)
            return
        sent: list[disnake.Message] = []

        async def send(**kw):
            if not sent:
                sent.append(await ctx.send(**kw))
            else:
                await sent[0].edit(**kw)
            return sent[0]

        await self._play(ctx.author, bet, send, lambda m: m)

    @blackjack_prefix.error
    async def blackjack_prefix_error(self, ctx: commands.Context, error):
        if isinstance(error, commands.BadArgument):
            await ctx.send(f"❌ Укажите ставку числом: `!blackjack {BLACKJACK_MIN_BET}`.")
        elif not isinstance(error, commands.NoPrivateMessage):
            raise error


def setup(bot: commands.Bot):
    bot.add_cog(BlackjackCog(bot))
