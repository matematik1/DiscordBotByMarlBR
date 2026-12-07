"""Інтерфейс магазину: вибір ролі, кнопки товарів і модальні вікна (опитування, нік)."""
import traceback
from datetime import timedelta

import disnake

from utils.config import (
    NICKNAME_PRICE, POLL_DURATION_HOURS, POLL_MAX_OPTIONS, POLL_MIN_OPTIONS, POLL_PRICE,
    SHOP_ROLES, XP_BOOST_HOURS, XP_BOOST_MULTIPLIER, XP_BOOST_PRICE,
)
from utils.storage import add_user_money, try_spend_money
from .currency import fmt_money
from .helpers import final_price, get_balance, shop_items
from .state import add_boost, add_role_expiry

# Ліміти Discord для нативних опитувань і нікнейму
POLL_QUESTION_MAX = 300
POLL_OPTION_MAX = 55
NICK_MAX = 32


async def _not_enough(inter: disnake.Interaction, price: int) -> None:
    """Повідомлення про нестачу коштів."""
    await inter.response.send_message(
        f"❌ Не хватает монет. Нужно {fmt_money(price)}, у вас {fmt_money(get_balance(inter.author.id))}.",
        ephemeral=True,
    )


async def buy_role(inter: disnake.Interaction, item: dict) -> None:
    """Купівля ролі: перевірки, списання, видача (з поверненням коштів при помилці)."""
    role = inter.guild.get_role(item["role_id"]) if item["role_id"] else None
    if role is None:
        await inter.response.send_message("❌ Этот товар пока недоступен.", ephemeral=True)
        return

    days = item.get("duration_days")
    # Постійну роль двічі купувати немає сенсу, тимчасову можна продовжити
    if role in inter.author.roles and not days:
        await inter.response.send_message("✅ У вас уже есть эта роль.", ephemeral=True)
        return

    price = final_price(inter.author.id, int(item["price"]))
    if not try_spend_money(inter.author.id, price, inter.author.display_name):
        await _not_enough(inter, price)
        return

    try:
        if role not in inter.author.roles:
            await inter.author.add_roles(role, reason="Покупка в магазине")
    except (disnake.Forbidden, disnake.HTTPException):
        # Роль не видано (наприклад, роль бота нижча), тому повертаємо гроші
        add_user_money(inter.author.id, price, inter.author.display_name)
        await inter.response.send_message(
            "⚠️ Не удалось выдать роль, деньги возвращены. Сообщите администратору.", ephemeral=True
        )
        return

    suffix = ""
    if days:
        expires = add_role_expiry(inter.author.id, inter.guild.id, role.id, days)
        suffix = f" Действует до <t:{int(expires)}:f>."
    await inter.response.send_message(
        f"🎉 Вы купили роль {role.mention} за {fmt_money(price)}.{suffix} "
        f"Остаток: {fmt_money(get_balance(inter.author.id))}.",
        ephemeral=True,
    )


async def buy_boost(inter: disnake.Interaction) -> None:
    """Купівля бустера XP (повторна покупка продовжує поточний)."""
    price = final_price(inter.author.id, XP_BOOST_PRICE)
    if not try_spend_money(inter.author.id, price, inter.author.display_name):
        await _not_enough(inter, price)
        return
    expires = add_boost(inter.author.id, XP_BOOST_HOURS)
    await inter.response.send_message(
        f"⚡ Буст опыта x{XP_BOOST_MULTIPLIER} активен до <t:{int(expires)}:f>. "
        f"Списано {fmt_money(price)}, остаток {fmt_money(get_balance(inter.author.id))}.",
        ephemeral=True,
    )


class PollModal(disnake.ui.Modal):
    """Вікно створення опитування (після оплати публікується в поточному каналі)."""

    def __init__(self):
        super().__init__(
            title="Покупка опроса",
            custom_id="shop:poll_modal",
            components=[
                disnake.ui.TextInput(label="Вопрос", custom_id="question", max_length=POLL_QUESTION_MAX),
                disnake.ui.TextInput(
                    label=f"Варианты ответа ({POLL_MIN_OPTIONS}-{POLL_MAX_OPTIONS})",
                    custom_id="options",
                    style=disnake.TextInputStyle.paragraph,
                    placeholder="Каждый вариант с новой строки",
                    max_length=POLL_MAX_OPTIONS * (POLL_OPTION_MAX + 1),
                ),
            ],
        )

    async def on_error(self, error: Exception, inter: disnake.ModalInteraction) -> None:
        await _modal_error(error, inter)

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

        price = final_price(inter.author.id, POLL_PRICE)
        if not try_spend_money(inter.author.id, price, inter.author.display_name):
            await _not_enough(inter, price)
            return

        poll = disnake.Poll(question=question, answers=options, duration=timedelta(hours=POLL_DURATION_HOURS))
        try:
            await inter.channel.send(
                f"📊 Опрос от {inter.author.mention}",
                poll=poll,
                allowed_mentions=disnake.AllowedMentions.none(),
            )
        except (disnake.Forbidden, disnake.HTTPException):
            # Опитування не опубліковане, тому повертаємо гроші
            add_user_money(inter.author.id, price, inter.author.display_name)
            await inter.response.send_message(
                "⚠️ Не удалось опубликовать опрос в этом канале, деньги возвращены.", ephemeral=True
            )
            return

        await inter.response.send_message(
            f"✅ Опрос опубликован за {fmt_money(price)}. Остаток: {fmt_money(get_balance(inter.author.id))}.",
            ephemeral=True,
        )


async def _modal_error(error: Exception, inter: disnake.ModalInteraction) -> None:
    """Спільна обробка помилок модалок: лог у консоль і відповідь користувачу."""
    traceback.print_exception(type(error), error, error.__traceback__)
    if not inter.response.is_done():
        await inter.response.send_message("⚠️ Что-то пошло не так, попробуйте еще раз.", ephemeral=True)


class NicknameModal(disnake.ui.Modal):
    """Вікно зміни нікнейму (платно)."""

    def __init__(self):
        super().__init__(
            title="Смена ника",
            custom_id="shop:nick_modal",
            components=[disnake.ui.TextInput(label="Новый ник", custom_id="nick", min_length=2, max_length=NICK_MAX)],
        )

    async def on_error(self, error: Exception, inter: disnake.ModalInteraction) -> None:
        await _modal_error(error, inter)

    async def callback(self, inter: disnake.ModalInteraction):
        nick = inter.text_values["nick"].strip()
        if len(nick) < 2:
            await inter.response.send_message("❌ Ник слишком короткий.", ephemeral=True)
            return

        price = final_price(inter.author.id, NICKNAME_PRICE)
        if not try_spend_money(inter.author.id, price, inter.author.display_name):
            await _not_enough(inter, price)
            return

        try:
            await inter.author.edit(nick=nick, reason="Покупка в магазине")
        except (disnake.Forbidden, disnake.HTTPException):
            # Бот не може змінити нік (власник сервера або вища роль), повертаємо гроші
            add_user_money(inter.author.id, price, inter.author.display_name)
            await inter.response.send_message(
                "⚠️ Боту не удалось сменить ваш ник (у него нет прав на вас), деньги возвращены.",
                ephemeral=True,
            )
            return

        await inter.response.send_message(
            f"✅ Ник изменен на **{nick}** за {fmt_money(price)}.", ephemeral=True
        )


class BuyButton(disnake.ui.Button):
    """Кнопка покупки одного товару. Підпис містить назву й актуальну ціну."""

    def __init__(self, item: dict, user_id: int):
        price = final_price(user_id, item["price"])
        super().__init__(
            label=f"{item['name']} · {price}"[:80],
            emoji=item["emoji"],
            style=disnake.ButtonStyle.success if item["kind"] == "role" else disnake.ButtonStyle.primary,
            custom_id=f"shop:buy:{item['key']}",
        )
        self.item = item

    async def callback(self, inter: disnake.MessageInteraction):
        kind = self.item["kind"]
        if kind == "role":
            await buy_role(inter, self.item["role"])
        elif kind == "boost":
            await buy_boost(inter)
        else:
            # Опитування й зміна ніка потребують форми. Баланс перевіряємо до її показу
            price = final_price(inter.author.id, self.item["price"])
            if get_balance(inter.author.id) < price:
                await _not_enough(inter, price)
                return
            await inter.response.send_modal(PollModal() if kind == "poll" else NicknameModal())


class ShopView(disnake.ui.View):
    """Магазин: окрема кнопка на кожен товар (максимум 25 товарів, ліміт Discord).

    Показується приховано (ephemeral), тому живе недовго і не persistent.
    """

    def __init__(self, user_id: int, owner_id: int | None = None):
        super().__init__(timeout=300)
        # owner_id задається для префіксної команди !shop: повідомлення публічне,
        # тому користуватись меню може лише той, хто його відкрив
        self.owner_id = owner_id
        for item in shop_items()[:25]:
            self.add_item(BuyButton(item, user_id))

    async def interaction_check(self, inter: disnake.MessageInteraction) -> bool:
        if self.owner_id is not None and inter.author.id != self.owner_id:
            await inter.response.send_message("❌ Это чужое меню, откройте свое: /shop", ephemeral=True)
            return False
        return True

    async def on_error(self, error: Exception, item, inter: disnake.MessageInteraction) -> None:
        # Показуємо помилку в консолі і відповідаємо користувачу, щоб не було "didn't respond in time"
        traceback.print_exception(type(error), error, error.__traceback__)
        if not inter.response.is_done():
            await inter.response.send_message("⚠️ Что-то пошло не так, попробуйте еще раз.", ephemeral=True)
