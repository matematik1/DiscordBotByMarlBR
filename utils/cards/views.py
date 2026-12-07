"""Інтерфейс карток: сторінки колекції та підтвердження продажу дублікатів."""
import disnake

from utils.config import CARD_PACK_PRICE, CARD_PREMIUM_PRICE
from utils.economy.currency import fmt_money
from utils.economy.helpers import final_price
from .helpers import (
    build_collection, duplicates_value, open_pack, play_open_animation, sell_all_duplicates,
)


class _OwnerView(disnake.ui.View):
    """Базовий view: кнопки працюють лише для того, хто викликав команду."""

    def __init__(self, owner_id: int, timeout: float = 120):
        super().__init__(timeout=timeout)
        self.owner_id = owner_id
        self.message: disnake.Message | None = None

    async def interaction_check(self, inter: disnake.MessageInteraction) -> bool:
        if inter.author.id != self.owner_id:
            await inter.response.send_message("❌ Это не ваше меню. Вызовите свою команду.", ephemeral=True)
            return False
        return True

    async def on_timeout(self):
        for child in self.children:
            child.disabled = True
        if self.message:
            try:
                await self.message.edit(view=self)
            except disnake.HTTPException:
                pass


class CollectionView(_OwnerView):
    """Листання колекції кнопками ◀ ▶."""

    def __init__(self, owner_id: int, member: disnake.Member, pages: int):
        super().__init__(owner_id)
        self.member = member
        self.page = 0
        self.pages = pages
        self._sync()

    def _sync(self):
        self.prev_btn.disabled = self.page <= 0
        self.next_btn.disabled = self.page >= self.pages - 1

    async def _show(self, inter: disnake.MessageInteraction):
        await inter.response.defer()  # малювання альбому може зайняти більше секунди
        embed, file, self.pages = await build_collection(self.member, self.page)
        self._sync()
        await inter.edit_original_response(embed=embed, file=file, attachments=[], view=self)

    @disnake.ui.button(label="◀", style=disnake.ButtonStyle.secondary)
    async def prev_btn(self, button: disnake.ui.Button, inter: disnake.MessageInteraction):
        self.page -= 1
        await self._show(inter)

    @disnake.ui.button(label="▶", style=disnake.ButtonStyle.secondary)
    async def next_btn(self, button: disnake.ui.Button, inter: disnake.MessageInteraction):
        self.page += 1
        await self._show(inter)


class SellView(_OwnerView):
    """Підтвердження продажу дублікатів (одна копія кожної картки залишається)."""

    def __init__(self, owner_id: int, member: disnake.Member, rarities: set[str] | None):
        super().__init__(owner_id, timeout=60)
        self.member = member
        self.rarities = rarities

    @disnake.ui.button(label="Продать", style=disnake.ButtonStyle.success, emoji="💰")
    async def confirm(self, button: disnake.ui.Button, inter: disnake.MessageInteraction):
        copies, coins = sell_all_duplicates(self.member, self.rarities)
        self.stop()
        text = f"💰 Продано дубликатов: **{copies}**, получено {fmt_money(coins)}." if copies \
            else "ℹ️ Дубликатов не осталось."
        await inter.response.edit_message(content=text, view=None)

    @disnake.ui.button(label="Отмена", style=disnake.ButtonStyle.secondary)
    async def cancel(self, button: disnake.ui.Button, inter: disnake.MessageInteraction):
        self.stop()
        await inter.response.edit_message(content="Отменено.", view=None)


def sell_prompt(user_id: int, rarities: set[str] | None) -> str | None:
    """Текст підтвердження або None, якщо продавати нічого."""
    copies, coins = duplicates_value(user_id, rarities)
    if not copies:
        return None
    return f"Продать **{copies}** дубликатов за {fmt_money(coins)}? По одной копии каждой карточки останется."


class ResultView(_OwnerView):
    """Кнопки під результатом паку: швидкий продаж дублікатів з цього паку та «відкрити ще»."""

    def __init__(self, owner_id: int, member: disnake.Member, hero_ids: set[int], premium: bool = False):
        super().__init__(owner_id, timeout=180)
        self.member = member
        self.hero_ids = hero_ids
        self.premium = premium
        _, coins = duplicates_value(owner_id, hero_ids=hero_ids)
        if coins:
            self.sell_btn.label = f"{coins} — Продать дубликаты"
        else:
            self.remove_item(self.sell_btn)  # дублікатів немає, кнопка не потрібна
        self.again_btn.label = f"{final_price(owner_id, CARD_PREMIUM_PRICE if premium else CARD_PACK_PRICE)} — Открыть ещё"

    @disnake.ui.button(style=disnake.ButtonStyle.success, emoji="💰", label="Продать")
    async def sell_btn(self, button: disnake.ui.Button, inter: disnake.MessageInteraction):
        copies, coins = sell_all_duplicates(self.member, hero_ids=self.hero_ids)
        self.remove_item(button)
        text = f"💰 Продано дубликатов: **{copies}**, получено {fmt_money(coins)}." if copies else "ℹ️ Дубликатов не осталось."
        await inter.response.edit_message(view=self)
        await inter.followup.send(text, ephemeral=True)

    @disnake.ui.button(style=disnake.ButtonStyle.primary, emoji="🎁", label="Открыть ещё")
    async def again_btn(self, button: disnake.ui.Button, inter: disnake.MessageInteraction):
        await inter.response.defer()
        reply = await open_pack(self.member, self.premium)
        if reply.text:
            await inter.followup.send(reply.text, ephemeral=True)
            return
        # Новий пак відкриваємо окремим повідомленням, щоб старий результат лишився
        message = await inter.followup.send(embed=disnake.Embed(title="⏳ Открываем пак...", color=disnake.Color.dark_grey()))
        view = ResultView(self.owner_id, self.member, {c.hero_id for c in reply.cards}, self.premium)
        view.message = await play_open_animation(lambda **kw: message.edit(**kw), reply, view)
