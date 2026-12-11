"""Єдина довідка бота: головне меню /help (!help) і детальні розділи по модулях.

Усі тексти для користувачів російською. Розділи описані даними (SECTIONS), тому
довідка в `!d help`, `!duel help`, `!play help`, `!sound help`, `!adm help`, `!cards help`
та `/help` бере одні й ті самі тексти, і їх легко оновлювати в одному місці.
"""
import disnake

from utils.cards.data import RARITY_RU
from utils.config import (
    AUCTION_COMMISSION_PERCENT, AUCTION_DURATION_HOURS, AUCTION_MAX_PER_USER, AUCTION_MIN_RARITY,
    AUCTION_MIN_STEP_PERCENT, CARD_BULK_MAX_DISCOUNT, CARD_BULK_STEP, CARD_CRAFT_COST, CARD_DAILY_COUNT,
    CARD_FOIL_CHANCE, CARD_FOIL_CRAFT_SAME_CHANCE, CARD_PACK_PRICE, CARD_PACK_SIZE, CARD_PREMIUM_PRICE,
    CARD_TRADE_TIMEOUT, DLE_REWARD_COINS, DLE_REWARD_XP, NICKNAME_PRICE, POLL_PRICE, VERIFIED_DISCOUNT_PERCENT,
    XP_BOOST_MULTIPLIER,
)

HELP_COLOR = disnake.Color.from_rgb(88, 101, 242)
HELP_TIMEOUT = 180

# Розділ: ключ -> заголовок, короткий опис для меню, блоки (назва поля -> рядки команд), підказка внизу.
# Кожен рядок команди: ("`/команда`", "опис"). Префіксні варіанти пишемо в самому тексті.
SECTIONS: dict[str, dict] = {
    "cards": {
        "emoji": "🃏", "title": "Карточки героев Dota",
        "blurb": "Паки, коллекция, крафт, обмен и аукцион",
        "intro": (
            f"Собирайте карточки героев: пак из **{CARD_PACK_SIZE}** карточек стоит **{CARD_PACK_PRICE}** монет, "
            f"премиум — **{CARD_PREMIUM_PRICE}**. Редкости: ⚪ обычная → 🔵 редкая → 🟣 эпическая → 🔴 мифическая → 🟡 легендарная. "
            f"У каждой карточки есть шанс **{CARD_FOIL_CHANCE}%** выпасть в блестящей foil-версии."
        ),
        "fields": [
            ("📦 Получить карточки", [
                ("/cards open [пак]", "купить и открыть пак (обычный или премиум)"),
                ("/cards daily", f"бесплатно {CARD_DAILY_COUNT} карточка в сутки, за серию дней идут бонусы"),
                ("/cards buy <кол-во>", f"паки в запас, скидка 1% за каждые {CARD_BULK_STEP} паков (до {CARD_BULK_MAX_DISCOUNT}%)"),
            ]),
            ("🗂️ Коллекция", [
                ("/cards collection [@user]", "коллекция своя или чужая"),
                ("/cards view <герой>", "показать свою карточку (подойдёт сокращение, например `pa`)"),
                ("/cards profile", "гарантии выпадения, серия дней, бонусы"),
                ("/cards top", "рейтинг коллекционеров"),
            ]),
            ("💰 Продажа и крафт", [
                ("/cards sell [редкость]", "продать дубликаты (по одной копии остаётся)"),
                ("/cards sellfoil <карточка>", "продать foil-карточку, даже если она одна"),
                ("/cards craft <редкость> [карточка]",
                 f"{CARD_CRAFT_COST['common']} лишних копий → карточка редкостью выше; "
                 f"копии одной карточки дают {CARD_FOIL_CRAFT_SAME_CHANCE}% на foil"),
            ]),
            ("🤝 Обмен", [
                ("/cards trade @user <отдаю> <хочу> [монеты]",
                 f"предложить обмен 1 на 1 (с доплатой монетами по желанию, предложение живёт {CARD_TRADE_TIMEOUT // 60} мин.)"),
            ]),
            ("🔨 Аукцион", [
                ("/cards auction list", "активные лоты"),
                ("/cards auction create <карточка> <старт> [выкуп]",
                 f"выставить карточку ({RARITY_RU[AUCTION_MIN_RARITY].lower()} и выше, до {AUCTION_MAX_PER_USER} лотов)"),
                ("/cards auction bid <лот> <ставка>", f"ставка не меньше +{AUCTION_MIN_STEP_PERCENT}% к текущей, также есть кнопки под лотом"),
                ("/cards auction buyout <лот>", "мгновенный выкуп"),
                ("/cards auction cancel <лот>", "снять свой лот, пока нет ставок"),
            ]),
        ],
        "tip": (f"Лот длится {AUCTION_DURATION_HOURS} ч., комиссия продавца {AUCTION_COMMISSION_PERCENT}%. "
                "Префикс тоже работает: `!cards open`, `!cards daily`, `!cards list`, `!cards auction`… "
                "Обмен, продажа foil и автоподсказки удобнее через `/cards`."),
    },
    "wheel": {
        "emoji": "🎡", "title": "Колесо фортуны",
        "blurb": "Бесплатный приз раз в сутки",
        "intro": "Раз в сутки (обновление в полночь по Киеву) можно бесплатно крутить колесо: монеты, XP или пак карточек.",
        "fields": [
            ("🎡 Колесо", [
                ("/wheel spin", "крутить колесо (`!wheel`)"),
                ("/wheel info", "призы и шансы (`!wheel info`)"),
                ("/daily", "панель заданий дня: карточка, колесо, DLE и бонус за всё сразу (`!daily`)"),
            ]),
        ],
        "tip": "Выигранные паки лежат в запасе, откройте их через `/cards open`.",
    },
    "quests": {
        "emoji": "📜", "title": "Квесты недели",
        "blurb": "3 квеста в неделю и топ активности",
        "intro": "Каждый понедельник (по Киеву) бот выдаёт 3 квеста: дуэли, паки, DLE, голосовой. Награда монетами выдаётся сразу, за все три ещё и пак.",
        "fields": [
            ("📜 Квесты", [
                ("/quests", "мои квесты и прогресс (`!quests`)"),
                ("/quests Топ недели", "топ активности недели (`!quests top`)"),
            ]),
        ],
        "tip": "Топ-3 прошлой недели получают монеты и титул в топе.",
    },
    "economy": {
        "emoji": "💰", "title": "Экономика и магазин",
        "blurb": "Баланс, переводы, магазин, DLE",
        "intro": "Монеты идут за зарплату по ролям, сообщения в чате, DLE и бонусы карточек. Тратить их можно в магазине.",
        "fields": [
            ("👛 Монеты", [
                ("/balance [@user]", "баланс (`!balance`, `!bal`, `!money`)"),
                ("/baltop", "самые богатые участники (`!baltop`)"),
                ("/pay @user <сумма>", "перевести монеты (`!pay @user 100`)"),
            ]),
            ("🛒 Магазин", [
                ("/shop", "роли, ранги Dota, паки карточек, опрос, смена ника, буст опыта (`!shop`)"),
            ]),
            ("🎮 DLE: угадай героя", [
                ("/dle", f"угадай героя дня и получи до {DLE_REWARD_COINS} монет и {DLE_REWARD_XP} XP (`!dle`)"),
            ]),
        ],
        "tip": (f"Опрос стоит {POLL_PRICE}, смена ника {NICKNAME_PRICE}, буст опыта x{XP_BOOST_MULTIPLIER} — для себя или для всего сервера. "
                f"Тем, кто привязал Steam (`/dota connect`), скидка {VERIFIED_DISCOUNT_PERCENT}% на всё."),
    },
    "exp": {
        "emoji": "✨", "title": "Опыт и уровни",
        "blurb": "Уровень, XP и таблица лидеров",
        "intro": "Опыт начисляется за сообщения и время в голосовых каналах. С ростом уровня открываются новые роли.",
        "fields": [
            ("📈 Прогресс", [
                ("/rank [@user]", "уровень и прогресс XP (`!rank`, `!lvl`, `!exp`)"),
                ("/top", "таблица лидеров по опыту (`!top`, `!lb`)"),
            ]),
        ],
        "tip": f"Буст опыта x{XP_BOOST_MULTIPLIER} можно купить в `/shop`.",
    },
    "dota": {
        "emoji": "🎮", "title": "Dota 2",
        "blurb": "Профиль, привязка Steam, случайный герой",
        "intro": "Привяжите аккаунт один раз, и бот сам выдаст роль ранга и покажет вашу статистику из OpenDota.",
        "fields": [
            ("👤 Профиль", [
                ("/dota connect <AccountID>", "привязать Steam (32-битный Friend ID), `!d connect`"),
                ("/dota profile [AccountID]", "ранг, винрейт и последние матчи, `!d profile`"),
            ]),
            ("🎲 Развлечения", [
                ("/dota roll [от] [до]", "кубик с анимацией, по умолчанию 1–100, `!d roll 100-200`"),
                ("/dota random", "случайный герой и сборка предметов, `!d random`"),
                ("/dota hero", "просто случайный герой, `!d hero`"),
            ]),
        ],
        "tip": f"Привязка Steam даёт скидку {VERIFIED_DISCOUNT_PERCENT}% в магазине. Префикс: `!dota` или `!d`.",
    },
    "play": {
        "emoji": "👥", "title": "Поиск пати",
        "blurb": "Лобби и голосовые комнаты для игры",
        "intro": "Создайте лобби с нужным режимом, рангом и позицией: бот объявит поиск и откроет голосовую комнату.",
        "fields": [
            ("🚀 Лобби", [
                ("/play quick", "быстрое лобби Dota 2 All Pick на 5 игроков, `!play quick`, `!p q`"),
                ("/play create [игра] [режим] [слоты] [ранг] [позиция]",
                 "своё лобби, `!play create Dota2 Ranked 5 3000 Pos2`"),
                ("/play close", "удалить свою голосовую комнату, `!play close`"),
            ]),
        ],
        "tip": "Пустая комната удаляется автоматически. Префикс: `!play` или `!p`.",
    },
    "duel": {
        "emoji": "⚔️", "title": "Дуэли",
        "blurb": "Перестрелка 50/50 и русская рулетка",
        "intro": "Бросьте вызов участнику сервера, по желанию со ставкой в монетах: победитель забирает весь банк. Ставки списываются при принятии вызова. В рулетке проигравший ещё получает таймаут.",
        "fields": [
            ("🔫 Режимы", [
                ("/duel shootout @user [ставка]", "быстрая дуэль 50/50, `!duel @user [ставка]`"),
                ("/duel roulette @user [ставка]", "русская рулетка по очереди, проигравший молчит 60 с, `!duel r @user [ставка]`"),
            ]),
            ("🏆 Рейтинг", [
                ("/duel top", "топ дуэлянтов по победам, `!duel top`"),
                ("/duel stats [@user]", "победы, поражения и монеты, `!duel stats [@user]`"),
            ]),
        ],
        "tip": "Префикс: `!duel` или `!du`.",
    },
    "music": {
        "emoji": "🎶", "title": "Музыка",
        "blurb": "YouTube, SoundCloud, Spotify, Яндекс Музыка",
        "intro": (
            "Зайдите в голосовой канал и включите трек по названию или ссылке. Плейлисты и альбомы Spotify, Яндекс Музыки, "
            "YouTube и SoundCloud добавляются целиком. Spotify и Яндекс сами не отдают звук, поэтому бот берёт данные трека "
            "и находит его на YouTube или SoundCloud. Под панелью «Сейчас играет» есть кнопки управления."
        ),
        "fields": [
            ("▶️ Воспроизведение", [
                ("/music play <название или ссылка> [источник]", "включить трек или плейлист, `!music play ...`, `!m ...`"),
                ("/music search <запрос>", "список результатов с выбором, `!music search ...`"),
                ("/music pause · resume · skip · stop", "пауза, продолжить, пропустить, остановить и выйти"),
                ("/music nowplaying", "показать панель с кнопками снова, `!m np`"),
            ]),
            ("📜 Очередь", [
                ("/music queue [страница]", "показать очередь, `!m q`"),
                ("/music loop [режим]", "повтор: выкл, один трек, вся очередь"),
                ("/music shuffle · clear", "перемешать или очистить очередь"),
                ("/music remove <номер>", "убрать трек из очереди"),
                ("/music play ... next:True", "поставить трек следующим, `!m next ...`"),
                ("/music volume [0-100]", "громкость, `!m vol 40`"),
            ]),
        ],
        "tip": (
            "Источник поиска можно указать префиксом: `sc: lofi` (SoundCloud), `yt:` (YouTube), `sp:` (Spotify), `ym:` (Яндекс). "
            "Ссылки на Spotify/Яндекс работают, если в `.env` заданы ключи (см. README). Управлять могут те, кто в одном голосовом канале с ботом."
        ),
    },
    "sound": {
        "emoji": "🔊", "title": "Саундпад",
        "blurb": "Звуки и мемы в голосовом канале",
        "intro": "Зайдите в голосовой канал, и бот проиграет выбранный звук.",
        "fields": [
            ("🎵 Воспроизведение", [
                ("/sound menu", "открыть микшер со списком звуков, `!sound`"),
                ("/sound play <название>", "сразу проиграть звук (есть автоподсказки), `!sound <название>`"),
                ("/sound stop", "остановить и выйти из голосового, `!sound stop`"),
            ]),
        ],
        "tip": "Префикс: `!sound` или `!s`.",
    },
    "adm": {
        "emoji": "🛡️", "title": "Администрирование",
        "blurb": "Только для администраторов",
        "intro": "Инструменты управления ботом и сервером. Доступны только администраторам.",
        "fields": [
            ("👥 Участники", [
                ("/adm give_exp @user <XP>", "выдать или забрать XP"),
                ("/adm set_lvl @user <уровень>", "установить уровень"),
                ("/adm sync_roles", "обновить роли рангов Dota у всех привязанных"),
                ("!adm exp_update", "пересчитать уровни и исправить округление XP"),
            ]),
            ("🧰 Сервер", [
                ("/adm clear [n]", "удалить последние сообщения (до 150)"),
                ("/adm sound", "админский микшер: громкость, повтор"),
                ("/adm update [канал]", "опубликовать анонс обновления бота"),
                ("!dle_gh", "загадать нового героя DLE"),
            ]),
            ("⚙️ Бот", [
                ("/adm restart", "перезапустить бота"),
                ("/adm close", "полностью выключить бота"),
            ]),
        ],
        "tip": "Префикс: `!adm` или `!a`, например `!a give_exp @user 500`.",
    },
}

# Порядок розділів у меню
SECTION_ORDER = ["cards", "wheel", "quests", "economy", "exp", "dota", "play", "duel", "music", "sound", "adm"]

# Аліаси для `!help <розділ>`
SECTION_ALIASES = {
    "card": "cards", "pack": "cards", "packs": "cards", "auction": "cards", "карточки": "cards", "карты": "cards",
    "wheel": "wheel", "fortune": "wheel", "quests": "quests", "quest": "quests", "квесты": "quests", "колесо": "wheel", "shop": "economy", "balance": "economy", "bal": "economy", "pay": "economy", "dle": "economy", "магазин": "economy",
    "rank": "exp", "top": "exp", "lvl": "exp", "xp": "exp", "опыт": "exp",
    "m": "music", "музыка": "music", "songs": "music", "d": "dota", "p": "play", "party": "play", "du": "duel", "s": "sound", "a": "adm", "admin": "adm",
}

SECTION_CHOICES = {f"{SECTIONS[k]['emoji']} {SECTIONS[k]['title']}": k for k in SECTION_ORDER}


def resolve_section(name: str | None) -> str | None:
    """Ключ розділу за введеною назвою (або None, якщо такого немає)."""
    if not name:
        return None
    key = name.strip().lower().lstrip("!/")
    key = SECTION_ALIASES.get(key, key)
    return key if key in SECTIONS else None


def _format_command(usage: str, desc: str) -> str:
    return f"`{usage}` — {desc}"


def build_main_embed(requester: disnake.abc.User | None = None) -> disnake.Embed:
    """Головне меню довідки: що вміє бот і як швидко почати."""
    embed = disnake.Embed(
        title="📖 Центр помощи MarlBR Bot",
        description=(
            "Выберите раздел в меню ниже или напишите `/help <раздел>`.\n"
            "Почти все команды работают и как слэш (`/`), и с префиксом `!`."
        ),
        color=HELP_COLOR,
    )
    for key in SECTION_ORDER:
        s = SECTIONS[key]
        embed.add_field(name=f"{s['emoji']} {s['title']}", value=s["blurb"], inline=True)
    embed.add_field(
        name="🚀 Быстрый старт",
        value=(
            "1. `/dota connect` — привяжите Steam и получите роль ранга и скидку\n"
            "2. `/cards daily` — бесплатная карточка каждый день\n"
            "3. `/dle` — угадайте героя дня за монеты\n"
            "4. `/shop` — потратьте монеты на роли, паки и бусты"
        ),
        inline=False,
    )
    if requester is not None:
        embed.set_footer(text=f"Запросил {requester.display_name}", icon_url=requester.display_avatar.url)
    return embed


def build_section_embed(key: str, requester: disnake.abc.User | None = None) -> disnake.Embed:
    """Детальная справка по одному разделу."""
    s = SECTIONS[key]
    embed = disnake.Embed(title=f"{s['emoji']} {s['title']}", description=s["intro"], color=HELP_COLOR)
    for name, rows in s["fields"]:
        embed.add_field(name=name, value="\n".join(_format_command(u, d) for u, d in rows), inline=False)
    if s.get("tip"):
        embed.add_field(name="💡 Полезно знать", value=s["tip"], inline=False)
    footer = "Назад: /help · Все разделы в меню ниже"
    if requester is not None:
        embed.set_footer(text=footer, icon_url=requester.display_avatar.url)
    else:
        embed.set_footer(text=footer)
    return embed


class HelpSelect(disnake.ui.StringSelect):
    def __init__(self, current: str | None):
        options = [disnake.SelectOption(label="Главное меню", value="home", emoji="📖", default=current is None)]
        options += [
            disnake.SelectOption(label=SECTIONS[k]["title"], value=k, emoji=SECTIONS[k]["emoji"],
                                 description=SECTIONS[k]["blurb"][:100], default=(k == current))
            for k in SECTION_ORDER
        ]
        super().__init__(placeholder="Выберите раздел…", options=options, min_values=1, max_values=1)

    async def callback(self, inter: disnake.MessageInteraction):
        view: "HelpView" = self.view  # type: ignore[assignment]
        await view.show(inter, None if self.values[0] == "home" else self.values[0])


class HelpView(disnake.ui.View):
    """Меню справки с выпадающим списком разделов. Работает только для вызвавшего."""

    def __init__(self, owner: disnake.abc.User, current: str | None = None):
        super().__init__(timeout=HELP_TIMEOUT)
        self.owner = owner
        self.current = current
        self.message: disnake.Message | None = None
        self.add_item(HelpSelect(current))

    async def interaction_check(self, inter: disnake.MessageInteraction) -> bool:
        if inter.author.id != self.owner.id:
            await inter.response.send_message("❌ Это меню открыл другой участник. Вызовите `/help` сами.", ephemeral=True)
            return False
        return True

    def embed(self) -> disnake.Embed:
        return build_main_embed(self.owner) if self.current is None else build_section_embed(self.current, self.owner)

    async def show(self, inter: disnake.MessageInteraction, key: str | None) -> None:
        self.current = key
        self.clear_items()
        self.add_item(HelpSelect(key))
        await inter.response.edit_message(embed=self.embed(), view=self)

    async def on_timeout(self) -> None:
        # Меню по таймауту отключаем, чтобы не висело «мёртвым»
        if self.message is not None:
            try:
                await self.message.edit(view=None)
            except disnake.HTTPException:
                pass
