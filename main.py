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

EXTENSIONS = [
    "utils.help_cog",
    "utils.commands.commands_cog",
    "utils.event.event_cog",
    "utils.slash_commands.slash_commands_cog",
    "utils.economy.economy_cog",
    "utils.cards.cards_cog",
    "utils.wheel.wheel_cog",
    "utils.rainbow.rainbow_cog",
    "utils.blackjack.blackjack_cog",
    "utils.quests.quests_cog",
    "utils.daily.daily_cog",
    "utils.idea.idea_cog",
    "utils.profile.profile_cog",
    "utils.wrapped.wrapped_cog",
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