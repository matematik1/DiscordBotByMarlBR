"""Фонова частина DLE: щоденна зміна героя та реєстрація persistent-панелі."""
from disnake.ext import commands, tasks

from .game import ensure_daily_hero, new_daily_hero
from .views import DLEView


class DLEEventCog(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot

    async def cog_load(self):
        # Реєструємо persistent view, щоб кнопки старих повідомлень працювали після рестарту
        self.bot.add_view(DLEView())
        self.dle_loop.start()

    def cog_unload(self):
        self.dle_loop.cancel()

    def generate_daily_hero(self) -> dict:
        """Примусово загадує нового героя (використовується адмін-командою)."""
        return new_daily_hero()

    @tasks.loop(minutes=15)
    async def dle_loop(self):
        # Якщо настала нова доба за Києвом, ensure_daily_hero загадає нового героя
        ensure_daily_hero()

    @dle_loop.before_loop
    async def before_dle_loop(self):
        await self.bot.wait_until_ready()
