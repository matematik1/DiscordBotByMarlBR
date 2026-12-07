"""Інтерфейс магазину: вибір ролі, кнопка покупки опитування та модальне вікно опитування."""
from datetime import timedelta

import disnake

from utils.config import (
    POLL_DURATION_HOURS, POLL_MAX_OPTIONS, POLL_MIN_OPTIONS, POLL_PRICE, SHOP_ROLES,
)
from utils.storage import add_user_money, try_spend_money
from .helpers import build_shop_embed, fmt_money, get_balance

# Ліміти Discord для нативних опитувань
POLL_QUESTION_MAX = 300
POLL_OPTION_MAX = 55


async def buy_role(inter: disnake.Interaction, item: dict) -> None:
    """Купівля ролі: перевірки, списання, видача ролі (з поверненням коштів при помилці)."""
    role = inter.guild.get_role(item["role_id"]) if item["role_id"] else None
    if role is None:
        await inter.response.send_message("❌ Этот товар пока недоступен.", ephemeral=True)
        return

    if role in inter.author.roles:
        await inter.response.send_message("✅ У вас уже есть эта роль.", ephemeral=True)
        return

    price = int(item["price"])
    if not try_spend_money(inter.author.id, price, inter.author.display_name):
        await inter.response.send_message(
            f"❌ Не хватает монет. Нужно {fmt_money(price)}, у вас {fmt_money(get_balance(inter.author.id))}.",
            ephemeral=True,
        )
        return

    try:
        await inter.author.add_roles(role, reason="Покупка в магазине")
    except (disnake.Forbidden, disnake.HTTPException):
        # Не вдалося видати роль (наприклад, роль бота нижча), тому повертаємо гроші
        add_user_money(inter.author.id, price, inter.author.display_name)
        await inter.response.send_message(
            "⚠️ Не удалось выдать роль, деньги возвращены. Сообщите администратору.",
            ephemeral=True,
        )
        return

    await inter.response.send_message(
        f"🎉 Вы купили роль {role.mention} за {fmt_money(price)}. "
        f"Остаток: {fmt_money(get_balance(inter.author.id))}.",
        ephemeral=True,
    )


class PollModal(disnake.ui.Modal):
    """Вікно створення опитування (після оплати публікується в поточному каналі)."""

    def __init__(self):
        super().__init__(
            title="Покупка опроса",
            custom_id="shop:poll_modal",
            components=[
                disnake.ui.TextInput(
                    label="Вопрос",
                    custom_id="question",
                    max_length=POLL_QUESTION_MAX,
                ),
                disnake.ui.TextInput(
                    label=f"Варианты ответа ({POLL_MIN_OPTIONS}-{POLL_MAX_OPTIONS})",
                    custom_id="options",
                    style=disnake.TextInputStyle.paragraph,
                    placeholder="Каждый вариант с новой строки",
                    max_length=POLL_MAX_OPTIONS * (POLL_OPTION_MAX + 1),
                ),
            ],
        )

    async def callback(self, inter: disnake.ModalInteraction):
        question = inter.text_values["question"].strip()
        options = [line.strip() for line in inter.text_values["options"].splitlines() if line.strip()]

        # Спочатку перевіряємо введене, щоб не списувати гроші за некоректний опрос
        if not (POLL_MIN_OPTIONS <= len(options) <= POLL_MAX_OPTIONS):
            await inter.response.send_message(
                f"❌ Нужно от {POLL_MIN_OPTIONS} до {POLL_MAX_OPTIONS} вариантов (каждый с новой строки).",
                ephemeral=True,
            )
            return
        if any(len(o) > POLL_OPTION_MAX for o in options):
            await inter.response.send_message(
                f"❌ Вариант ответа не должен быть длиннее {POLL_OPTION_MAX} символов.", ephemeral=True
            )
            return

        if not try_spend_money(inter.author.id, POLL_PRICE, inter.author.display_name):
            await inter.response.send_message(
                f"❌ Не хватает монет. Опрос стоит {fmt_money(POLL_PRICE)}, "
                f"у вас {fmt_money(get_balance(inter.author.id))}.",
                ephemeral=True,
            )
            return

        poll = disnake.Poll(
            question=question,
            answers=options,
            duration=timedelta(hours=POLL_DURATION_HOURS),
        )
        try:
            await inter.channel.send(
                f"📊 Опрос от {inter.author.mention}",
                poll=poll,
                allowed_mentions=disnake.AllowedMentions.none(),
            )
        except (disnake.Forbidden, disnake.HTTPException):
            # Опитування не опубліковане, тому повертаємо гроші
            add_user_money(inter.author.id, POLL_PRICE, inter.author.display_name)
            await inter.response.send_message(
                "⚠️ Не удалось опубликовать опрос в этом канале, деньги возвращены.", ephemeral=True
            )
            return

        await inter.response.send_message(
            f"✅ Опрос опубликован за {fmt_money(POLL_PRICE)}. "
            f"Остаток: {fmt_money(get_balance(inter.author.id))}.",
            ephemeral=True,
        )


class RoleSelect(disnake.ui.StringSelect):
    def __init__(self):
        super().__init__(
            placeholder="Купить роль...",
            options=[
                disnake.SelectOption(
                    label=f"{item['name']} ({item['price']})"[:100],
                    value=item["key"],
                    description=item["description"][:100],
                )
                for item in SHOP_ROLES
            ],
            custom_id="shop:role_select",
        )

    async def callback(self, inter: disnake.MessageInteraction):
        item = next((i for i in SHOP_ROLES if i["key"] == self.values[0]), None)
        if item is None:
            await inter.response.send_message("❌ Товар не найден.", ephemeral=True)
            return
        await buy_role(inter, item)


class ShopView(disnake.ui.View):
    """Магазин. Показується приховано (ephemeral), тому живе недовго і не persistent."""

    def __init__(self):
        super().__init__(timeout=300)
        if SHOP_ROLES:
            self.add_item(RoleSelect())

    @disnake.ui.button(label=f"Купить опрос ({POLL_PRICE})", style=disnake.ButtonStyle.primary, emoji="📊")
    async def poll_button(self, button: disnake.ui.Button, inter: disnake.MessageInteraction):
        # Баланс перевіряємо ще до показу форми, щоб не змушувати вводити даремно
        if get_balance(inter.author.id) < POLL_PRICE:
            await inter.response.send_message(
                f"❌ Опрос стоит {fmt_money(POLL_PRICE)}, у вас {fmt_money(get_balance(inter.author.id))}.",
                ephemeral=True,
            )
            return
        await inter.response.send_modal(PollModal())
