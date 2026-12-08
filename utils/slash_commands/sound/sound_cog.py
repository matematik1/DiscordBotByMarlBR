import disnake
from disnake.ext import commands
from utils.help import build_section_embed

from .subcom.user_sound_cmd import handle_sound_menu, handle_play_named
from .subcom.stop_cmd import handle_sound_stop
from .subcom.admin_mixer_cmd import handle_admin_mixer
from .mixer import find_sound_matches


class SoundSlashCog(commands.Cog):
    """Slash sound commands: /sound ..."""

    def __init__(self, bot: commands.Bot):
        self.bot = bot

    @commands.slash_command(
        name="sound",
        description="Саундпад: звуки в голосовом канале",
    )
    async def sound(self, inter: disnake.ApplicationCommandInteraction):
        # Do not respond here. Child commands own the interaction response.
        return

    @sound.sub_command(name="help", description="Справка по саундпаду")
    async def help(self, inter: disnake.ApplicationCommandInteraction):
        await inter.response.send_message(embed=build_section_embed("sound", inter.author), ephemeral=True)

    @sound.sub_command(name="menu", description="Открыть микшер звуков")
    async def menu(self, inter: disnake.ApplicationCommandInteraction):
        await handle_sound_menu(inter, self.bot)

    @sound.sub_command(name="stop", description="Остановить звук и выйти из голосового")
    async def stop(self, inter: disnake.ApplicationCommandInteraction):
        await handle_sound_stop(inter)

    @sound.sub_command(
        name="play",
        description="Сразу проиграть звук без микшера",
    )
    async def play(
        self,
        inter: disnake.ApplicationCommandInteraction,
        name: str = commands.Param(
            description="Название звука или ключевое слово",
            autocomplete=True,
        ),
    ):
        await handle_play_named(inter, self.bot, name)

    @play.autocomplete("name")
    async def sound_autocomplete(
        self,
        inter: disnake.ApplicationCommandInteraction,
        current: str,
    ):
        matches = find_sound_matches(current, limit=25)

        return [
            disnake.OptionChoice(
                name=(
                    f"{file_name.rsplit('/', 1)[-1].rsplit('.', 1)[0]}"
                    if "/" not in file_name
                    else (
                        f"{file_name.rsplit('/', 2)[-2]} / "
                        f"{file_name.rsplit('/', 1)[-1].rsplit('.', 1)[0]}"
                    )
                )[:100],
                value=file_name[:100],
            )
            for file_name in matches
        ]


def setup(bot: commands.Bot):
    bot.add_cog(SoundSlashCog(bot))
