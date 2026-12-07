"""Дані карток: список героїв з картинками, рідкості та вибір випадкових карток."""
import os
import random
import zlib
import re
from dataclasses import dataclass

from utils.config import CARD_RARITY_WEIGHTS, HEROES_GIF_DIR, HERO_NAME_OVERRIDES
from utils.event.dle.helpers import HeroInfo

# Рідкості від найнижчої до найвищої: назва, колір (RGB) для картки та емодзі
RARITIES = ("common", "rare", "epic", "mythic", "legendary")
RARITY_RU = {"common": "Обычная", "rare": "Редкая", "epic": "Эпическая", "legendary": "Легендарная", "mythic": "Мифическая"}
RARITY_EN = {"common": "COMMON", "rare": "RARE", "epic": "EPIC", "legendary": "LEGENDARY", "mythic": "MYTHIC"}
RARITY_COLOR = {
    "common": (176, 182, 192), "rare": (74, 144, 255),
    "epic": (176, 92, 255), "mythic": (232, 56, 72), "legendary": (255, 196, 64),
}
RARITY_EMOJI = {"common": "⚪", "rare": "🔵", "epic": "🟣", "mythic": "🔴", "legendary": "🟡"}

# Розподіл (усього 126 героїв): 40 common, 30 rare, 20 epic, 20 mythic, 16 legendary.
# Легендарні та міфічні задані списками, решта ділиться за складністю героя: Hard = epic, далі rare, найпростіші common.
LEGENDARY_HEROES = {
    "Pudge", "Crystal Maiden", "Terrorblade", "Anti-Mage", "Invoker", "Shadow Fiend", "Juggernaut",
    "Phantom Assassin", "Techies", "Faceless Void", "Spectre", "Storm Spirit", "Rubick", "Lina", "Sven", "Axe",
}
MYTHIC_HEROES = {
    "Earthshaker", "Sniper", "Tinker", "Zeus", "Windranger", "Mirana", "Luna", "Drow Ranger", "Queen of Pain",
    "Lion", "Tidehunter", "Slark", "Medusa", "Death Prophet", "Enigma", "Pangolier", "Mars", "Dawnbreaker",
    "Wraith King", "Ember Spirit",
}
RARITY_TARGETS = {"common": 40, "rare": 30, "epic": 20}  # скільки героїв лишається на нижні рідкості
_COMPLEXITY_ORDER = {"Hard": 0, "Medium": 1, "Easy": 2}

# Варіанти героїв (окремі легендарні картки). З'являються лише якщо є файл з артом у CARD_VARIANT_DIR.
VARIANTS = (
    {"hero_id": 1001, "name": "Baby Pudge", "base": "Pudge", "file": "baby_pudge.png"},
    {"hero_id": 1002, "name": "Persona Crystal Maiden", "base": "Crystal Maiden", "file": "persona_crystal_maiden.png"},
)
CARD_VARIANT_DIR = os.path.join("assets", "cards", "variants")

# Імена файлів з арту, які не збігаються з назвою героя в HeroInfo
_GIF_ALIASES = {"centaur": "Centaur Warrunner"}
# GIF під новими внутрішніми назвами Pangolier і Dark Willow: ці герої вже мають свої файли, дублікатів не робимо
_GIF_SKIP = {"armadillo", "sylph"}
# Герої, які завжди common (нові, без особливої рідкості)
FORCED_COMMON = {"Largo"}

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


def _art_by_hero_name() -> dict[str, tuple[str, str]]:
    """Звʼязує назву героя (нормалізовану) з (назва, шлях до картинки) у HEROES_GIF_DIR."""
    result: dict[str, tuple[str, str]] = {}
    if not os.path.isdir(HEROES_GIF_DIR):
        return result
    prefix = "npc_dota_hero_"
    for filename in os.listdir(HEROES_GIF_DIR):
        if not filename.lower().endswith(".gif"):
            continue
        key = filename[:-4].removeprefix(prefix)
        if key in _GIF_SKIP:
            continue
        name = _GIF_ALIASES.get(key) or HERO_NAME_OVERRIDES.get(key, key.replace("_", " ").title())
        result[_norm(name)] = (name, os.path.join(HEROES_GIF_DIR, filename))
    return result


def _build_cards() -> dict[int, Card]:
    arts = _art_by_hero_name()
    heroes = [h for h in HeroInfo if _norm(h["championName"]) in arts]  # без картинки картку не робимо
    known = {_norm(h["championName"]) for h in HeroInfo}
    cards: dict[int, Card] = {}
    rest = []
    for hero in heroes:
        name = hero["championName"]
        rarity = "legendary" if name in LEGENDARY_HEROES else "mythic" if name in MYTHIC_HEROES \
            else "common" if name in FORCED_COMMON else None
        if rarity:
            cards[hero["heroId"]] = Card(hero["heroId"], name, rarity, hero["attribute"], arts[_norm(name)][1])
        else:
            rest.append(hero)
    # Решта за складністю (Hard першими), далі за назвою: перші 20 epic, наступні 30 rare, інші common
    rest.sort(key=lambda h: (_COMPLEXITY_ORDER.get(h["complexity"], 1), h["championName"]))
    epic_n, rare_n = RARITY_TARGETS["epic"], RARITY_TARGETS["rare"]
    for i, hero in enumerate(rest):
        rarity = "epic" if i < epic_n else "rare" if i < epic_n + rare_n else "common"
        cards[hero["heroId"]] = Card(hero["heroId"], hero["championName"], rarity, hero["attribute"],
                                     arts[_norm(hero["championName"])][1])
    # Нові герої, яких ще немає в списку DLE (HeroInfo), але є GIF: автоматично стають common.
    # id стабільний (за назвою), атрибут невідомий, тому Universal.
    for key, (name, path) in sorted(arts.items()):
        if key not in known:
            hero_id = 10000 + zlib.crc32(key.encode()) % 100000
            cards[hero_id] = Card(hero_id, name, "common", "Universal", path)
    # Варіанти (дитячий Пудж, Персона ЦМ): тільки якщо додано арт
    for variant in VARIANTS:
        path = os.path.join(CARD_VARIANT_DIR, variant["file"])
        base = next((h for h in HeroInfo if h["championName"] == variant["base"]), None)
        if base and os.path.isfile(path):
            cards[variant["hero_id"]] = Card(variant["hero_id"], variant["name"], "legendary", base["attribute"], path)
    return cards


def rarity_rank(rarity: str) -> int:
    return RARITIES.index(rarity)


CARDS: dict[int, Card] = _build_cards()
CARDS_BY_RARITY: dict[str, list[Card]] = {r: [c for c in CARDS.values() if c.rarity == r] for r in RARITIES}
# Каталог альбому: від звичайних до легендарних, у межах рідкості за назвою; номер картки = позиція + 1
CATALOG: list[Card] = sorted(CARDS.values(), key=lambda c: (rarity_rank(c.rarity), c.name))
CARD_NUMBER: dict[int, int] = {c.hero_id: i + 1 for i, c in enumerate(CATALOG)}


def roll_card() -> Card:
    """Випадкова картка: спочатку рідкість за шансами CARD_RARITY_WEIGHTS, потім герой цієї рідкості."""
    rarities = [r for r in RARITIES if CARDS_BY_RARITY[r]]
    rarity = random.choices(rarities, weights=[CARD_RARITY_WEIGHTS[r] for r in rarities])[0]
    return random.choice(CARDS_BY_RARITY[rarity])


