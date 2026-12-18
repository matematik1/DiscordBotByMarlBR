import disnake
from disnake.ext import commands
from utils.help import build_section_embed

from utils.commands.adm.subcom.bot_cmd import handle_restart, handle_close
from utils.commands.adm.subcom.exp_cmd import handle_give_exp, handle_set_lvl
from utils.commands.adm.subcom.money_cmd import handle_give_money, handle_take_money
from utils.commands.adm.subcom.sync_cmd import handle_sync_roles
from utils.commands.sound.subcom.admin_mixer_cmd import handle_admin_mixer
from utils.commands.adm.subcom.clear_cmd import handle_clear
# Змінили імпорт: прибрали EXP_ROLE і додали recalculate_all_levels
from utils.storage import recalculate_all_levels
from utils.adm_say import send_as_bot, parse_prefix
from utils.idea.admin import handle_idea_approve, handle_idea_reject, start_reject_all

class AdmCog(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot

    @commands.command(name="adm", aliases=["a"])
    @commands.has_permissions(administrator=True)
    async def adm(self, ctx: commands.Context, action: str = None, *args):
        # 1. Довідка панелі адміністратора
        if not action or action.lower() in ("help", "h"):
            await ctx.send(embed=build_section_embed("adm", ctx.author))
            return

        act = action.lower()

        # 2. Адмінський саунд-мікшер: !adm sound
        if act in ("sound", "s", "mixer"):
            await handle_admin_mixer(ctx, self.bot)
            return

        if act in ("clear", "c"):
                    amount = 10
                    if args and args[0].isdigit():
                        amount = int(args[0])
                    await handle_clear(ctx, amount)
                    return

        # 2b. Повідомлення від імені бота: !adm say #канал [--here|--everyone] [--embed] текст
        if act == "say":
            usage = "❌ Usage: `!adm say #канал [--here|--everyone] [--embed] <текст>`"
            if not ctx.message.channel_mentions:
                await ctx.send(usage)
                return
            channel = ctx.message.channel_mentions[0]
            text, ping, as_embed = parse_prefix(ctx.message.content, channel.id)
            if not text:
                await ctx.send(usage)
                return
            await ctx.send(await send_as_bot(channel, text, ping, as_embed), delete_after=15)
            return

        # 3. Перезавантаження бота: !adm restart
        if act in ("restart", "res"):
            await handle_restart(ctx, self.bot)
            return

        # 4. Вимкнення бота: !adm close (без небезпечного аліасу "e")
        if act in ("close", "shutdown", "stop_bot"):
            await handle_close(ctx, self.bot)
            return

        # 5. Перерахунок рівнів досвіду: !adm exp_update
        if act in ("exp_update", "update_exp", "eu"):
            # Замість видачі ролей тепер просто перераховуємо рівні в базі даних
            updated_count = recalculate_all_levels()
            await ctx.send(f"✅ Successfully recalculated experience and levels for **{updated_count}** database entries.")
            return

        # 6. Синхронізація ролей Dota: !adm sync_roles
        if act in ("sync_roles", "sync", "roles"):
            await handle_sync_roles(ctx)
            return

        # 6b. Схвалення ідеї: !adm idea_approve <id повідомлення або посилання>
        if act in ("idea_approve", "idea", "approve_idea"):
            if not args:
                await ctx.send("❌ Usage: `!adm idea_approve <ID сообщения или ссылка>`")
                return
            await ctx.send(await handle_idea_approve(self.bot, ctx.author, args[0]))
            return

        # 6c. Відхилення ідеї: !adm idea_reject <id/посилання>, всіх без рішення: !adm idea_reject_all
        if act in ("idea_reject", "reject_idea"):
            if not args:
                await ctx.send("❌ Usage: `!adm idea_reject <ID сообщения или ссылка>`")
                return
            await ctx.send(await handle_idea_reject(self.bot, ctx.author, args[0]))
            return
        if act in ("idea_reject_all", "reject_all_ideas"):
            text, view = await start_reject_all(self.bot, ctx.author)
            if view is None:
                await ctx.send(text)
            else:
                await ctx.send(text, view=view)
            return

        # 7. Нарахування досвіду: !adm give_exp @user 500
        if act in ("give_exp", "giveexp", "exp"):
            if not ctx.message.mentions or len(args) < 1:
                await ctx.send("❌ Usage: `!adm give_exp <@user> <amount>`")
                return
            target = ctx.message.mentions[0]
            try:
                amount_str = [arg for arg in args if not arg.startswith("<@")][0]
                amount = int(amount_str)
            except (IndexError, ValueError):
                await ctx.send("❌ Please provide a valid integer amount of XP!")
                return

            await handle_give_exp(ctx, target, amount)
            return

        # 7b. Видача/забирання монет: !adm give_money @user 500 (мінус — забрати), !adm take_money @user 500
        if act in ("give_money", "givemoney", "money", "take_money", "takemoney"):
            take = act in ("take_money", "takemoney")
            if not ctx.message.mentions or len(args) < 1:
                await ctx.send(f"❌ Usage: `!adm {'take_money' if take else 'give_money'} <@user> <amount>`")
                return
            target = ctx.message.mentions[0]
            try:
                amount_str = [arg for arg in args if not arg.startswith("<@")][0]
                amount = int(amount_str)
            except (IndexError, ValueError):
                await ctx.send("❌ Please provide a valid integer amount of coins!")
                return

            if take:
                await handle_take_money(ctx, target, amount)
            else:
                await handle_give_money(ctx, target, amount)
            return

        # 8. Встановлення рівня: !adm set_lvl @user 10
        if act in ("set_lvl", "setlvl", "level"):
            if not ctx.message.mentions or len(args) < 1:
                await ctx.send("❌ Usage: `!adm set_lvl <@user> <level>`")
                return
            target = ctx.message.mentions[0]
            try:
                lvl_str = [arg for arg in args if not arg.startswith("<@")][0]
                lvl = int(lvl_str)
            except (IndexError, ValueError):
                await ctx.send("❌ Please provide a valid integer level!")
                return

            await handle_set_lvl(ctx, target, lvl)
            return

        await ctx.send(f"⚠️ Unknown action `{action}`. Use `!adm help` to see all commands.")

    @adm.error
    async def adm_error(self, ctx: commands.Context, error):
        if isinstance(error, commands.MissingPermissions):
            await ctx.send("❌ You do not have administrator permissions to run this command!")

def setup(bot: commands.Bot):
    bot.add_cog(AdmCog(bot))