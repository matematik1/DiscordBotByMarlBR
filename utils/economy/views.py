"""Інтерфейс магазину: вибір ролі, кнопки товарів і модальні вікна (опитування, нік)."""
import traceback
from datetime import timedelta

import disnake

from utils.config import (
    DOTA_RANK_ID, GENERAL_CHAT_ID, NICKNAME_PRICE, POLL_DURATION_HOURS, POLL_MAX_OPTIONS, POLL_MIN_OPTIONS,
    POLL_PRICE, XP_BOOST_MULTIPLIER,
)
from utils.storage import add_user_money, try_spend_money
from .currency import fmt_money
from .helpers import build_shop_embed, current_rank_price, final_price, get_balance, page_items
from .state import add_boost, add_role_expiry, add_server_boost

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


async def buy_rank(inter: disnake.Interaction, item: dict) -> None:
    """Купівля рангової ролі Dota.

    Інші рангові ролі знімаються (інакше зарплата платилась би за кілька ролей одразу).
    Якщо вже є дешевший ранг, списується лише різниця в ціні.
    """
    role = inter.guild.get_role(item["role_id"])
    if role is None:
        await inter.response.send_message("❌ Эта роль не найдена на сервере.", ephemeral=True)
        return
    if role in inter.author.roles:
        await inter.response.send_message("✅ У вас уже есть этот ранг.", ephemeral=True)
        return

    owned_price = current_rank_price(inter.author)
    if owned_price >= item["price"]:
        await inter.response.send_message(
            "❌ У вас уже ранг не ниже этого, покупка не имеет смысла.", ephemeral=True
        )
        return

    price = final_price(inter.author.id, item["price"] - owned_price)
    if not try_spend_money(inter.author.id, price, inter.author.display_name):
        await _not_enough(inter, price)
        return

    old_roles = [r for r in inter.author.roles if r.id in set(DOTA_RANK_ID.values())]
    try:
        if old_roles:
            await inter.author.remove_roles(*old_roles, reason="Покупка ранга в магазине")
        await inter.author.add_roles(role, reason="Покупка ранга в магазине")
    except (disnake.Forbidden, disnake.HTTPException):
        add_user_money(inter.author.id, price, inter.author.display_name)
        await inter.response.send_message(
            "⚠️ Не удалось выдать ранг, деньги возвращены. Сообщите администратору.", ephemeral=True
        )
        return

    await inter.response.send_message(
        f"🎖️ Ранг {role.mention} куплен за {fmt_money(price)}. Остаток: {fmt_money(get_balance(inter.author.id))}.",
        ephemeral=True,
    )


async def buy_boost(inter: disnake.Interaction, item: dict) -> None:
    """Купівля бустера XP: особистого або для всього сервера (повторна покупка продовжує)."""
    price = final_price(inter.author.id, item["price"])
    if not try_spend_money(inter.author.id, price, inter.author.display_name):
        await _not_enough(inter, price)
        return

    if item["scope"] == "server":
        expires = add_server_boost(item["hours"])
        await inter.response.send_message(
            f"🌐 Буст сервера активен до <t:{int(expires)}:f>. Списано {fmt_money(price)}.", ephemeral=True
        )
        # Оголошуємо в загальному чаті (якщо канал не знайдено, то в поточному)
        announce = inter.bot.get_channel(GENERAL_CHAT_ID) or inter.channel
        if announce is not None:
            await announce.send(
                f"🌐 {inter.author.mention} включил **буст опыта x{XP_BOOST_MULTIPLIER} для всего сервера** "
                f"на {item['hours']} ч.! Действует до <t:{int(expires)}:t>.",
                allowed_mentions=disnake.AllowedMentions.none(),
            )
        return

    expires = add_boost(inter.author.id, item["hours"])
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


class PacksModal(disnake.ui.Modal):
    """Вікно купівлі паків карток: кількість (знижка росте з кількістю)."""

    def __init__(self, pack: str):
        super().__init__(
            title="Покупка паков" + (" (премиум)" if pack == "premium" else ""),
            custom_id=f"shop:packs_modal:{pack}",
            components=[disnake.ui.TextInput(label="Сколько паков купить", custom_id="qty", value="10", max_length=3)],
        )
        self.pack = pack

    async def on_error(self, error: Exception, inter: disnake.ModalInteraction) -> None:
        await _modal_error(error, inter)

    async def callback(self, inter: disnake.ModalInteraction):
        from utils.cards.helpers import buy_packs  # імпорт тут, щоб уникнути циклу economy <-> cards
        raw = inter.text_values["qty"].strip()
        if not raw.isdigit():
            await inter.response.send_message("❌ Введите число.", ephemeral=True)
            return
        text = buy_packs(inter.author, self.pack, int(raw))
        await inter.response.send_message(text, ephemeral=True)


async def dispatch_purchase(inter: disnake.MessageInteraction, item: dict) -> None:
    """Запускає покупку потрібного типу товару."""
    kind = item["kind"]
    if kind == "role":
        await buy_role(inter, item["role"])
    elif kind == "rank":
        await buy_rank(inter, item)
    elif kind == "boost":
        await buy_boost(inter, item)
    elif kind == "cardpack":
        await inter.response.send_modal(PacksModal(item["pack"]))
    else:
        # Опитування й зміна ніка потребують форми. Баланс перевіряємо до її показу
        price = final_price(inter.author.id, item["price"])
        if get_balance(inter.author.id) < price:
            await _not_enough(inter, price)
            return
        await inter.response.send_modal(PollModal() if kind == "poll" else NicknameModal())


class ItemSelect(disnake.ui.StringSelect):
    """Випадаючий список товарів сторінки (до 25). У підписі назва й актуальна ціна."""

    def __init__(self, items: list[dict], user_id: int):
        super().__init__(
            placeholder="Выберите товар для покупки...",
            custom_id="shop:item_select",
            options=[
                disnake.SelectOption(
                    label=f"{i['name']} · {final_price(user_id, i['price'])} дота-коинов"[:100],
                    value=i["key"],
                    description=i["description"][:100],
                    emoji=i["emoji"],
                )
                for i in items[:25]
            ],
        )
        self.items = {i["key"]: i for i in items}

    async def callback(self, inter: disnake.MessageInteraction):
        item = self.items.get(self.values[0])
        if item is None:
            await inter.response.send_message("❌ Товар не найден.", ephemeral=True)
            return
        await dispatch_purchase(inter, item)


class NavButton(disnake.ui.Button):
    """Кнопка переходу на іншу сторінку магазину (редагує те саме повідомлення)."""

    def __init__(self, page: str, label: str, emoji: str):
        super().__init__(label=label, emoji=emoji, style=disnake.ButtonStyle.secondary,
                         custom_id=f"shop:nav:{page}")
        self.page = page

    async def callback(self, inter: disnake.MessageInteraction):
        owner_id = self.view.owner_id
        await inter.response.edit_message(
            embed=build_shop_embed(inter.author.id, self.page),
            view=ShopView(inter.author.id, self.page, owner_id),
        )


class ShopView(disnake.ui.View):
    """Магазин зі сторінками (main, ranks, boosts): товари обираються зі списку.

    Показується приховано (ephemeral), тому живе недовго і не persistent.
    Список займає перший ряд, кнопки навігації між сторінками йдуть нижче.
    """

    def __init__(self, user_id: int, page: str = "main", owner_id: int | None = None):
        super().__init__(timeout=300)
        # owner_id задається для префіксної команди !shop: повідомлення публічне,
        # тому користуватись меню може лише той, хто його відкрив
        self.owner_id = owner_id
        self.page = page
        self.add_item(ItemSelect(page_items(page), user_id))
        # Навігація: кнопки на інші сторінки
        if page != "main":
            self.add_item(NavButton("main", "Главная", "🏠"))
        if page != "ranks":
            self.add_item(NavButton("ranks", "Ранги Dota", "🎖️"))
        if page != "boosts":
            self.add_item(NavButton("boosts", "Бусты опыта", "⚡"))
        if page != "cards":
            self.add_item(NavButton("cards", "Паки карточек", "🃏"))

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
