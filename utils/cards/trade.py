"""Обмін картками між гравцями: пропозиція 1 на 1 з підтвердженням кнопкою."""
import disnake

from utils.config import CARD_TRADE_TIMEOUT
from utils.economy.currency import fmt_money
from utils.storage import add_user_money, get_user_money, try_spend_money
from . import storage
from .data import CARDS, RARITY_EMOJI, RARITY_RU


def card_label(hero_id: int) -> str:
    card = CARDS[hero_id]
    return f"{RARITY_EMOJI[card.rarity]} **{card.name}** ({RARITY_RU[card.rarity]})"


def validate_offer(proposer_id: int, target_id: int, give: int, want: int, coins: int = 0) -> str | None:
    """Текст помилки або None, якщо пропозицію можна робити (перевірка до публікації)."""
    if proposer_id == target_id:
        return "❌ Нельзя меняться с самим собой."
    if storage.get_collection(proposer_id).get(give, 0) < 1:
        return f"❌ У вас нет карточки {CARDS[give].name} (foil не обмениваются)."
    if storage.get_collection(target_id).get(want, 0) < 1:
        return f"❌ У собеседника нет карточки {CARDS[want].name}."
    if coins and get_user_money(proposer_id).get("money", 0) < coins:
        return f"❌ Не хватает монет для доплаты {fmt_money(coins)}."
    return None


class TradeView(disnake.ui.View):
    """Кнопки «Принять»/«Отклонить» під пропозицією. Приймає лише адресат, скасувати може кожен з двох."""

    def __init__(self, proposer: disnake.Member, target: disnake.Member, give: int, want: int, coins: int = 0):
        super().__init__(timeout=CARD_TRADE_TIMEOUT)
        self.proposer, self.target, self.give, self.want, self.coins = proposer, target, give, want, coins
        self.message: disnake.Message | None = None

    def embed(self, status: str = "") -> disnake.Embed:
        embed = disnake.Embed(
            title="🔁 Обмен карточками",
            description=f"{self.proposer.mention} отдаёт {card_label(self.give)}\n"
                        f"{self.target.mention} отдаёт {card_label(self.want)}\n"
                        + (f"{self.proposer.mention} доплачивает {fmt_money(self.coins)}\n" if self.coins else "")
                        + f"\n{status or 'Ждём ответа.'}",
            color=disnake.Color.teal(),
        )
        embed.set_footer(text=f"Предложение действует {CARD_TRADE_TIMEOUT // 60} мин.")
        return embed

    async def _finish(self, inter: disnake.MessageInteraction | None, status: str) -> None:
        self.stop()
        if inter is not None:
            await inter.response.edit_message(embed=self.embed(status), view=None)
        elif self.message:
            await self.message.edit(embed=self.embed(status), view=None)

    @disnake.ui.button(label="Принять", style=disnake.ButtonStyle.success, emoji="✅")
    async def accept(self, button: disnake.ui.Button, inter: disnake.MessageInteraction):
        if inter.author.id != self.target.id:
            await inter.response.send_message("❌ Принять может только адресат.", ephemeral=True)
            return
        # Спочатку списуємо доплату, і якщо обмін не вдався, повертаємо її
        if self.coins and not try_spend_money(self.proposer.id, self.coins, self.proposer.display_name):
            await self._finish(inter, "❌ Обмен не удался: у предлагающего не хватает монет на доплату.")
            return
        ok = storage.swap_cards(self.proposer.id, self.give, self.target.id, self.want)
        if self.coins:
            if ok:
                add_user_money(self.target.id, self.coins, self.target.display_name)
            else:
                add_user_money(self.proposer.id, self.coins, self.proposer.display_name)
        await self._finish(inter, "✅ Обмен состоялся!" if ok else "❌ Обмен не удался: у кого-то уже нет нужной карточки.")

    @disnake.ui.button(label="Отклонить", style=disnake.ButtonStyle.danger, emoji="✖️")
    async def decline(self, button: disnake.ui.Button, inter: disnake.MessageInteraction):
        if inter.author.id not in (self.proposer.id, self.target.id):
            await inter.response.send_message("❌ Это не ваш обмен.", ephemeral=True)
            return
        await self._finish(inter, "✖️ Обмен отклонён.")

    async def on_timeout(self):
        await self._finish(None, "⌛ Время вышло, обмен отменён.")
