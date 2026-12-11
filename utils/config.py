import os
from dotenv import load_dotenv

load_dotenv()

SOUND_DIR = "soundboard"
HEROES_GIF_DIR = os.path.join("video", "heroes")
ITEMS_B_DIR = os.path.join("img", "items", "b")
ITEMS_I_DIR = os.path.join("img", "items", "i")
RANG_DIR = os.path.join("img", "rang")

LFG_CHANNEL_ID = 1552413792795889745
VOICE_CATEGORY_ID = 1552388769649393774
AFK_VOICE_ID = 1552406299130728559
AUTO_ROLE_ID = 1553455511830003842
SANE_ROLE_ID = 1554108302722334730
TROLL_ROLE_ID = 1554576489150947552
SECOND_BOT_ID = 1552209934551224400
VERIFICATION_ROLE_ID = 1543689985981546587
UPDATES_CHANNEL_ID = 1543687899856244857   # канал за замовчуванням для анонсів оновлень (/adm update)
UPDATE_EMOJI_NAME = "data"                 # імʼя кастомного емодзі на сервері для заголовка анонсу
UPDATE_FALLBACK_EMOJI = "📢"               # запасне емодзі, якщо кастомного немає
GENERAL_CHAT_ID = 1543687733954875434   # загальний чат: сюди бот пише про буст для всього сервера
VOICE_ACTIVITY_CHANNEL_ID = 1555205750912065646
STEAM_API_KEY = os.getenv("STEAM_API_KEY")
STRATZ_API_KEY = os.getenv("STRATZ_API_KEY")

BASE_XP = 100
XP_INTERCASE = 100

# ---------------------------------------------------------------------------
# Економіка та магазин
# ---------------------------------------------------------------------------
# Валюта. Назва йде в тексти бота, емодзі бот шукає на сервері за іменем
# (наприклад :dota_coin: або :broodmother:). Якщо такого емодзі немає, показується запасний символ.
CURRENCY_NAME = "Dota Coin"
CURRENCY_EMOJI_NAME = "dota_coin"
CURRENCY_FALLBACK_SYMBOL = "🪙"

# Винагорода за DLE (монети і XP). Якщо вгадав за DLE_FULL_REWARD_ATTEMPTS спроб або швидше,
# дається повна нагорода. За кожну наступну спробу віднімається штраф, але не нижче мінімуму.
DLE_REWARD_COINS = 400
DLE_REWARD_XP = 400
DLE_FULL_REWARD_ATTEMPTS = 3
DLE_PENALTY_COINS = 10
DLE_PENALTY_XP = 15
DLE_MIN_COINS = 100
DLE_MIN_XP = 100

# Картки героїв Dota: паки, шанси рідкості та ціни продажу дублікатів.
# Рідкості: common, rare, epic, mythic, legendary (порядок важливий: від найнижчої до найвищої).
CARD_PACK_PRICE = 500         # ціна паку (до знижки для верифікованих)
CARD_PACK_SIZE = 3            # скільки карток у паці
CARD_DAILY_COUNT = 1          # скільки карток дає безкоштовний щоденний пак
CARD_RARITY_WEIGHTS = {"common": 65.49, "rare": 25, "epic": 8, "mythic": 1.5, "legendary": 0.01}   # шанси, %
CARD_SELL_PRICES = {"common": 50, "rare": 150, "epic": 400, "mythic": 1000, "legendary": 10000}  # ціна за один дублікат

# ---- Картки: гарант, стрік, бонуси, foil, обмін, крафт, події, паки, рейтинг ----
# Гарант (pity): через скільки карток без рідкості (або вищої) вона випаде гарантовано; 0 = вимкнено
CARD_PITY = {"epic": 20, "mythic": 100, "legendary": 0}
# Стрік щоденних карток (цикл 30 днів): день -> нагорода ("coins", сума) | ("cards", кількість) | ("premium", кількість паків)
CARD_STREAK_REWARDS = {3: ("coins", 200), 7: ("cards", 1), 14: ("coins", 1000), 30: ("premium", 1)}
# Одноразові бонуси за колекцію: відсоток зібраних карток -> монети; повний набір рідкості -> монети
CARD_COLLECTION_MILESTONES = {25: 1000, 50: 3000, 75: 8000, 100: 25000}
CARD_SET_REWARDS = {"common": 1500, "rare": 3000, "epic": 6000, "mythic": 15000, "legendary": 50000}
CARD_COMPLETE_ROLE_ID = 0     # роль-титул за 100% колекції (0 = не видавати)
CARD_FOIL_CHANCE = 10         # шанс foil-версії на кожну картку, %
CARD_FOIL_FEATURED_CHANCE = 5   # шанс foil у «героя тижня»
CARD_FOIL_CRAFT_CHANCE = 10     # шанс foil при крафті із зайвих копій різних карток
CARD_FOIL_CRAFT_SAME_CHANCE = 40  # шанс foil при крафті з копій однієї картки
# Ціна продажу foil = ціна рідкості × множник (epic і вище / нижче); foil можна продати навіть без дубліката
CARD_FOIL_SELL_MULT_HIGH = 1.5
CARD_FOIL_SELL_MULT_LOW = 2.0
CARD_FOIL_SELL_HIGH_FROM = "epic"
CARD_TRADE_TIMEOUT = 300      # скільки секунд діє пропозиція обміну
CARD_CRAFT_COST = {"common": 5, "rare": 5, "epic": 5}   # скільки зайвих копій потрібно для картки наступної рідкості
CARD_FEATURED_CHANCE = 3      # шанс «героя тижня» в кожному слоті паку, %
# Події: дати "ММ-ДД" (діапазон може переходити через Новий рік); daily_packs = звичайні паки в інвентар за щоденну нагороду
CARD_EVENTS = [{"name": "Новый год", "start": "12-20", "end": "01-10", "daily_packs": 4}]   # daily_packs: паки в інвентар щодня
# Ціна підібрана так, щоб середня віддача (продаж карток) була як у звичайного паку, ~71% від ціни: 3 x 339 / 1450 = 70%, звичайний 3 x 118 / 500 = 71%
CARD_PREMIUM_PRICE = 1450
CARD_PREMIUM_MIN_RARITY = "rare"   # у преміум-паку не випадає нижче
CARD_PREMIUM_EPIC_MULT = 3         # у скільки разів вищі шанси epic і вище в преміум-паку
CARD_RANK_DAILY_MIN_TIER = 5       # ранг (ключ DOTA_RANK_ID) і вище отримує +1 щоденну картку
CARD_RANK_DAILY_BONUS = 1
# Очки рейтингу за унікальну картку (кратні 4, щоб +25% за foil були цілими)
CARD_SCORE = {"common": 4, "rare": 12, "epic": 32, "mythic": 80, "legendary": 400}
CARD_FOIL_SCORE_BONUS = 25   # foil дає +25% очок рідкості
# Паки в інвентарі (магазин): знижка 1% за кожні CARD_BULK_STEP паків у покупці, максимум CARD_BULK_MAX_DISCOUNT%
CARD_BULK_STEP = 20
CARD_BULK_MAX_DISCOUNT = 15
CARD_BULK_MAX_QTY = 500

# Готова анімація відкриття паку (зроблена в зовнішній програмі). Файли: <CARD_ANIMATION_DIR>/<рідкість>.gif|mp4|webm|mov,
# де рідкість = за найкращою карткою паку (common, rare, epic, legendary, mythic), або default.* для всіх.
# Якщо файлу немає (або він більший за ліміт), бот малює свою GIF-анімацію Pillow.
CARD_ANIMATION_DIR = os.path.join("assets", "pack_open")
CARD_ANIMATION_BY_RARITY = True    # True: <рідкість>.gif за найкращою карткою; False: завжди default.gif (щоб анімація не видавала рідкість)
CARD_ANIMATION_EMBED_COLOR = (220, 38, 38)   # колір смужки embed на етапі GIF, однаковий для всіх паків (червоний)
# Якщо в паці випала голо (foil) картка, відкриття паку грає окрема анімація з CARD_HOLO_DIR/<рідкість>.gif
# (рідкість найкращої голо-картки). Рендер: tools/blender/pack_open_holo.py. Інакше звичайні CARD_ANIMATION_DIR.
CARD_HOLO_ENABLED = True
CARD_HOLO_DIR = os.path.join("assets", "pack_open_holo")
# Преміум-пак має власні анімації: звичайні (CARD_PREMIUM_DIR) і з голо-карткою (CARD_PREMIUM_HOLO_DIR), за рідкістю.
# Порядок пошуку: преміум+голо -> преміум -> голо -> звичайна. Напис рідкості на паку не показується (відкривається лише на картках).
CARD_PREMIUM_DIR = os.path.join("assets", "pack_open_premium")
CARD_PREMIUM_HOLO_DIR = os.path.join("assets", "pack_open_premium_holo")
CARD_ANIMATION_MAX_MB = 8          # безпечний ліміт вкладення Discord без бусту сервера
CARD_ANIMATION_VIDEO_SECONDS = 6   # скільки чекати після відправки mp4/webm (тривалість відео бот не визначає)

# Аукціон карток: ставки резервуються одразу, лот закривається за часом, комісія береться з продавця
AUCTION_DURATION_HOURS = 24
AUCTION_COMMISSION_PERCENT = 5
AUCTION_MIN_STEP_PERCENT = 5   # мінімальний крок ставки, % від поточної
AUCTION_MIN_RARITY = "mythic"   # виставляти можна цю рідкість і вище
AUCTION_MAX_PER_USER = 3           # скільки активних лотів одночасно

# ---------------------------------------------------------------------------
# Колесо фортуни: одне безкоштовне обертання на добу (за київським часом)
# ---------------------------------------------------------------------------
# Призи й шанси. weight = вага (шанс у відсотках = weight / сума ваг), тому сума ваг не обовʼязково 100.
# kind: "coins" (amount монет), "xp" (amount досвіду), "pack" (amount паків; pack = "standard" або "premium",
# пак іде в запас, відкривається через /cards open). Можна додавати й видаляти рядки: GIF-анімація універсальна.
WHEEL_PRIZES = [
    {"kind": "coins", "amount": 100,  "weight": 28},
    {"kind": "coins", "amount": 250,  "weight": 20},
    {"kind": "coins", "amount": 600,  "weight": 7},
    {"kind": "coins", "amount": 2000, "weight": 1.5},     # джекпот
    {"kind": "xp",    "amount": 150,  "weight": 20},
    {"kind": "xp",    "amount": 500,  "weight": 9},
    {"kind": "pack",  "amount": 1, "pack": "standard", "weight": 12},
    {"kind": "pack",  "amount": 1, "pack": "premium",  "weight": 2.5},
]
WHEEL_ANIMATION = os.path.join("assets", "wheel", "spin.gif")   # універсальна анімація (tools/blender/wheel_spin.py)
WHEEL_EMBED_COLOR = (230, 160, 30)    # колір смужки embed на етапі GIF
WHEEL_ANIMATION_MAX_MB = 8            # якщо GIF більший, бот покаже одразу результат

# Дуелі: ставки в монетах (0 = дуель без ставки). Переможець забирає весь банк (обидві ставки).
DUEL_MIN_BET = 10
DUEL_MAX_BET = 10000
DUEL_TOP_LIMIT = 10                # скільки гравців у /duel top

# Монети за текстові повідомлення: від 0 до 2 за повідомлення від 10 символів.
# Є окремий кулдаун і добовий ліміт, щоб це не ламало економіку.
TEXT_COIN_MIN_LENGTH = 10          # мінімум символів (без пробілів)
TEXT_COIN_COOLDOWN = 60            # секунд між нарахуваннями одному гравцю
TEXT_COIN_CHOICES = [0, 1, 2]      # можливі значення нагороди
TEXT_COIN_WEIGHTS = [50, 35, 15]   # імовірності (у відсотках) для кожного значення
TEXT_COIN_DAILY_CAP = 40           # максимум монет за текст на добу

# Знижка для тих, хто прив'язав Steam через /dota connect (у відсотках)
VERIFIED_DISCOUNT_PERCENT = 10

# Звичайні товари-ролі (косметика тощо). Поки список порожній: заглушки прибрано.
# Щоб додати роль, додайте словник у список. duration_days = None означає роль
# назавжди, число означає тимчасову роль (бот сам її забере після закінчення).
# Приклад:
#   {"key": "color_7d", "role_id": 123456789012345678, "name": "Цветная роль",
#    "price": 1500, "duration_days": 7, "description": "Яркий цвет ника на неделю"}
SHOP_ROLES = []

# Ролі рангів Dota можна отримати за прив'язку Steam або купити. Назви й ціни за
# рівнями рангу (ID ролей беруться з DOTA_RANK_ID нижче).
RANK_NAMES = {1: "RECRUT", 2: "SENTRY", 3: "GUARDIAN", 4: "ARCHON",
              5: "LEGEND", 6: "ANCIENT", 7: "DIVINE", 8: "IMMORTAL"}
RANK_PRICES = {1: 5000, 2: 6000, 3: 7000, 4: 11000, 5: 12000, 6: 13000, 7: 15000, 8: 20000}

# Опитування (poll) за валюту
POLL_PRICE = 600            # ціна одного опитування
POLL_DURATION_HOURS = 24    # скільки триває опитування
POLL_MIN_OPTIONS = 2        # мінімум варіантів відповіді
POLL_MAX_OPTIONS = 5        # максимум варіантів відповіді

# Бустери досвіду: множник XP (текст і голос). Ціни для себе за кількість годин;
# для всього сервера ціна в XP_BOOST_SERVER_MULTIPLIER разів більша за той самий термін.
XP_BOOST_MULTIPLIER = 2
XP_BOOST_PRICES_SELF = {1: 300, 3: 800, 24: 4000}
XP_BOOST_SERVER_MULTIPLIER = 10

# Зміна свого нікнейму на сервері
NICKNAME_PRICE = 1500

DOTA_POSITIONS = [
    "Pos 1 (Safe Lane Carry)", 
    "Pos 2 (Mid Lane)", 
    "Pos 3 (Offlane)", 
    "Pos 4 (Soft Support)", 
    "Pos 5 (Hard Support)",
    "Pos 6 (Лесничок)"
]

POSITIONS_MAP = {
    1: "Pos 1 (Carry)",
    2: "Pos 2 (Mid)",
    3: "Pos 3 (Offlane)",
    4: "Pos 4 (Soft Support)",
    5: "Pos 5 (Hard Support)",
    6: "Pos 6 (Jungler / Roamer)"
}

HERO_NAME_OVERRIDES = {
    "nevermore": "Shadow Fiend",
    "zuus": "Zeus",
    "windrunner": "Windranger",
    "shredder": "Timbersaw",
    "rattletrap": "Clockwerk",
    "skeleton_king": "Wraith King",
    "wisp": "Io",
    "obsidian_destroyer": "Outworld Destroyer",
    "furion": "Nature's Prophet",
    "abyssal_underlord": "Underlord",
    "magnataur": "Magnus",
    "treant": "Treant Protector",
    "vengefulspirit": "Vengeful Spirit",
    "queenofpain": "Queen of Pain",
    "doom_bringer": "Doom",
    "necrolyte": "Necrophos",
}

FFMPEG_OPTIONS = {
    "before_options": "-nostdin",
    "options": "-vn -af loudnorm=I=-16:TP=-1.5:LRA=11"
}

ADM_SUBCOMMANDS = {
    "clear <n>": "Delete n messages from channel (max 150)",
    "restart": "Restart the bot instance",
    "close": "Shut down the bot completely",
    "exp <amount> [user]": "Give or remove XP (supports @mention, username, or ID)",
    "exp_update": "Recalculate all user levels and fix float XP (alias: e_u)",
    "help": "Display administrator commands reference"
}

DOTA_GUILD_INFO = {
    "name": "MarlB0ro",
    "tag": "MarBR",
    "leader_dota_id": "1257746704",
    "leader_name": "Laimer",
    "leader_steam": "https://steamcommunity.com/profiles/76561199218012432",
    "officer_name": "Majjis",
    "officer_steam": "https://steamcommunity.com/id/majjis_twink"
}

SUBCOMMANDS = {
    "sound (s)": "Plays sounds in your voice channel",
    "dota (d)": "Dota-related commands",
    "play (p)": "Finding teammates and duels",
    "help (h)": "Displays this menu"
}

PLAY_SUBCOMMANDS = {
    "search": "Create a team search announcement \n(`!p s <mode> <mmr> <pos>`)",
    "1x1 / 1v1": "Creates a voice channel for the duel",
    "help": "Displays this menu"
}

DOTA_SUBCOMMANDS = {
    "connect <SteamID32>": "Link your Steam ID to your Discord profile",
    "profile [SteamID32]": "Show rank, winrate, and recent matches",
    "inv [SteamID32]": "Render custom Dota 2 inventory item build",
    "roll [min-max]": "Roll a dice with animation (e.g. !d roll 100-200, default: 1-100)"
}

SOUND_SUBCOMMANDS = {
    "stop": "Stopped sound",
    "list": "Displays the names of all sounds.",
    "help": "Displays this menu"
}

DOTA_RANK_ID = {
    1: 1543692031308865656,
    2: 1543692447559721030,
    3: 1543692647888326656,
    4: 1543692782126764072,
    5: 1553013451100786758,
    6: 1553011430377398382,
    7: 1553012012231950366,
    8: 1553012142087868547
}
# ---------------------------------------------------------------------------
# Тижневі квести та топ активності (/quests, !quests)
# ---------------------------------------------------------------------------
# Щопонеділка (за київським часом) бот видає QUEST_COUNT квестів з пулу. Прогрес рахується з реальних подій бота:
# event = duel_win / duel_play (дуелі), pack_open (відкриття паку), dle_win (вгадав DLE), voice_minutes (хвилини в голосовому, активні, не в муті).
# targets: варіанти (ціль, нагорода монетами); обирається випадково. Нагорода видається автоматично в момент виконання.
QUEST_COUNT = 3
QUEST_POOL = [
    {"id": "duel_win", "event": "duel_win", "text": "Выиграть дуэлей",
     "targets": [{"target": 2, "coins": 400}, {"target": 3, "coins": 600}]},
    {"id": "duel_play", "event": "duel_play", "text": "Сыграть дуэлей (победа или поражение)",
     "targets": [{"target": 3, "coins": 250}, {"target": 5, "coins": 400}]},
    {"id": "pack_open", "event": "pack_open", "text": "Открыть паков с карточками",
     "targets": [{"target": 2, "coins": 300}, {"target": 3, "coins": 450}, {"target": 5, "coins": 700}]},
    {"id": "dle_win", "event": "dle_win", "text": "Угадать героя дня в DLE (разных дней)",
     "targets": [{"target": 2, "coins": 500}, {"target": 3, "coins": 800}]},
    {"id": "voice", "event": "voice_minutes", "text": "Провести минут в голосовом канале (микрофон включён)",
     "targets": [{"target": 60, "coins": 300}, {"target": 120, "coins": 500}, {"target": 240, "coins": 900}]},
]
QUEST_ALL_DONE_PACKS = 1      # бонус за всі квести тижня: стільки звичайних паків у запас (0 = вимкнено)
# Очки активності за одиницю події (для тижневого топу); виконаний квест дає ще QUEST_COMPLETE_POINTS
QUEST_POINTS = {"duel_win": 10, "duel_play": 3, "pack_open": 4, "dle_win": 15, "voice_minutes": 0.25}
QUEST_COMPLETE_POINTS = 20
QUEST_TOP_LIMIT = 10          # скільки рядків у топі
QUEST_TOP_REWARDS = [3000, 2000, 1000]   # монети за 1-3 місце минулого тижня (виплата при зміні тижня)
QUEST_TOP_TITLES = ["👑 Легенда недели", "🥈 Герой недели", "🥉 Мастер недели"]   # видимий титул топ-3 минулого тижня
# Необовʼязково: ID ролі для топ-3 минулого тижня (бот видає її переможцям і знімає з решти). 0 = ролі немає, лише титули в топі.
QUEST_TOP_ROLE_ID = 0
QUEST_EMBED_COLOR = (88, 101, 242)

# ---------------------------------------------------------------------------
# Щоденна панель /daily: бонус за виконання всіх щоденних активностей за добу (за київським часом)
# ---------------------------------------------------------------------------
DAILY_ALL_BONUS_COINS = 100          # монети за те, що за день виконано все (картка, колесо, DLE)
DAILY_STREAK_PACK_DAYS = 7           # кожні N днів поспіль із виконаним «усім» додатково видається пак
DAILY_STREAK_PACK = ("premium", 1)   # (тип паку: standard | premium, кількість)
DAILY_PANEL_TIMEOUT = 600            # скільки секунд панель відповідає на кнопки

# ---------------------------------------------------------------------------
# Профіль гравця (/me, !me): картинка-картка зі статистикою та досягненнями.
# Пороги досягнень: змінюйте числа тут, значки перерахуються автоматично при перегляді профілю.
PROFILE_FONT_DIR = os.path.join("assets", "fonts")    # вбудований шрифт з кирилицею (DejaVu Sans, ~150 КБ)
PROFILE_FILE = os.path.join("data", "profile.json")   # лічильники та отримані досягнення
PROFILE_ACH = {
    "packs": (1, 100, 500),          # відкрито паків: перший / сотня / п'ять сотень
    "duel_wins": (1, 10),            # перемог у дуелях усього
    "duel_streak": 10,               # перемог у дуелях підряд
    "dle_solved": 10,                # відгадано героїв DLE
    "collection_percent": (50, 100), # відсоток колекції карток
    "level": (10, 25),               # рівень
    "balance": 100000,               # монет на балансі
    "daily_streak": (7, 30),         # днів поспіль щоденної картки
}

# ---------------------------------------------------------------------------
# Музика (/music, !music): пошук і програвання з YouTube, SoundCloud, Spotify, Яндекс Музики
# ---------------------------------------------------------------------------
# Ключі беруться зі змінних оточення (.env). Без них YouTube/SoundCloud працюють, а Spotify/Яндекс вимкнені.
SPOTIFY_CLIENT_ID = os.getenv("SPOTIFY_CLIENT_ID")          # https://developer.spotify.com/dashboard (безкоштовно)
SPOTIFY_CLIENT_SECRET = os.getenv("SPOTIFY_CLIENT_SECRET")
YANDEX_MUSIC_TOKEN = os.getenv("YANDEX_MUSIC_TOKEN")        # OAuth-токен акаунта Яндекс Музики
# YouTube на IP хостингу часто вимагає «підтвердити, що ви не бот». Рішення: cookies (Netscape cookies.txt) і/або проксі.
YTDLP_COOKIES_FILE = os.getenv("YTDLP_COOKIES_FILE")        # шлях до cookies.txt
YTDLP_PROXY = os.getenv("YTDLP_PROXY")                      # наприклад http://user:pass@host:port
# Нові yt-dlp для YouTube потребують JS-рантайм (deno/node/bun, шукається в PATH сам) і пакет yt-dlp[default].
# Необовʼязково: дозволити yt-dlp докачувати скрипти розвʼязання з GitHub, наприклад YTDLP_REMOTE_COMPONENTS=ejs:github
YTDLP_REMOTE_COMPONENTS = [c.strip() for c in os.getenv("YTDLP_REMOTE_COMPONENTS", "").split(",") if c.strip()]

MUSIC_DEFAULT_SOURCE = "youtube"        # де шукати за назвою, якщо джерело не вказано: youtube | soundcloud
MUSIC_RESOLVE_ORDER = ("youtube", "soundcloud")   # де шукати стрім для треків Spotify/Яндекс (з переходом далі при збої)
MUSIC_SEARCH_LIMIT = 5                  # скільки результатів з кожного джерела показує /music search
MUSIC_PICK_LIMIT = 10                   # скільки результатів у списку вибору (!music назва) і в автодоповненні /music play
MUSIC_MAX_QUEUE = 200                   # максимум треків у черзі сервера
MUSIC_MAX_PLAYLIST_TRACKS = 100         # скільки треків беремо з одного плейлиста
MUSIC_MAX_TRACK_SECONDS = 3 * 3600      # довші треки (стріми, 10-годинні відео) відхиляються
MUSIC_DEFAULT_VOLUME = 0.5              # стартова гучність (0.0 - 1.0)
MUSIC_IDLE_LEAVE_SECONDS = 180          # через скільки секунд порожньої черги бот виходить з голосового
MUSIC_ALONE_LEAVE_SECONDS = 60          # через скільки секунд після виходу всіх людей бот виходить сам
MUSIC_EMBED_COLOR = (29, 185, 84)
MUSIC_FFMPEG_OPTIONS = {
    # reconnect рятує від обривів стріму, -vn відкидає відео
    "before_options": "-nostdin -reconnect 1 -reconnect_streamed 1 -reconnect_delay_max 5",
    "options": "-vn",
}
