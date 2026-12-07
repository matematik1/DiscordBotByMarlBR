"""Інтерфейс DLE: persistent-панель з кнопками і модальне вікно для вводу героя.

Список героїв більший за 25, а це ліміт опцій у випадаючому списку Discord,
тому замість селекта гравець вводить назву в модальному вікні.
"""
import disnake
from disnake.ui import View

from utils.config import CURRENCY_NAME, CURRENCY_SYMBOL
from utils.storage import add_user_money
from . import storage
from .game import HEROES_BY_ID, calc_reward, compare_heroes, ensure_daily_hero, find_hero


def _render_guess(guess: dict, target: dict, number: int) -> str:
    """Текстовий блок з результатом однієї спроби."""
    lines = [f"**{number}. {guess['championName']}**"]
    for label, value, status in compare_heroes(guess, target):
        lines.append(f"{status} {label}: {value}")
    return "\n".join(lines)


class DLEGuessModal(disnake.ui.Modal):
    """Вікно вводу назви героя."""

    def __init__(self):
        super().__init__(
            title="DLE: угадай героя",
            custom_id="dle:guess_modal",
            components=[
                disnake.ui.TextInput(
                    label="Имя героя (на английском)",
                    custom_id="hero",
                    placeholder="Например: Anti-Mage или pa",
                    max_length=40,
                )
            ],
        )

    async def callback(self, inter: disnake.ModalInteraction):
        user_id = inter.author.id

        # Герой дня міг не оновитись, якщо фонова задача ще не спрацювала
        target = ensure_daily_hero()

        # Гравець вже відгадав сьогодні, нових спроб не приймаємо
        reward_taken = storage.get_user_reward(user_id)
        if reward_taken is not None:
            await inter.response.send_message(
                f"✅ Вы уже угадали героя сегодня и получили {reward_taken} {CURRENCY_SYMBOL}. Приходите завтра!",
                ephemeral=True,
            )
            return

        guess, suggestions = find_hero(inter.text_values["hero"])
        if guess is None:
            text = "❌ Такого героя не нашлось. Проверьте написание."
            if suggestions:
                text += "\nВозможно, вы имели в виду: " + ", ".join(suggestions)
            await inter.response.send_message(text, ephemeral=True)
            return

        previous = storage.get_user_guesses(user_id)
        if guess["heroId"] in previous:
            await inter.response.send_message(
                f"⚠️ Героя **{guess['championName']}** вы уже пробовали, выберите другого.",
                ephemeral=True,
            )
            return

        attempts = storage.add_user_guess(user_id, guess["heroId"])

        # Вгадали: нараховуємо нагороду і оголошуємо в каналі
        if guess["heroId"] == target["heroId"]:
            reward = calc_reward(attempts)
            add_user_money(user_id, reward, inter.author.display_name)
            storage.mark_solved(user_id, reward)

            await inter.response.send_message(
                f"🎉 Верно! Это **{target['championName']}**.\n"
                f"Попыток: **{attempts}**. Награда: **{reward} {CURRENCY_SYMBOL}** ({CURRENCY_NAME}).",
                ephemeral=True,
            )
            if inter.channel is not None:
                await inter.channel.send(
                    f"🏆 {inter.author.mention} угадал героя дня за **{attempts}** поп. "
                    f"и получил **{reward} {CURRENCY_SYMBOL}**!"
                )
            return

        # Не вгадали: показуємо порівняння. Відповідь прихована, щоб не спойлерити іншим
        embed = disnake.Embed(
            title="🎯 DLE: подсказка",
            description=_render_guess(guess, target, attempts),
            color=disnake.Color.orange(),
        )
        embed.set_footer(text="✅ совпало · 🟡 частично · ❌ нет · ⬆️⬇️ искомый герой новее/старше")
        await inter.response.send_message(embed=embed, ephemeral=True)


class DLEView(View):
    """Persistent-панель (timeout=None), яка працює і після перезапуску бота."""

    def __init__(self):
        super().__init__(timeout=None)

    @disnake.ui.button(label="Угадать героя", style=disnake.ButtonStyle.primary, custom_id="dle:guess", emoji="🎯")
    async def guess_button(self, button: disnake.ui.Button, inter: disnake.MessageInteraction):
        await inter.response.send_modal(DLEGuessModal())

    @disnake.ui.button(label="Мои попытки", style=disnake.ButtonStyle.secondary, custom_id="dle:history", emoji="📜")
    async def history_button(self, button: disnake.ui.Button, inter: disnake.MessageInteraction):
        target = ensure_daily_hero()
        guesses = storage.get_user_guesses(inter.author.id)
        if not guesses:
            await inter.response.send_message("У вас пока нет попыток сегодня.", ephemeral=True)
            return

        # Показуємо останні 8 спроб, щоб не перевищити ліміт довжини embed
        start = max(0, len(guesses) - 8)
        blocks = [
            _render_guess(HEROES_BY_ID[hero_id], target, start + i + 1)
            for i, hero_id in enumerate(guesses[start:])
        ]
        embed = disnake.Embed(
            title="📜 Ваши попытки сегодня",
            description="\n\n".join(blocks),
            color=disnake.Color.blurple(),
        )
        await inter.response.send_message(embed=embed, ephemeral=True)
