"""Розіграш карток: шанси рідкості, гарант (pity), герой тижня, преміум-пак, foil, події."""
import random
from datetime import date

from utils.config import (
    CARD_EVENTS, CARD_FEATURED_CHANCE, CARD_FOIL_CHANCE, CARD_FOIL_FEATURED_CHANCE, CARD_PITY, CARD_PREMIUM_EPIC_MULT,
    CARD_PREMIUM_MIN_RARITY, CARD_RARITY_WEIGHTS,
)
from utils.event.dle.storage import current_date
from . import storage
from .data import CARDS_BY_RARITY, CATALOG, RARITIES, Card, rarity_rank


def featured_hero(today: date | None = None) -> Card | None:
    """Герой тижня: щопонеділка наступна картка за алфавітом, будь-яка крім легендарних (стабільно для всіх)."""
    pool = sorted((c for c in CATALOG if c.rarity != "legendary"), key=lambda c: c.name)
    if not pool:
        return None
    year, week, _ = (today or date.fromisoformat(current_date())).isocalendar()
    return pool[(year * 53 + week) % len(pool)]


def active_event(today: date | None = None) -> dict | None:
    """Поточна подія з CARD_EVENTS (діапазон дат ММ-ДД може переходити через Новий рік)."""
    today = today or date.fromisoformat(current_date())
    key = today.strftime("%m-%d")
    for event in CARD_EVENTS:
        start, end = event["start"], event["end"]
        if (start <= key <= end) if start <= end else (key >= start or key <= end):
            return event
    return None


def _pick(min_rank: int, premium: bool) -> Card:
    """Випадкова картка рідкості не нижче min_rank за вагами (у преміумі epic+ частіші)."""
    rarities = [r for r in RARITIES if CARDS_BY_RARITY[r] and rarity_rank(r) >= min_rank]
    weights = [CARD_RARITY_WEIGHTS[r] * (CARD_PREMIUM_EPIC_MULT if premium and rarity_rank(r) >= rarity_rank("epic") else 1)
               for r in rarities]
    return random.choice(CARDS_BY_RARITY[random.choices(rarities, weights=weights)[0]])


def roll_pack(user_id: int, count: int, premium: bool = False) -> list[tuple[Card, bool]]:
    """Розігрує `count` карток для гравця: [(картка, foil)]. Оновлює лічильники гаранту."""
    pity = storage.get_pity(user_id)
    featured = featured_hero()
    base_rank = rarity_rank(CARD_PREMIUM_MIN_RARITY) if premium else 0
    result = []
    for _ in range(count):
        for key in pity:
            pity[key] += 1
        # Гарант: від найвищого до найнижчого; 0 = вимкнено
        if CARD_PITY["legendary"] and pity["legendary"] >= CARD_PITY["legendary"]:
            card = random.choice(CARDS_BY_RARITY["legendary"])
        elif CARD_PITY["mythic"] and pity["mythic"] >= CARD_PITY["mythic"]:
            card = _pick(rarity_rank("mythic"), premium)
        elif CARD_PITY["epic"] and pity["epic"] >= CARD_PITY["epic"]:
            card = _pick(rarity_rank("epic"), premium)
        elif featured and random.random() * 100 < CARD_FEATURED_CHANCE:
            card = featured
        else:
            card = _pick(base_rank, premium)
        foil_chance = CARD_FOIL_FEATURED_CHANCE if featured and card.hero_id == featured.hero_id else CARD_FOIL_CHANCE
        rank = rarity_rank(card.rarity)
        if rank >= rarity_rank("epic"):
            pity["epic"] = 0
        if rank >= rarity_rank("mythic"):
            pity["mythic"] = 0
        if card.rarity == "legendary":
            pity["legendary"] = 0
        result.append((card, random.random() * 100 < foil_chance))
    storage.set_pity(user_id, pity)
    return result
