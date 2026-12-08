import disnake
from disnake.ext import commands

from .subcom.profile_cmd import handle_profile
from .subcom.connect_cmd import handle_connect
from .subcom.roll_cmd import handle_roll
from .subcom.random_cmd import handle_random
from .subcom.hero_cmd import handle_hero

class DotaSlashCog(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot

    @commands.slash_command(name="dota", description="Dota 2: профиль, привязка Steam, случайный герой")
    async def dota(self, inter: disnake.ApplicationCommandInteraction):
        pass

    @dota.sub_command(name="profile", description="Ранг, винрейт и последние матчи (OpenDota)")
    async def profile(
        self,
        inter: disnake.ApplicationCommandInteraction,
        steam_id: int = commands.Param(default=None, description="32-битный Dota Friend ID (по умолчанию ваш)")
    ):
        await handle_profile(inter, steam_id)

    @dota.sub_command(name="connect", description="Привязать Steam-аккаунт (роль ранга и скидка в магазине)")
    async def connect(
        self,
        inter: disnake.ApplicationCommandInteraction,
        account_id: int = commands.Param(description="Ваш 32-битный Dota Friend ID")
    ):
        await handle_connect(inter, account_id)

    @dota.sub_command(name="roll", description="Бросить кубик с анимацией")
    async def roll(
        self,
        inter: disnake.ApplicationCommandInteraction,
        min_val: int = commands.Param(default=1, description="Минимум"),
        max_val: int = commands.Param(default=100, description="Максимум")
    ):
        await handle_roll(inter, min_val, max_val)

    @dota.sub_command(name="random", description="Случайный герой и сборка предметов")
    async def random(self, inter: disnake.ApplicationCommandInteraction):
        await handle_random(inter)

    @dota.sub_command(name="hero", description="Случайный герой")
    async def hero(self, inter: disnake.ApplicationCommandInteraction):
        await handle_hero(inter)