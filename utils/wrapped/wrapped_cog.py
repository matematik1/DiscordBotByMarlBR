"""Dota 2 Wrapped: /wrapped та !wrapped. Підсумки року з OpenDota слайдами з кнопками перегортання.

Працює лише для тих, хто привʼязав Steam (/dota connect). Дані й кеш: api.py, підрахунок: compute.py,
малювання: render.py. Усі PNG рендеряться заздалегідь в окремому потоці, кнопки лише міняють картинку.
"""
import asyncio
import io
import logging
import random
import time

import aiohttp
import disnake
from disnake.ext import commands

from utils.config import WRAPPED_CONNECT_CHANNEL_ID, WRAPPED_ROLE_ID, WRAPPED_VIEW_TIMEOUT, WRAPPED_YEAR
from utils.storage import get_user_steam_id
from .api import WrappedError, get_wrapped
from .render import Slide, build_slides

log = logging.getLogger(__name__)
COOLDOWN = 20          # секунд між запусками одного користувача
ACCENT = 0x7B4DFF
_last_run: dict[int, float] = {}
_busy: set[int] = set()


def not_connected_text() -> str:
    return (f"❌ Для итогов года нужен подключённый Steam-аккаунт. Подключите его в канале "
            f"<#{WRAPPED_CONNECT_CHANNEL_ID}> (команда `/dota connect`) и повторите `/wrapped`.")


class WrappedView(disnake.ui.View):
    """Перегортання слайдів. Слайд-вікторина (key == "quiz") показує кнопки з героями замість «Дальше»."""

    def __init__(self, author_id: int, slides: list[Slide], data: dict, name: str, member: disnake.Member | None = None):
        super().__init__(timeout=WRAPPED_VIEW_TIMEOUT)
        self.member = member
        self.author_id, self.slides, self.name = author_id, slides, name
        self.i = 0
        self.message: disnake.Message | None = None
        self.notice = ""
        heroes = [h["hero"] for h in data["heroes_top"][:4]]
        self.correct = heroes[0]
        self.options = heroes[:]
        random.Random(author_id + data["total"]).shuffle(self.options)
        self._rebuild()

    # --- побудова повідомлення
    def current(self) -> Slide:
        return self.slides[self.i]

    def payload(self) -> dict:
        s = self.current()
        file = disnake.File(io.BytesIO(s.jpg), filename=f"wrapped_{s.key}.jpg")
        text = self.notice if s.key == "heroes" and self.notice else s.caption
        embed = disnake.Embed(color=ACCENT, description=text or None)
        embed.set_image(file=file)
        embed.set_footer(text=f"Dota 2 Wrapped {WRAPPED_YEAR} · слайд {self.i + 1}/{len(self.slides)}")
        return {"embed": embed, "view": self, "attachments": None}

    def _rebuild(self):
        self.clear_items()
        s = self.current()
        if s.key == "quiz":
            for hero in self.options:
                btn = disnake.ui.Button(label=hero[:80], style=disnake.ButtonStyle.primary, row=0 if self.options.index(hero) < 2 else 1)
                btn.callback = self._make_answer(hero)
                self.add_item(btn)
        sel = disnake.ui.StringSelect(
            placeholder="Перейти к слайду…", row=2,
            options=[disnake.SelectOption(label=f"{n + 1}. {sl.title}"[:100], value=str(n), default=n == self.i)
                     for n, sl in enumerate(self.slides[:25])])
        sel.callback = self._jump
        self.add_item(sel)
        back = disnake.ui.Button(label="Назад", emoji="◀", style=disnake.ButtonStyle.secondary, row=3, disabled=self.i == 0)
        back.callback = self._back
        self.add_item(back)
        if s.key == "quiz":
            nxt = disnake.ui.Button(label="Пропустить", style=disnake.ButtonStyle.secondary, row=3)
        else:
            last = self.i == len(self.slides) - 1
            nxt = disnake.ui.Button(label="Сначала" if last else "Дальше", emoji="⏮" if last else "▶",
                                    style=disnake.ButtonStyle.primary, row=3)
        nxt.callback = self._next
        self.add_item(nxt)

    async def _show(self, inter: disnake.MessageInteraction, i: int):
        self.i = i % len(self.slides)
        if self.current().key == "quiz":
            self.notice = ""
        self._rebuild()
        await inter.response.edit_message(**self.payload())
        if self.i == len(self.slides) - 1:
            await self._award_role(inter)

    async def _award_role(self, inter: disnake.MessageInteraction):
        """Дійшов до кінця: видаємо роль «2026» (один раз; без прав чи ролі бот просто пише в лог)."""
        member = self.member
        if not WRAPPED_ROLE_ID or not isinstance(member, disnake.Member):
            return
        role = member.guild.get_role(WRAPPED_ROLE_ID)
        if role is None or role in member.roles:
            return
        try:
            await member.add_roles(role, reason="Dota 2 Wrapped: дійшов до останнього слайда")
        except (disnake.Forbidden, disnake.HTTPException):
            log.warning("wrapped: не вдалося видати роль %s користувачу %s (права бота або ієрархія ролей)", WRAPPED_ROLE_ID, member.id)
            return
        try:
            await inter.followup.send(f"🎁 Вы досмотрели итоги до конца и получили роль {role.mention}!", ephemeral=True)
        except disnake.HTTPException:
            pass

    # --- обробники
    async def interaction_check(self, inter: disnake.MessageInteraction) -> bool:
        if inter.author.id != self.author_id:
            await inter.response.send_message("Это чужие итоги. Свои можно открыть командой `/wrapped`.", ephemeral=True)
            return False
        return True

    async def _back(self, inter):
        await self._show(inter, self.i - 1)

    async def _next(self, inter):
        await self._show(inter, self.i + 1)

    async def _jump(self, inter: disnake.MessageInteraction):
        await self._show(inter, int(inter.values[0]))

    def _make_answer(self, hero: str):
        async def cb(inter: disnake.MessageInteraction):
            self.notice = ("✅ Верно! Ты знаешь себя." if hero == self.correct
                           else f"❌ Мимо. Чаще всего ты пикал **{self.correct}**.")
            await self._show(inter, self.i + 1)
        return cb

    async def on_timeout(self):
        for item in self.children:
            item.disabled = True
        if self.message:
            try:
                await self.message.edit(view=self)
            except disnake.HTTPException:
                pass


async def _fetch_avatar(url: str | None) -> bytes | None:
    """Steam-аватар за посиланням з OpenDota; None, якщо немає чи не завантажився (тоді беремо Discord)."""
    if not url or not url.startswith("https://"):
        return None
    try:
        async with aiohttp.ClientSession(trust_env=True) as session:
            async with session.get(url, timeout=aiohttp.ClientTimeout(total=6)) as r:
                if r.status == 200:
                    body = await r.read()
                    return body if len(body) < 2_000_000 else None
    except Exception:
        log.info("wrapped: Steam-аватар недоступний")
    return None


async def _prepare(member: disnake.Member):
    """Повертає (slides, data) або текст помилки."""
    account_id = get_user_steam_id(member.id)
    if not account_id:
        return not_connected_text()
    if member.id in _busy:
        return "⏳ Ваши итоги уже готовятся, подождите немного."
    wait = COOLDOWN - (time.monotonic() - _last_run.get(member.id, -1e9))
    if wait > 0:
        return f"⏳ Подождите {int(wait) + 1} с. перед следующим запуском."
    _busy.add(member.id)
    _last_run[member.id] = time.monotonic()
    try:
        data = await get_wrapped(int(account_id))
        avatar = await _fetch_avatar(data.get("avatar_url"))      # спершу аватар зі Steam/Dota (OpenDota)
        if avatar is None:                                          # запасний варіант: аватар у Discord
            try:
                avatar = await asyncio.wait_for(member.display_avatar.replace(size=256, format="png").read(), timeout=5)
            except Exception:
                log.warning("wrapped: не вдалося завантажити аватар %s", member.id)
        slides = await asyncio.to_thread(build_slides, data, member.display_name, avatar)
        return slides, data
    except WrappedError as e:
        _last_run.pop(member.id, None)
        return f"❌ {e}"
    except Exception:
        log.exception("wrapped: помилка для %s", member.id)
        _last_run.pop(member.id, None)
        return "❌ Не удалось собрать итоги. Попробуйте позже."
    finally:
        _busy.discard(member.id)


WAIT_TEXT = "⏳ Собираю ваши итоги года из OpenDota. Первый раз это может занять до минуты…"


class WrappedCog(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot

    @commands.slash_command(name="wrapped", description=f"Dota 2 Wrapped {WRAPPED_YEAR}: итоги вашего года в Dota 2")
    async def wrapped(self, inter: disnake.ApplicationCommandInteraction):
        if not get_user_steam_id(inter.author.id):
            await inter.response.send_message(not_connected_text(), ephemeral=True)
            return
        await inter.response.defer()
        await inter.edit_original_response(content=WAIT_TEXT)
        result = await _prepare(inter.author)
        if isinstance(result, str):
            await inter.edit_original_response(content=result)
            return
        slides, data = result
        view = WrappedView(inter.author.id, slides, data, inter.author.display_name, inter.author)
        await inter.edit_original_response(content=None, **view.payload())
        view.message = await inter.original_response()

    @commands.command(name="wrapped", aliases=["итоги", "wrap"])
    async def wrapped_prefix(self, ctx: commands.Context):
        """Dota 2 Wrapped: !wrapped"""
        if not get_user_steam_id(ctx.author.id):
            await ctx.send(not_connected_text())
            return
        wait_msg = await ctx.send(WAIT_TEXT)
        result = await _prepare(ctx.author)
        if isinstance(result, str):
            await wait_msg.edit(content=result)
            return
        slides, data = result
        view = WrappedView(ctx.author.id, slides, data, ctx.author.display_name, ctx.author)
        await wait_msg.edit(content=None, **view.payload())
        view.message = wait_msg


def setup(bot: commands.Bot):
    bot.add_cog(WrappedCog(bot))
