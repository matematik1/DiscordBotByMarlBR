"""Збирає ProfileData з даних бота: рівень, баланс, картки, дуелі, ранг Dota, лічильники."""
import os
from datetime import date, timedelta
from zoneinfo import ZoneInfo
from datetime import datetime

import disnake

from utils.event.exp_sustem.helpers import get_exp_for_lvl
from utils.storage import get_user_exp, get_user_money
from . import stats
from .achievements import earned_keys
from .model import ProfileData, RarestCard

RANK_IMG_DIR = os.path.join("img", "rang")


def _daily_streak(user_id: int) -> int:
    """Серія щоденних карток; якщо вчора й сьогодні не забирали, серія вже перервана."""
    from utils.cards import storage as cs
    count, last = cs.get_streak(user_id)
    today = datetime.now(ZoneInfo("Europe/Kyiv")).date()
    return count if last in (today.isoformat(), (today - timedelta(days=1)).isoformat()) else 0


def _cards_part(user_id: int, data: ProfileData) -> None:
    from utils.cards import storage as cs
    from utils.cards.data import CARDS, RARITY_COLOR, RARITY_RU, rarity_rank
    normal, foil = cs.get_collection(user_id), cs.get_foils(user_id)
    owned = set(normal) | set(foil)
    data.owned, data.total_cards = len(owned), len(CARDS)
    data.has_legendary = any(CARDS[h].rarity == "legendary" for h in owned)
    if owned:
        best = max(owned, key=lambda h: (rarity_rank(CARDS[h].rarity), h in foil, CARDS[h].power))
        c = CARDS[best]
        data.rarest = RarestCard(c.name, RARITY_RU[c.rarity], RARITY_COLOR[c.rarity], best in foil)


def _duel_part(user_id: int, data: ProfileData) -> None:
    from utils import duel_core
    st = duel_core.get_stats(user_id)
    data.duel_wins, data.duel_losses = st["wins"], st["losses"]
    if data.duel_wins + data.duel_losses:
        ids = [str(r["user_id"]) for r in duel_core.get_top(limit=10 ** 6)]
        if str(user_id) in ids:
            data.duel_place = ids.index(str(user_id)) + 1


def _rank_part(member, data: ProfileData) -> None:
    if not isinstance(member, disnake.Member):
        return
    from utils.play_rank import rank_from_roles
    found = rank_from_roles(member)
    if found:
        data.rank_name, file_name = found
        data.rank_image = os.path.join(RANK_IMG_DIR, file_name)


def collect_profile(member: disnake.abc.User) -> ProfileData:
    """Синхронно читає JSON-файли (швидко); викликається з команди, потім зберігає нові досягнення."""
    uid = member.id
    exp = get_user_exp(uid)
    level, xp = int(exp.get("lvl", 1)), int(exp.get("xp", 0))
    counters = stats.get_counters(uid)
    data = ProfileData(
        name=member.display_name, level=level, xp=xp, xp_need=get_exp_for_lvl(level),
        balance=int(get_user_money(uid).get("money", 0)), daily_streak=_daily_streak(uid),
        duel_streak=counters["duel_streak"], best_duel_streak=counters["best_duel_streak"],
        packs_opened=counters["packs_opened"], dle_solved=counters["dle_solved"], dle_best=counters["dle_best"],
        unlocked_dates=counters["unlocked"],
    )
    _cards_part(uid, data)
    _duel_part(uid, data)
    _rank_part(member, data)
    new = earned_keys(data) - set(counters["unlocked"])
    stats.save_unlocked(uid, new)
    return data
