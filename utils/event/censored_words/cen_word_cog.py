from .words.censored_words import CENSORED_WORDS
from .words.troll_words import TROLL_WORDS
from utils.config import SANE_ROLE_ID, TROLL_ROLE_ID
import disnake
from disnake.ext import commands
import random
import re
import asyncio

# "Ame" ловимо лише як окреме слово, щоб не чіпати "game", "name", "frame" тощо
AME_PATTERN = re.compile(r"(?<![a-zа-яё0-9])(?:ame|аме)(?![a-zа-яё0-9])")


def is_censored(word: str, text: str) -> bool:
    """Чи містить текст заборонене слово.

    Числа (напр. "67") шукаємо лише як окреме число, щоб не реагувати на "1672" чи "167".
    Інші слова шукаємо як підрядок, як і раніше.
    """
    word = word.lower()
    if word.isdigit():
        return re.search(rf"(?<!\d){re.escape(word)}(?!\d)", text) is not None
    return word in text


class CensoredWords(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.Bot = bot

    @commands.Cog.listener()
    async def on_message(self, message: disnake.Message):
        if message.author.bot:
            return
        # У ЛС немає сервера, а в автора немає ролей і guild_permissions (раніше це ламало обробник)
        if message.guild is None or not isinstance(message.author, disnake.Member):
            return
        if message.author.guild_permissions.administrator:
            return
        if any(role.id == SANE_ROLE_ID for role in message.author.roles):
            return

        content_lower = message.content.lower()

        if "!" in content_lower or "." in content_lower:
            return

        for word in CENSORED_WORDS:
            if is_censored(word, content_lower):
                try:
                    await message.delete()

                    await message.channel.send(
                        f"Эй, {message.author.mention}, не называй его так, чертов скитер.",
                        delete_after=5.0
                    )
                except disnake.Forbidden:
                    print(f"ADMIN PIDORAS DAI PRAVA")
                except disnake.HTTPException as e:
                    print(f"HTTP EROR: {e}")

                # Повідомлення вже видалене, далі перевіряти немає сенсу
                return

        if AME_PATTERN.search(content_lower):
            try:
                await message.delete()

                await message.channel.send(
                    f"О, любимый Ame снова не чемпион The International, опять вторые.",
                    delete_after=3.0
                )
            except disnake.Forbidden:
                print(f"ADMIN PIDORAS DAI PRAVA")
            except disnake.HTTPException as e:
                print(f"HTTP EROR: {e}")

        content_lower = message.content.lower().strip()

        normalized_content = re.sub(
            r"[!?.,]+$",
            "",
            content_lower
        ).strip()

        for trigger, responses in TROLL_WORDS.items():

            if normalized_content == trigger.lower():

                try:
                    if any(role.id == int(TROLL_ROLE_ID) for role in message.author.roles):
                        try:
                            # add_roles потребує обʼєкт ролі, а не число (ID)
                            troll_role = message.guild.get_role(TROLL_ROLE_ID)
                            await message.author.add_roles(troll_role)
                        except Exception as e:
                            print(f"Error in given troll role: {e}")

                    response = random.choice(responses)

                    await message.channel.send(
                        f"{message.author.mention} {response}",
                        delete_after=5.0
                    )

                    await asyncio.sleep(5)
                    try:
                        await message.delete()
                    except disnake.NotFound:
                        pass

                except disnake.Forbidden:
                    print("ADMIN PIDORAS DAI PRAVA")

                except disnake.HTTPException as e:
                    print(f"HTTP ERROR: {e}")

                return
    
def setup(bot: commands.Bot):
    bot.add_cog(CensoredWords(bot))