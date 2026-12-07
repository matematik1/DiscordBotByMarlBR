# 🛡️ MarlBR Bot — помічник спільноти LEGALIZE та Dota 2 клану

<p align="center">
  <img src="img/CONNECTED_PANEL_IMG_EU.png" alt="MarlBR Banner" width="650"/>
</p>

<p align="center">
  <img src="https://img.shields.io/badge/Python-3.11%2B-blue?style=for-the-badge&logo=python" alt="Python"/>
  <img src="https://img.shields.io/badge/Disnake-2.10%2B-blueviolet?style=for-the-badge&logo=discord" alt="Disnake"/>
  <img src="https://img.shields.io/badge/Dota%202-API-red?style=for-the-badge&logo=steam" alt="Dota 2"/>
</p>

---

## 📌 Огляд

**MarlBR Bot** — Discord-бот на [disnake](https://docs.disnake.dev/) для спільноти **LEGALIZE** та Dota 2 клану **MarlBR**.
Бот навмисно працює під **один сервер**: ID сервера жорстко прописаний у `test_guilds` у `main.py`.
Тексти для користувачів написані **російською**, коментарі в коді — **українською**.

## ✨ Можливості

- **Dota 2:** прив'язка Steam-акаунта, профіль, ранг, автоматична видача рольових рангів, ролл, випадковий герой.
- **XP та рівні:** досвід за текст і за голосову активність, `/rank`, `/top`.
- **Економіка:** валюта «монети 🪙», зарплата за ролі, баланс, топ багатіїв.
- **Магазин:** купівля ролей і платного опитування (poll).
- **DLE (щоденний герой):** вгадай героя Dota 2 за підказками й отримай монети.
- **Саундпад, дуелі, пошук тіммейтів (`!play`), панель підключення (webhook).**
- **Модерація:** цензор слів і тролінг-відповіді.

---

## 💰 Економіка та магазин

Валюта: **Dota Coin** (кастомне емодзі `:dota_coin:` бот шукає на сервері за іменем, інакше показує 🪙).
Назву й емодзі змінюють `CURRENCY_NAME` та `CURRENCY_EMOJI_NAME` у `utils/config.py` (наприклад, `broodmother` для Brood Coin).

| Команда | Опис |
| :--- | :--- |
| `/balance [user]`, `!balance`, `!bal` | Баланс монет |
| `/baltop`, `!baltop` | Топ-10 за монетами |
| `/pay <user> <сума>` | Переказ монет іншому учаснику |
| `/shop`, `!shop` | Магазин (`/shop` показує приховане меню) |
| `!pay @user <сума>` | Те саме, що `/pay` |

**Звідки беруться монети:** зарплата за ролі (`SALARY_CONFIG` у `utils/event/money_system/helpers.py`, учасники з тролі-роллю її не отримують),
нагорода за DLE (монети та XP), 0–2 монети за текстове повідомлення від 10 символів (кулдаун 60 с, ліміт 40 монет на добу).

**Що продається в `/shop`** (три сторінки, товар обирається зі списку, в підписі стоїть ціна):
- **Головна:** звичайні ролі (назавжди або тимчасові, бот сам знімає після терміну), опитування (poll, 600 монет: питання й 2-5 варіантів у поточному каналі), зміна ніка (1500).
- **Ранги Dota:** ролі рангів можна отримати безкоштовно за прив'язку Steam (`/dota connect`) або купити. Ціни: RECRUT 5000, SENTRY 6000, GUARDIAN 7000, ARCHON 11000, LEGEND 12000, ANCIENT 13000, DIVINE 15000, IMMORTAL 20000 (`RANK_PRICES`). При покупці вищого рангу списується лише різниця, старий ранг знімається (щоб зарплата не нараховувалась за кілька ролей).
- **Бусти досвіду:** x2 XP (текст і голос) на 1, 3 або 24 години для себе (300 / 800 / 4000) або для всього сервера (у 10 разів дорожче: 3000 / 8000 / 40000). Бусти не складаються. Покупку буста для сервера бот оголошує в загальному чаті (`GENERAL_CHAT_ID`).

Учасникам, які прив'язали Steam через `/dota connect`, діє **знижка 10%** на всі товари.
Якщо товар не вдалося видати (немає прав у бота), гроші повертаються автоматично.

### Налаштування магазину (`utils/config.py`)

```python
SHOP_ROLES = [   # зараз порожній; приклад запису:
    {"key": "color_7d", "role_id": 123456789012345678, "name": "Цветная роль", "price": 1500,
     "duration_days": 7, "description": "Яркий цвет ника на неделю"},
]
POLL_PRICE = 600
NICKNAME_PRICE = 1500
XP_BOOST_PRICES_SELF = {1: 300, 3: 800, 24: 4000}   # ціни для себе; сервер = x XP_BOOST_SERVER_MULTIPLIER
XP_BOOST_SERVER_MULTIPLIER = 10
RANK_NAMES / RANK_PRICES                             # назви й ціни рангів за рівнями DOTA_RANK_ID
VERIFIED_DISCOUNT_PERCENT = 10
```

Звичайні товари-ролі додаються в `SHOP_ROLES` (ID ролі, назва, ціна); товари з `role_id = 0` у магазині не показуються.
Роль бота має стояти **вище** за ролі, які він видає (рангові теж).

## 🎮 DLE: щоденний герой

`/dle` або `!dle` — панель з кнопками. Гравець натискає «Угадать героя», вводить ім'я
(повне або скорочення на кшталт `pa`, `am`, `sf`) і бачить порівняння з загаданим героєм:
стать, вид, атрибут, лінія, дальність, складність, рік виходу (✅ збіг, 🟡 частково, ❌ ні, ⬆️⬇️ новіший/старіший).

- Герой змінюється щодоби за київським часом, спроби скидаються.
- Нагорода: **400 монет і 400 XP**, якщо вгадав за 3 спроби або швидше. За кожну наступну спробу мінус 10 монет і 15 XP, але не менше 100 монет і 100 XP. Налаштовується `DLE_*` у `utils/config.py`. Нагорода дається один раз на добу.
- Панель persistent: кнопки працюють і після перезапуску бота.
- `!dle_gh` (адмін) — примусово загадати нового героя.

## 🏗️ Структура проєкту

```
├── main.py                      # Точка входу, intents, завантаження розширень, !help
├── .env.example                 # Шаблон змінних середовища
├── requirements.txt
├── utils/
│   ├── config.py                # ID ролей/каналів, економіка, магазин, нагороди DLE
│   ├── storage.py               # JSON-сховище (data/): користувачі, XP, гроші
│   ├── commands/                # Префіксні команди (!dota, !rank, !sound, !dle ...)
│   ├── slash_commands/          # Слеш-команди (/dota, /rank, /duel, /dle ...)
│   ├── economy/                 # Баланс, топ, магазин, купівля ролей та опитувань
│   ├── event/
│   │   ├── dle/                 # Логіка DLE (game), стан (storage), UI (views)
│   │   ├── exp_sustem/          # XP за текст
│   │   ├── voice_activity/      # XP та повідомлення голосу
│   │   ├── money_system/        # Зарплата за ролі
│   │   ├── censored_words/      # Цензор і тролінг-відповіді
│   │   └── steam_ver/           # Перевірка рангових ролей
│   └── webhook/                 # Панель підключення Steam
├── soundboard/, img/, video/    # Ресурси
└── data/                        # Створюється ботом (не комітиться)
```

## 🚀 Запуск

### Вимоги

- Python **3.11+** (перевірено на 3.13)
- FFmpeg у `PATH` (для голосу)
- Токен Discord-бота з увімкненими інтентами Message Content, Server Members, Presence
- Steam Web API ключ: https://steamcommunity.com/dev/apikey

### Версії залежностей

| Пакет | Версія |
| :--- | :--- |
| disnake[voice] | >= 2.10, < 3 (потрібно 2.10+ для опитувань; перевірено на 2.12) |
| python-dotenv | >= 1.0 |
| aiohttp | >= 3.9 |
| Pillow | >= 10.0 |
| tzdata, yt-dlp | остання |

### Кроки

```bash
git clone https://github.com/matematik1/DiscordBotByMarlBR.git
cd DiscordBotByMarlBR
python -m venv venv
source venv/bin/activate        # Windows: venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env            # Windows: copy .env.example .env
# впишіть значення в .env
python main.py
```

### Змінні середовища (`.env`)

| Змінна | Опис |
| :--- | :--- |
| `BOT_TOKEN` | Токен Discord-бота |
| `STEAM_API_KEY` | Steam Web API ключ (домен при реєстрації: `DiscordBotMalbr`) |
| `STRATZ_API_KEY` | Ключ Stratz API (статистика профілю) |

> ⚠️ Файл `.env` у `.gitignore`. Ніколи не комітьте ключі. Якщо ключ потрапив у git або чат, відкличте його й видайте новий.
> На хостингу впишіть `STEAM_API_KEY` у `.env` (або в змінні середовища панелі).

### Налаштування сервера (`utils/config.py`)

ID каналів, ролей (авто-роль, роль «адекватного», тролі-роль, ранги Dota), ID сервера (`test_guilds` у `main.py`),
а також параметри економіки: `CURRENCY_*`, `SHOP_ROLES`, `POLL_*`, `XP_BOOST_*`, `RANK_*`, `NICKNAME_PRICE`, `TEXT_COIN_*`, `DLE_REWARD_*`.

## 📋 Основні команди

| Команда | Хто | Опис |
| :--- | :--- | :--- |
| `/shop`, `/balance`, `/baltop`, `/pay` | Усі | Економіка та магазин |
| `/dle`, `!dle` | Усі | Гра «вгадай героя дня» |
| `/rank`, `/exp`, `/top` | Усі | Рівень, XP, таблиця лідерів |
| `/dota connect\|profile\|roll\|random\|hero` | Усі | Dota 2 |
| `/duel shootout\|roulette` | Усі | Дуелі |
| `/play`, `/sound` | Усі | Пошук гравців, саундпад |
| `/webhook panel` | Адмін | Надіслати панель підключення |
| `/adm give_exp\|set_lvl\|sync_roles\|clear\|sound\|restart\|close` | Адмін | Адміністрування |
| `!dle_gh` | Адмін | Загадати нового героя DLE |
| `!help` | Усі | Повний список команд |

## 🛡️ Ліцензія

MIT. Створено для спільноти **LEGALIZE** та клану **MarlBR**.
