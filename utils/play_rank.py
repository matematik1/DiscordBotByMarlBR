"""Визначення рангу для значка на аватарці в пошуку команди (!play, /play).

Раніше значок бралась лише з числа MMR. У слеш-команді MMR це вибір зі списку
("Any", "Herald / Guardian"...), число не парситься, тому всім показувався найнижчий
ранг (Herald / RECRUT). Тепер порядок такий:
1. Якщо введено число MMR (наприклад 3000, 4k, 4.5k), ранг береться з нього.
2. Інакше береться найвища рангова роль учасника на сервері (DOTA_RANK_ID).
3. Якщо ні MMR, ні ролі немає, значок не малюється.
"""
import re

import disnake

from utils.config import DOTA_RANK_ID
from utils.slash_commands.play.helpers import get_rank_info

# Назви рангів за рівнями ролей (рівень 8 це Immortal з окремою картинкою)
TIER_NAMES = {1: "Herald", 2: "Guardian", 3: "Crusader", 4: "Archon",
              5: "Legend", 6: "Ancient", 7: "Divine", 8: "Immortal"}


def parse_mmr(text: str) -> int | None:
    """Перетворює введений текст на MMR: "3000", "3000mmr", "4k", "4.5k". Інакше None."""
    match = re.fullmatch(r"\s*(\d+(?:[.,]\d+)?)\s*(k|к)?\s*(?:mmr|ммр)?\s*", str(text).lower())
    if not match:
        return None
    value = float(match.group(1).replace(",", "."))
    if match.group(2):
        value *= 1000
    return int(value)


def rank_from_roles(member: disnake.Member) -> tuple[str, str] | None:
    """(назва, файл картинки) за найвищою ранговою роллю учасника або None."""
    owned = {r.id for r in member.roles}
    tiers = [tier for tier, role_id in DOTA_RANK_ID.items() if role_id in owned]
    if not tiers:
        return None
    tier = max(tiers)
    if tier >= 8:
        return "Immortal", "Titan.png"
    return TIER_NAMES.get(tier, str(tier)), f"Rank{tier} (3).png"


def resolve_rank(member: disnake.Member, mmr_text: str) -> tuple[str, str, int | None] | None:
    """Повертає (назва рангу, файл картинки, MMR або None) або None, якщо рангу немає."""
    mmr = parse_mmr(mmr_text)
    if mmr is not None:
        name, file_name = get_rank_info(mmr)
        return name, file_name, mmr
    by_role = rank_from_roles(member)
    if by_role:
        return by_role[0], by_role[1], None
    return None
