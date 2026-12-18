import disnake
from disnake.ext import commands

from .subcom.bot_cmd import handle_restart, handle_close
from .subcom.exp_cmd import handle_give_exp, handle_set_lvl
from .subcom.money_cmd import handle_give_money, handle_take_money
from .subcom.sync_cmd import handle_sync_roles
from utils.slash_commands.sound.subcom.admin_mixer_cmd import handle_admin_mixer
from utils.slash_commands.adm.subcom.clear_cmd import handle_clear
from utils.slash_commands.adm.subcom.update_cmd import handle_update
from utils.config import UPDATES_CHANNEL_ID
from utils.adm_say import handle_say
from utils.idea.admin import handle_idea_approve, handle_idea_reject, start_reject_all

class AdmSlashCog(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot

    # Базовая слеш-команда: доступна ТОЛЬКО администраторам сервера
    @commands.slash_command(
        name="adm",
        description="Админ-панель (только для администраторов)",
        default_member_permissions=disnake.Permissions(administrator=True)
    )
    async def adm(self, inter: disnake.ApplicationCommandInteraction):
        pass

    # 1. /adm give_exp <user> <amount>
    @adm.sub_command(name="give_exp", description="Выдать или забрать XP")
    async def give_exp(
        self,
        inter: disnake.ApplicationCommandInteraction,
        user: disnake.Member = commands.Param(description="Участник сервера"),
        amount: int = commands.Param(description="Сколько XP")
    ):
        await handle_give_exp(inter, user, amount)

    # 1b. /adm give_money <user> <amount> (отрицательное число забирает монеты)
    @adm.sub_command(name="give_money", description="Выдать или забрать монеты (отрицательное число = забрать)")
    async def give_money(
        self,
        inter: disnake.ApplicationCommandInteraction,
        user: disnake.Member = commands.Param(description="Участник сервера"),
        amount: int = commands.Param(description="Сколько монет (отрицательное — забрать)")
    ):
        await handle_give_money(inter, user, amount)

    # 1c. /adm take_money <user> <amount>
    @adm.sub_command(name="take_money", description="Забрать монеты у участника (баланс не уйдёт ниже 0)")
    async def take_money(
        self,
        inter: disnake.ApplicationCommandInteraction,
        user: disnake.Member = commands.Param(description="Участник сервера"),
        amount: int = commands.Param(description="Сколько монет забрать")
    ):
        await handle_take_money(inter, user, amount)

    # 2. /adm set_lvl <user> <level>
    @adm.sub_command(name="set_lvl", description="Установить точный уровень")
    async def set_lvl(
        self,
        inter: disnake.ApplicationCommandInteraction,
        user: disnake.Member = commands.Param(description="Участник сервера"),
        level: int = commands.Param(description="Новый уровень")
    ):
        await handle_set_lvl(inter, user, level)

    # 3. /adm sync_roles
    @adm.sub_command(name="sync_roles", description="Обновить роли рангов Dota у всех привязанных")
    async def sync_roles(self, inter: disnake.ApplicationCommandInteraction):
        await handle_sync_roles(inter)

    # 4. /adm restart
    @adm.sub_command(name="restart", description="Безопасно перезапустить бота")
    async def restart(self, inter: disnake.ApplicationCommandInteraction):
        await handle_restart(inter, self.bot)

    # 5. /adm close
    @adm.sub_command(name="close", description="Полностью выключить бота")
    async def close(self, inter: disnake.ApplicationCommandInteraction):
        await handle_close(inter, self.bot)

    # 6. /adm sound
    @adm.sub_command(name="sound", description="Админский микшер: громкость, повтор, сохранение")
    async def adm_sound(self, inter: disnake.ApplicationCommandInteraction):
        await handle_admin_mixer(inter, self.bot)

    @adm.sub_command(name="clear", description="Удалить последние сообщения в канале")
    async def clear(
        self, 
        inter: disnake.ApplicationCommandInteraction,
        amount: int = commands.Param(default=10, description="Сколько сообщений удалить (максимум 150)")
    ):
        await handle_clear(inter, amount)

    # 8. /adm update [channel_id] — анонс оновлення бота (текст вводиться у модальному вікні)
    @adm.sub_command(name="update", description="Опубликовать анонс обновления бота")
    async def update(
        self,
        inter: disnake.ApplicationCommandInteraction,
        channel_id: str = commands.Param(
            default=str(UPDATES_CHANNEL_ID),
            description="ID канала (по умолчанию канал обновлений)"
        ),
        ping: str = commands.Param(
            default="here", choices={"@here": "here", "@everyone": "everyone", "Без упоминания": "none"},
            description="Кого упомянуть (по умолчанию @here)"
        )
    ):
        await handle_update(inter, self.bot, channel_id, ping)

    @adm.sub_command(name="say", description="Отправить сообщение от имени бота в канал")
    async def say(
        self,
        inter: disnake.ApplicationCommandInteraction,
        channel: disnake.abc.GuildChannel = commands.Param(
            description="Канал", channel_types=[disnake.ChannelType.text, disnake.ChannelType.news]),
        ping: str = commands.Param(
            default="none", choices={"@here": "here", "@everyone": "everyone", "Без упоминания": "none"},
            description="Кого упомянуть (по умолчанию никого)"),
        embed: bool = commands.Param(default=False, description="Отправить как embed"),
    ):
        await handle_say(inter, channel, ping, embed)

    # /adm idea_approve <message_id> — схвалити ідею (альтернатива кнопці)
    @adm.sub_command(name="idea_approve", description="Одобрить идею (+10к монет, +15к XP автору)")
    async def idea_approve(
        self,
        inter: disnake.ApplicationCommandInteraction,
        message: str = commands.Param(description="ID сообщения с идеей или ссылка на него")
    ):
        await inter.response.defer(ephemeral=True)
        result = await handle_idea_approve(self.bot, inter.author, message)
        await inter.edit_original_response(content=result)

    @adm.sub_command(name="idea_reject", description="Отклонить идею (текст зачёркивается, без наград)")
    async def idea_reject(
        self,
        inter: disnake.ApplicationCommandInteraction,
        message: str = commands.Param(description="ID сообщения с идеей или ссылка на него")
    ):
        await inter.response.defer(ephemeral=True)
        await inter.edit_original_response(content=await handle_idea_reject(self.bot, inter.author, message))

    @adm.sub_command(name="idea_reject_all", description="Отклонить все идеи, по которым ещё нет решения")
    async def idea_reject_all(self, inter: disnake.ApplicationCommandInteraction):
        await inter.response.defer(ephemeral=True)
        text, view = await start_reject_all(self.bot, inter.author)
        if view is None:
            await inter.edit_original_response(content=text)
        else:
            await inter.edit_original_response(content=text, view=view)
