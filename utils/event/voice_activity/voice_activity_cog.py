import disnake
from disnake.ext import commands, tasks
import time
from utils.event.exp_sustem.helpers import check_level_up 
from utils.storage import add_user_exp, update_user_exp_and_lvl
import random
from utils.economy.state import xp_multiplier

class VoiceActivity(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot
        self.voice_check_loop.start()

    def cog_unload(self):
        self.voice_check_loop.cancel()

    @tasks.loop(seconds=240)
    async def voice_check_loop(self):
        # Переменная current_time не используется, но можно оставить или убрать

        for guild in self.bot.guilds:
            for voice_chanel in guild.voice_channels:
                for member in voice_chanel.members:
                    if member.bot:
                        continue
                    if not member.voice:
                        continue
                    if member.voice.self_mute or member.voice.self_deaf or member.voice.mute or member.voice.deaf:
                        continue

                    user_id = member.id
                    # ✂️ УДАЛЕНО: строка last_check = self.cooldowns.get(user_id, 0), которая вызывала ошибку

                    from utils.quests.core import safe_record  # тижневі квести: 240 с = 4 хв активності
                    safe_record(user_id, "voice_minutes", 4, member.display_name)

                    earned_xp = random.randint(1, 15) * xp_multiplier(user_id)  # бустер з магазину
                    user_data = add_user_exp(user_id, earned_xp, username=member.display_name)

                    current_xp = user_data.get("xp", 0)
                    current_lvl = user_data.get("lvl", 1)

                    remaining_xp, new_lvl, did_level_up = check_level_up(current_xp, current_lvl)

                    if did_level_up:
                        update_user_exp_and_lvl(user_id, remaining_xp, new_lvl, username=member.display_name)

    @voice_check_loop.before_loop
    async def before_voice_check_loop(self):
        await self.bot.wait_until_ready()

def setup(bot: commands.Bot):
    bot.add_cog(VoiceActivity(bot))
