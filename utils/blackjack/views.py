"""Кнопки гри: Взять, Стоп, Удвоить, Сплит, Сдаться, Страховка. Керувати може лише той, хто почав гру."""
import asyncio
import logging

import disnake

from utils.config import (BLACKJACK_DEALER_PAUSE, BLACKJACK_DELETE_AFTER, BLACKJACK_GIF_AFTER,
                          BLACKJACK_RESULT_PAUSE, BLACKJACK_TURN_TIMEOUT)
from utils.economy.currency import fmt_money
from utils.storage import get_user_money, try_spend_money
from . import game_flow as flow
from .logic import DONE, INSURANCE, Game, hand_value

log = logging.getLogger(__name__)


class BlackjackView(disnake.ui.View):
    def __init__(self, game: Game, member: disnake.Member, active_games: dict):
        super().__init__(timeout=BLACKJACK_TURN_TIMEOUT)
        self.game, self.member, self.active_games = game, member, active_games
        self.message: disnake.PartialMessage | None = None
        self.busy = False
        self.build_buttons()

    # ---------- кнопки ----------
    def balance(self) -> int:
        return int(get_user_money(self.member.id).get("money", 0))

    def build_buttons(self) -> None:
        self.clear_items()
        g, bal = self.game, self.balance()
        if g.phase == INSURANCE:
            self._add("🛡️ Страховка", disnake.ButtonStyle.primary, "insurance",
                      disabled=not g.can_insure() or bal < g.insurance_cost(), label_extra=f" ({g.insurance_cost()})")
            self._add("➡️ Без страховки", disnake.ButtonStyle.secondary, "decline")
            return
        self._add("🃏 Взять", disnake.ButtonStyle.success, "hit", disabled=not g.can_hit())
        self._add("✋ Стоп", disnake.ButtonStyle.danger, "stand")
        self._add("⏫ Удвоить", disnake.ButtonStyle.primary, "double", disabled=not g.can_double() or bal < g.hand.bet)
        if g.can_split():
            self._add("✂️ Сплит", disnake.ButtonStyle.primary, "split", disabled=bal < g.hand.bet)
        if g.can_surrender():
            self._add("🏳️ Сдаться", disnake.ButtonStyle.secondary, "surrender")

    def _add(self, label: str, style, action: str, disabled: bool = False, label_extra: str = "") -> None:
        button = disnake.ui.Button(label=label + label_extra, style=style, disabled=disabled, custom_id=f"bj:{action}")
        button.callback = self._make_callback(action)
        self.add_item(button)

    def _make_callback(self, action: str):
        async def callback(inter: disnake.MessageInteraction):
            await self.handle(inter, action)
        return callback

    # ---------- перевірки ----------
    async def interaction_check(self, inter: disnake.MessageInteraction) -> bool:
        if inter.author.id != self.game.owner_id:
            await inter.response.send_message("❌ Это чужая игра. Начните свою: `/blackjack`.", ephemeral=True)
            return False
        return True

    # ---------- хід ----------
    async def handle(self, inter: disnake.MessageInteraction, action: str) -> None:
        g = self.game
        if self.busy or g.phase == DONE:
            await inter.response.defer()
            return
        self.busy = True
        try:
            await inter.response.defer()
            status = None
            if action in ("double", "split", "insurance"):
                cost = g.extra_cost(action)
                if not try_spend_money(self.member.id, cost, self.member.display_name):
                    await inter.followup.send(f"❌ Не хватает монет: нужно ещё {fmt_money(cost)}.", ephemeral=True)
                    return
            if action == "hit" and g.can_hit():
                g.hit()
            elif action == "stand" and g.phase == "player":
                g.stand()
            elif action == "double" and g.can_double():
                g.double()
            elif action == "split" and g.can_split():
                g.split()
                status = "✂️ Пара разделена на две руки."
            elif action == "surrender" and g.can_surrender():
                g.surrender()
            elif action in ("insurance", "decline") and g.phase == INSURANCE:
                g.answer_insurance(action == "insurance")
                if action == "insurance":
                    status = "🛡️ Страховка принята."
            else:
                if action in ("double", "split", "insurance"):   # списали, а дія недоступна: вернём деньги
                    from utils.storage import add_user_money
                    add_user_money(self.member.id, g.extra_cost(action), self.member.display_name)
                return
            await self.refresh(status)
        except Exception:
            log.exception("blackjack: помилка ходу")
            await self.abort("⚠️ Что-то пошло не так, игра прервана. Ставка возвращена.")
        finally:
            self.busy = False

    async def refresh(self, status: str | None = None, timed_out: bool = False) -> None:
        """Перемальовує повідомлення: стан гри або фінал з виплатою та анімацією."""
        g = self.game
        if g.phase == DONE:
            await self.finish(timed_out)
            return
        self.build_buttons()
        file = await flow.render_png(g)
        embed = flow.build_embed(g, self.member, file.filename, status, self.balance())
        await self.message.edit(embed=embed, file=file, attachments=[], view=self)

    async def finish(self, timed_out: bool = False) -> None:
        """Кінець гри: виплата, потім показ: ходи дилера, фінальна картинка, GIF, прибирання GIF, видалення."""
        g = self.game
        self.stop()
        flow.pay_out(g, self.member)                 # гроші нараховуємо першими: далі лише показ
        self.active_games.pop(self.member.id, None)
        try:
            await self._outro(timed_out)
        except Exception:
            log.exception("blackjack: помилка показу фіналу")
        await asyncio.sleep(BLACKJACK_DELETE_AFTER)
        try:
            await self.message.delete()
        except disnake.HTTPException:                # уже видалене вручну або немає прав: не страшно
            pass

    async def _edit(self, embed: disnake.Embed, file: disnake.File) -> None:
        await self.message.edit(embed=embed, file=file, attachments=[], view=None)

    async def _outro(self, timed_out: bool) -> None:
        g, member = self.game, self.member
        # 1) дилер відкриває закриту карту, потім добирає по одній карті
        first = len(g.dealer) - len(g.dealer_drawn)
        for count, text in [(first, "🂠 Дилер открывает карту...")] + [
                (first + i + 1, "🃏 Дилер берёт карту...") for i in range(len(g.dealer_drawn))]:
            png = await flow.render_result_png(g, count)
            file = flow.png_file(png)
            await self._edit(flow.dealer_embed(g, member, file.filename, count, text), file)
            await asyncio.sleep(BLACKJACK_DEALER_PAUSE)
        # 2) фінальна картинка з усіма картами та результатом
        png = await flow.render_result_png(g, None, tags=True)
        status = "⏰ Время вышло: автоматический «Стоп»." if timed_out else None

        def final_embed(file: disnake.File) -> disnake.Embed:
            embed = flow.build_embed(g, member, file.filename, status)
            embed.description += f"\nДилер: {hand_value(g.dealer)[0]}"
            embed.set_footer(text=f"Баланс: {self.balance()} монет")
            return embed

        file = flow.png_file(png)
        await self._edit(final_embed(file), file)
        # 3) через 1-2 с GIF результату, потім GIF прибираємо (лишається картинка з результатом)
        gif = await flow.render_finish_gif(g)
        if gif:
            await asyncio.sleep(BLACKJACK_RESULT_PAUSE)
            gif_file, duration = gif
            await self._edit(final_embed(gif_file), gif_file)
            await asyncio.sleep(duration + BLACKJACK_GIF_AFTER)
            file = flow.png_file(png)
            await self._edit(final_embed(file), file)

    async def on_timeout(self) -> None:
        g = self.game
        if g.phase == DONE or self.message is None:
            return
        try:
            g.auto_stand()
            await self.finish(timed_out=True)
        except Exception:
            log.exception("blackjack: помилка таймауту")
            await self.abort("⚠️ Игра прервана. Ставка возвращена.")

    async def abort(self, text: str) -> None:
        """Аварійне завершення: повертаємо все, що гравець вніс, і закриваємо гру."""
        g = self.game
        if self.active_games.pop(self.member.id, None) is not None and g.phase != DONE:
            from utils.storage import add_user_money
            add_user_money(self.member.id, g.invested, self.member.display_name)
        self.stop()
        try:
            await self.message.edit(content=text, embed=None, attachments=[], view=None)
        except disnake.HTTPException:
            pass
