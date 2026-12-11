"""Панель /daily з кнопками. Кнопки викликають вже наявні системи: картки, колесо, DLE."""
import disnake
from disnake.ui import View

from utils.cards.helpers import open_daily, play_open_animation
from utils.cards.views import ResultView
from utils.config import DAILY_PANEL_TIMEOUT
from utils.event.dle.views import DLEGuessModal
from utils.wheel.helpers import play_spin_animation, spin_wheel
from .helpers import build_panel_embed, claim_all_bonus, describe_bonus, get_activities


class DailyView(View):
    """Панель власника: виконані активності стають неактивними кнопками з ✅."""

    def __init__(self, member: disnake.Member):
        super().__init__(timeout=DAILY_PANEL_TIMEOUT)
        self.member = member
        self.message: disnake.Message | None = None
        self.sync_buttons()

    def sync_buttons(self) -> None:
        done = {a.key: a.done for a in get_activities(self.member.id)}
        for button, key, label in ((self.card_btn, "card", "Карточка"), (self.wheel_btn, "wheel", "Колесо"),
                                   (self.dle_btn, "dle", "DLE")):
            button.disabled = done[key]
            button.label = f"{label} ✅" if done[key] else label

    async def interaction_check(self, inter: disnake.MessageInteraction) -> bool:
        if inter.author.id != self.member.id:
            await inter.response.send_message("Это панель другого игрока. Откройте свою: `/daily`.", ephemeral=True)
            return False
        return True

    async def refresh(self, inter: disnake.MessageInteraction) -> None:
        """Видає бонус (якщо все виконано) і оновлює саму панель."""
        bonus = claim_all_bonus(self.member)
        self.sync_buttons()
        await inter.message.edit(embed=build_panel_embed(self.member, bonus=bonus), view=self)
        if bonus:
            await inter.followup.send(describe_bonus(bonus))

    @disnake.ui.button(emoji="🃏", label="Карточка", style=disnake.ButtonStyle.primary, row=0)
    async def card_btn(self, button: disnake.ui.Button, inter: disnake.MessageInteraction):
        await inter.response.send_message(embed=disnake.Embed(title="⏳ Открываем...", color=disnake.Color.dark_grey()))
        reply = await open_daily(inter.author)
        if reply.text:
            await inter.edit_original_response(content=reply.text, embed=None)
        else:
            view = ResultView(inter.author.id, inter.author, {c.hero_id for c in reply.cards}, reply.premium)
            view.message = await play_open_animation(lambda **kw: inter.edit_original_response(**kw), reply, view)
        await self.refresh(inter)

    @disnake.ui.button(emoji="🎡", label="Колесо", style=disnake.ButtonStyle.primary, row=0)
    async def wheel_btn(self, button: disnake.ui.Button, inter: disnake.MessageInteraction):
        await inter.response.send_message(embed=disnake.Embed(title="🎡 Крутим колесо...", color=disnake.Color.dark_grey()))
        reply = spin_wheel(inter.author)
        if reply.text:
            await inter.edit_original_response(content=reply.text, embed=None)
        else:
            await play_spin_animation(lambda **kw: inter.edit_original_response(**kw), reply)
        await self.refresh(inter)

    @disnake.ui.button(emoji="🎯", label="DLE", style=disnake.ButtonStyle.primary, row=0)
    async def dle_btn(self, button: disnake.ui.Button, inter: disnake.MessageInteraction):
        # Модальне вікно DLE саме нічого не знає про панель, тому прогрес оновлює кнопка «Обновить»
        await inter.response.send_modal(DLEGuessModal())

    @disnake.ui.button(emoji="🔄", label="Обновить", style=disnake.ButtonStyle.secondary, row=1)
    async def refresh_btn(self, button: disnake.ui.Button, inter: disnake.MessageInteraction):
        bonus = claim_all_bonus(self.member)
        self.sync_buttons()
        await inter.response.edit_message(embed=build_panel_embed(self.member, bonus=bonus), view=self)
        if bonus:
            await inter.followup.send(describe_bonus(bonus))

    async def on_timeout(self):
        for child in self.children:
            child.disabled = True
        if self.message:
            try:
                await self.message.edit(view=self)
            except disnake.HTTPException:
                pass
