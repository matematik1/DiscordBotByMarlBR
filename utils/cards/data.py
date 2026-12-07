"""Дані карток: список героїв з картинками, рідкості та вибір випадкових карток."""
import os
import random
import re
from dataclasses import dataclass

from utils.config import CARD_RARITY_WEIGHTS, HEROES_GIF_DIR, HERO_NAME_OVERRIDES
from utils.event.dle.helpers import HeroInfo

# Рідкості від найнижчої до найвищої: назва, колір (RGB) для картки та емодзі
RARITIES = ("common", "rare", "epic", "legendary", "mythic")
RARITY_RU = {"common": "Обычная", "rare": "Редкая", "epic": "Эпическая", "legendary": "Легендарная", "mythic": "Мифическая"}
RARITY_EN = {"common": "COMMON", "rare": "RARE", "epic": "EPIC", "legendary": "LEGENDARY", "mythic": "MYTHIC"}
RARITY_COLOR = {
    "common": (160, 170, 180), "rare": (70, 140, 255),
    "epic": (170, 80, 255), "legendary": (255, 190, 40), "mythic": (255, 60, 100),
}
RARITY_EMOJI = {"common": "⚪", "rare": "🔵", "epic": "🟣", "legendary": "🟡", "mythic": "🔴"}

# Легендарні й міфічні картки: найвпізнаваніші герої (решта: Easy = обычная, Medium = редкая, Hard = эпическая)
LEGENDARY_HEROES = {"Axe", "Crystal Maiden", "Juggernaut", "Phantom Assassin", "Earthshaker"}
# Міфічні: шанс 0.01%, ціна ~10000 монет
MYTHIC_HEROES = {"Anti-Mage", "Invoker", "Pudge", "Shadow Fiend", "Techies"}
_RARITY_BY_COMPLEXITY = {"Easy": "common", "Medium": "rare", "Hard": "epic"}

# Імена файлів з арту, які не збігаються з назвою героя в HeroInfo
_GIF_ALIASES = {"centaur": "Centaur Warrunner"}

ATTRIBUTE_SHORT = {"Strength": "STR", "Agility": "AGI", "Intelligence": "INT", "Universal": "ALL"}
ATTRIBUTE_RU = {"Strength": "Сила", "Agility": "Ловкость", "Intelligence": "Интеллект", "Universal": "Универсал"}


@dataclass(frozen=True)
class Card:
    hero_id: int
    name: str
    rarity: str
    attribute: str
    art_path: str  # шлях до гіф-файлу героя (беремо перший кадр)

    @property
    def power(self) -> int:
        """Число «сили» на картці: діапазон залежить від рідкості, всередині стабільно для героя."""
        low = 1 + rarity_rank(self.rarity) * 20
        return low + (self.hero_id * 37) % 19


def _norm(text: str) -> str:
    return re.sub(r"[^a-z0-9]", "", text.lower())


def _art_by_hero_name() -> dict[str, str]:
    """Звʼязує назву героя (нормалізовану) із шляхом до його картинки в HEROES_GIF_DIR."""
    result: dict[str, str] = {}
    if not os.path.isdir(HEROES_GIF_DIR):
        return result
    prefix = "npc_dota_hero_"
    for filename in os.listdir(HEROES_GIF_DIR):
        if not filename.lower().endswith(".gif"):
            continue
        key = filename[:-4].removeprefix(prefix)
        name = _GIF_ALIASES.get(key) or HERO_NAME_OVERRIDES.get(key, key.replace("_", " ").title())
        result[_norm(name)] = os.path.join(HEROES_GIF_DIR, filename)
    return result


def _build_cards() -> dict[int, Card]:
    arts = _art_by_hero_name()
    cards: dict[int, Card] = {}
    for hero in HeroInfo:
        art = arts.get(_norm(hero["championName"]))
        if art is None:
            continue  # без картинки картку не робимо
        if hero["championName"] in MYTHIC_HEROES:
            rarity = "mythic"
        elif hero["championName"] in LEGENDARY_HEROES:
            rarity = "legendary"
        else:
            rarity = _RARITY_BY_COMPLEXITY.get(hero["complexity"], "rare")
        cards[hero["heroId"]] = Card(hero["heroId"], hero["championName"], rarity, hero["attribute"], art)
    return cards


CARDS: dict[int, Card] = _build_cards()
CARDS_BY_RARITY: dict[str, list[Card]] = {r: [c for c in CARDS.values() if c.rarity == r] for r in RARITIES}


def roll_card() -> Card:
    """Випадкова картка: спочатку рідкість за шансами CARD_RARITY_WEIGHTS, потім герой цієї рідкості."""
    rarities = [r for r in RARITIES if CARDS_BY_RARITY[r]]
    rarity = random.choices(rarities, weights=[CARD_RARITY_WEIGHTS[r] for r in rarities])[0]
    return random.choice(CARDS_BY_RARITY[rarity])


def rarity_rank(rarity: str) -> int:
    return RARITIES.index(rarity)
