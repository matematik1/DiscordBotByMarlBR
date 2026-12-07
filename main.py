import logging
import os
import sys
import subprocess
import disnake
from dotenv import load_dotenv
from disnake.ext import commands
from utils.config import SUBCOMMANDS, AUTO_ROLE_ID, SECOND_BOT_ID, VERIFICATION_ROLE_ID

load_dotenv()

# Вмикаємо логи disnake: так видно помилки синхронізації слеш-команд (раніше вони були невидимі)
logging.basicConfig(level=logging.WARNING)
logging.getLogger("disnake").setLevel(logging.INFO)
BOT_TOKEN = os.getenv("BOT_TOKEN")

intents = disnake.Intents.default()
intents.message_content = True
intents.members = True
intents.presences = True

# Бот працює під один сервер, тому ID прописаний жорстко
TEST_GUILDS = [1543687732105052348]

bot = commands.Bot(
    command_prefix="!", 
    intents=disnake.Intents.all(), 
    help_command=None,
    case_insensitive=True,
    test_guilds=TEST_GUILDS
)

bot.is_restarting = False

@bot.event
async def on_ready():
    print(f'Logged in as {bot.user.name} ({bot.user.id})')
    # Діагностика: скільки слеш-команд бот зареєстрував і для яких серверів
    print(f'Слеш-команд зареєстровано: {len(bot.all_slash_commands)}; '
          f'test_guilds: {TEST_GUILDS}; сервери бота: {[g.id for g in bot.guilds]}')

@bot.event
async def on_member_join(member: disnake.Member):

    guild = member.guild
    second_bot = guild.get_member(SECOND_BOT_ID)

    if not second_bot:
        try:
            second_bot = await guild.fetch_member(SECOND_BOT_ID)
        except disnake.NotFound:
            print(f"SECOND_BOT NONE IN SERVER id:{SECOND_BOT_ID} !")
            return

    if second_bot.status != disnake.Status.offline:
        role = guild.get_role(AUTO_ROLE_ID)
        if role is not None:
            await member.add_roles(role)
            print(f'Given AUTO_ROLE {role.name} to {member.name}')
    else:
        role = guild.get_role(VERIFICATION_ROLE_ID)
        if role is not None:
            await member.add_roles(role)
            print(f'Given VERIFICATION_ROLE {role.name} to {member.name}')

@bot.command(name="help", aliases=["h"])
async def help_command(ctx: commands.Context):
    """Список всех модулей и команд бота (тексты для пользователей на русском)."""
    embed = disnake.Embed(
        title="📖 Центр команд бота",
        description="Список доступных модулей и команд:",
        color=disnake.Color.blurple()
    )

    # 1. DOTA 2
    embed.add_field(
        name="🎮 Dota 2 (`!dota` / `!d`)",
        value=(
            "• `!d help` — подробное меню команд Dota 2 (псевдоним: `!d h`)\n"
            "• `!d connect <SteamID>` — привязать Steam-аккаунт\n"
            "• `!d profile [SteamID]` — ранг, винрейт и последние игры\n"
            "• `!d roll [min-max]` — бросить кубик с анимацией (например, `!d roll 100-200`)"
        ),
        inline=False
    )

    # 2. ДОСВІД ТА РІВНІ
    embed.add_field(
        name="✨ Опыт и уровни",
        value=(
            "• `!rank [user]` — ваш уровень и прогресс XP (псевдонимы: `!lvl`, `!level`)\n"
            "• `!top` — таблица лидеров по опыту (псевдонимы: `!t`, `!lider`)"
        ),
        inline=False
    )

    # 3. ЕКОНОМІКА, МАГАЗИН ТА DLE
    embed.add_field(
        name="💰 Экономика и магазин",
        value=(
            "• `!balance [user]` — баланс монет (псевдонимы: `!bal`, `!money`)\n"
            "• `!baltop` — самые богатые участники\n"
            "• `!shop` или `/shop` — магазин: роли, опрос, буст опыта, смена ника\n"
            "• `!pay @user <сумма>` или `/pay` — перевести монеты\n"
            "• `!dle` или `/dle` — угадай героя дня и получи монеты\n"
            "• `!cards` или `/cards` — карточки героев: `open` (пак), `daily` (бесплатно раз в сутки), `auction` (аукцион), "
            "`list`/`collection`, `view`, `sell` (продать дубликаты)"
        ),
        inline=False
    )

    # 4. ПОШУК ГРАВЦІВ (PLAY)
    embed.add_field(
        name="👥 Поиск пати (`!play` / `!p`)",
        value=(
            "• `!play help` — управление лобби и инструкция\n"
            "• `!play q` — открыть интерактивное лобби поиска игроков"
        ),
        inline=False
    )

    embed.add_field(
        name="⚔️ Дуэли (`!duel`)",
        value=(
            "• `!duel @user` — классическая дуэль 50/50\n"
            "• `!duel rr @user` — русская рулетка на 6 раундов"
        ),
        inline=False
    )

    # 5. САУНДПАД
    embed.add_field(
        name="🔊 Саундпад (`!sound` / `!s`)",
        value=(
            "• `!sound help` — команды саундпада\n"
            "• `!sound <name/id>` — проиграть звук в вашем голосовом канале\n"
            "• `!sound stop` — остановить воспроизведение и выйти из голосового"
        ),
        inline=False
    )

    # 6. АДМІНІСТРУВАННЯ
    embed.add_field(
        name="⚙️ Администрирование (`!adm` / `!a`)",
        value=(
            "• `!adm help` — панель инструментов администратора (псевдоним: `!a h`)\n"
            "• `!adm clear <n>` — удалить последние сообщения в канале\n"
            "• `!adm exp <amount> [user]` — добавить или убрать XP\n"
            "• `!adm exp_update` — исправить округление XP и пересчитать уровни (`!a e_u`)\n"
            "• `!dle_gh` — загадать нового героя DLE"
        ),
        inline=False
    )

    embed.set_footer(
        text=f"Запросил {ctx.author.display_name}",
        icon_url=ctx.author.display_avatar.url
    )

    await ctx.send(embed=embed)

EXTENSIONS = [
    "utils.commands.commands_cog",
    "utils.event.event_cog",
    "utils.slash_commands.slash_commands_cog",
    "utils.economy.economy_cog",
    "utils.cards.cards_cog",
    "utils.webhook.webhook_cog",
    "utils.event.voice_activity.voice_activity_msg.voice_msg_cog"
]

for ext in EXTENSIONS:
    bot.load_extension(ext)

if __name__ == "__main__":
    try:
        bot.run(BOT_TOKEN)
    finally:
        if getattr(bot, "is_restarting", False):
            print("Spawning process...")
            subprocess.run([sys.executable, *sys.argv])