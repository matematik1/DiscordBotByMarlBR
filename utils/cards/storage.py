"""Сховище колекцій карток у data/cards.json.

Структура:
{
    "<discord_id>": {
        "cards": {"<hero_id>": <кількість копій>},
        "last_daily": "2026-12-07"      # дата останнього безкоштовного паку (Київ)
    }
}
"""
import json
import os

from .data import CARDS

CARDS_FILE = os.path.join("data", "cards.json")


def _load() -> dict:
    os.makedirs("data", exist_ok=True)
    if not os.path.exists(CARDS_FILE):
        return {}
    try:
        with open(CARDS_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except (OSError, json.JSONDecodeError):
        return {}


def _save(data: dict) -> None:
    os.makedirs("data", exist_ok=True)
    with open(CARDS_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=4, ensure_ascii=False)


def get_collection(user_id: int) -> dict[int, int]:
    """Колекція гравця: {hero_id: кількість копій}. Невідомі (видалені) герої ігноруються."""
    raw = _load().get(str(user_id), {}).get("cards", {})
    return {int(h): int(n) for h, n in raw.items() if int(h) in CARDS and int(n) > 0}


def add_cards(user_id: int, hero_ids: list[int]) -> dict[int, bool]:
    """Додає картки в колекцію. Повертає {hero_id: True, якщо картка нова для гравця}."""
    data = _load()
    user = data.setdefault(str(user_id), {})
    cards = user.setdefault("cards", {})
    is_new: dict[int, bool] = {}
    for hero_id in hero_ids:
        key = str(hero_id)
        if hero_id not in is_new:
            is_new[hero_id] = cards.get(key, 0) == 0
        cards[key] = cards.get(key, 0) + 1
    _save(data)
    return is_new


def sell_duplicates(user_id: int, rarities: set[str] | None = None, hero_ids: set[int] | None = None) -> dict[int, int]:
    """Прибирає зайві копії (лишає по одній); можна обмежити рідкостями та/або списком героїв.

    Повертає {hero_id: скільки продано}.
    """
    data = _load()
    cards = data.get(str(user_id), {}).get("cards", {})
    sold: dict[int, int] = {}
    for key, count in cards.items():
        hero_id = int(key)
        card = CARDS.get(hero_id)
        if card is None or count <= 1 or (rarities and card.rarity not in rarities) \
                or (hero_ids is not None and hero_id not in hero_ids):
            continue
        sold[hero_id] = count - 1
        cards[key] = 1
    if sold:
        _save(data)
    return sold


def get_last_daily(user_id: int) -> str | None:
    return _load().get(str(user_id), {}).get("last_daily")


def set_last_daily(user_id: int, date: str) -> None:
    data = _load()
    data.setdefault(str(user_id), {}).setdefault("cards", {})
    data[str(user_id)]["last_daily"] = date
    _save(data)


def remove_card(user_id: int, hero_id: int) -> bool:
    """Забирає одну копію картки (для виставлення на аукціон). False, якщо картки немає."""
    data = _load()
    cards = data.get(str(user_id), {}).get("cards", {})
    if cards.get(str(hero_id), 0) < 1:
        return False
    cards[str(hero_id)] -= 1
    _save(data)
    return True
