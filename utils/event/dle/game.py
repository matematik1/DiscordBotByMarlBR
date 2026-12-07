"""Ігрова логіка DLE: пошук героя за назвою, порівняння з загаданим, нагорода."""
import random
import re

from utils.config import (
    DLE_FULL_REWARD_ATTEMPTS, DLE_MIN_COINS, DLE_MIN_XP, DLE_PENALTY_COINS,
    DLE_PENALTY_XP, DLE_REWARD_COINS, DLE_REWARD_XP,
)
from .helpers import HeroInfo
from . import storage

# Швидкий доступ до героя за id
HEROES_BY_ID = {hero["heroId"]: hero for hero in HeroInfo}

# Поширені скорочення, які гравці вводять замість повної назви
ALIASES = {
    "am": "Anti-Mage", "sf": "Shadow Fiend", "pa": "Phantom Assassin",
    "ck": "Chaos Knight", "wk": "Wraith King", "qop": "Queen of Pain",
    "tb": "Terrorblade", "np": "Nature's Prophet", "ww": "Winter Wyvern",
    "od": "Outworld Destroyer", "cm": "Crystal Maiden", "dk": "Dragon Knight",
    "ta": "Templar Assassin", "pl": "Phantom Lancer", "bh": "Bounty Hunter",
    "lc": "Legion Commander", "ns": "Night Stalker", "sb": "Spirit Breaker",
    "kotl": "Keeper of the Light", "wd": "Witch Doctor", "sk": "Sand King",
    "et": "Elder Titan", "es": "Earth Spirit", "ember": "Ember Spirit",
    # Pangolier, Dark Willow, Largo: скорочення та назви кирилицею
    "pango": "Pangolier", "armadillo": "Pangolier", "панголієр": "Pangolier", "панголиер": "Pangolier",
    "панго": "Pangolier", "армадилло": "Pangolier",
    "dw": "Dark Willow", "sylph": "Dark Willow", "вилка": "Dark Willow", "вилочка": "Dark Willow",
    "ларго": "Largo",
}

# Російські підписи для значень (назви героїв лишаються англійською)
RU_VALUES = {
    "Male": "Муж.", "Female": "Жен.", "Other": "Другое",
    "Strength": "Сила", "Agility": "Ловкость", "Intelligence": "Интеллект", "Universal": "Универсал",
    "Melee": "Ближний", "Ranged": "Дальний",
    "Easy": "Легкий", "Medium": "Средний", "Hard": "Сложный",
    "Carry": "Керри", "Midlane": "Мид", "Offlane": "Оффлейн",
    "Support": "Саппорт", "Hard Support": "Хард-саппорт",
}


def _normalize(text: str) -> str:
    """Нижній регістр і без пробілів/розділових знаків: "Anti Mage" == "anti-mage"."""
    return re.sub(r"[^a-z0-9а-яёіїєґ]", "", text.lower())


def find_hero(query: str) -> tuple[dict | None, list[str]]:
    """Шукає героя за введеним текстом.

    Повертає (герой, підказки). Герой знайдений, якщо є точний збіг, скорочення
    або єдиний варіант за початком/частиною назви. Інакше герой None, а в
    підказках до 5 схожих назв.
    """
    key = _normalize(query)
    if not key:
        return None, []

    # 1. Скорочення (напр. "pa") та точний збіг
    alias_target = ALIASES.get(key)
    if alias_target:
        key = _normalize(alias_target)
    for hero in HeroInfo:
        if _normalize(hero["championName"]) == key:
            return hero, []

    # 2. Збіг за початком назви, потім за будь-якою частиною
    starts = [h for h in HeroInfo if _normalize(h["championName"]).startswith(key)]
    contains = [h for h in HeroInfo if key in _normalize(h["championName"])]
    candidates = starts or contains
    if len(candidates) == 1:
        return candidates[0], []
    return None, [h["championName"] for h in candidates[:5]]


def _status_list(guess_values: list[str], target_values: list[str]) -> str:
    """✅ повний збіг множин, 🟡 часткове перетинання, ❌ немає спільного."""
    g, t = set(guess_values), set(target_values)
    if g == t:
        return "✅"
    return "🟡" if g & t else "❌"


def _ru(values: list[str]) -> str:
    return ", ".join(RU_VALUES.get(v, v) for v in values) or "—"


def compare_heroes(guess: dict, target: dict) -> list[tuple[str, str, str]]:
    """Порівнює спробу з загаданим героєм.

    Повертає список (назва ознаки, значення спроби, емодзі-статус).
    """
    rows = [
        ("Пол", _ru([guess["gender"]]), _status_list([guess["gender"]], [target["gender"]])),
        ("Вид", ", ".join(guess["species"]), _status_list(guess["species"], target["species"])),
        ("Атрибут", _ru([guess["attribute"]]), _status_list([guess["attribute"]], [target["attribute"]])),
        ("Линия", _ru(guess["lane"]), _status_list(guess["lane"], target["lane"])),
        ("Дальность", _ru(guess["rangeType"]), _status_list(guess["rangeType"], target["rangeType"])),
        ("Сложность", _ru([guess["complexity"]]), _status_list([guess["complexity"]], [target["complexity"]])),
    ]
    # Рік виходу: стрілка показує, куди рухатись (⬆️ загаданий герой новіший)
    if guess["releaseYear"] == target["releaseYear"]:
        year_status = "✅"
    elif guess["releaseYear"] < target["releaseYear"]:
        year_status = "⬆️ (позже)"
    else:
        year_status = "⬇️ (раньше)"
    rows.append(("Год выхода", str(guess["releaseYear"]), year_status))
    return rows


def calc_reward(attempts: int) -> tuple[int, int]:
    """Нагорода (монети, XP) залежно від кількості спроб.

    До DLE_FULL_REWARD_ATTEMPTS спроб включно дається повна нагорода,
    за кожну наступну віднімається штраф, але не нижче мінімуму.
    """
    extra = max(0, attempts - DLE_FULL_REWARD_ATTEMPTS)
    coins = max(DLE_MIN_COINS, DLE_REWARD_COINS - extra * DLE_PENALTY_COINS)
    xp = max(DLE_MIN_XP, DLE_REWARD_XP - extra * DLE_PENALTY_XP)
    return coins, xp


def new_daily_hero() -> dict:
    """Загадує нового героя (не такого самого, як учора) і скидає стан дня."""
    previous = storage.get_current_hero()
    pool = [h for h in HeroInfo if not previous or h["heroId"] != previous["hero_id"]]
    hero = random.choice(pool)
    storage.save_current_hero(hero["heroId"], hero["championName"])
    return hero


def ensure_daily_hero() -> dict:
    """Гарантує, що на сьогодні є загаданий герой; повертає його запис з HeroInfo."""
    current = storage.get_current_hero()
    if storage.get_daly_date() != storage.current_date() or current is None \
            or current["hero_id"] not in HEROES_BY_ID:
        return new_daily_hero()
    return HEROES_BY_ID[current["hero_id"]]
