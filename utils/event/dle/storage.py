"""Сховище стану DLE (щоденний герой) у файлі data/dle_hero.json.

Структура файлу:
{
    "date": "2026-12-07",                       # дата, на яку загаданий герой (Київ)
    "current_hero": {"hero_id": 1, "hero_name": "Anti-Mage"},
    "guesses": {"<discord_id>": [hero_id, ...]},  # спроби гравців за сьогодні
    "solved": {"<discord_id>": 120}                # хто вже відгадав і яку нагороду отримав
}
"""
import json
import os
from datetime import datetime
from zoneinfo import ZoneInfo

DLE_HERO_FILE = os.path.join("data", "dle_hero.json")


def current_date() -> str:
    """Поточна дата за київським часом у форматі YYYY-MM-DD."""
    return datetime.now(ZoneInfo("Europe/Kyiv")).date().isoformat()


def _load() -> dict:
    """Читає файл стану; якщо файлу немає або він пошкоджений, повертає порожній стан."""
    os.makedirs("data", exist_ok=True)
    if not os.path.exists(DLE_HERO_FILE):
        return {}
    try:
        with open(DLE_HERO_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except (OSError, json.JSONDecodeError):
        return {}


def _save(data: dict) -> None:
    os.makedirs("data", exist_ok=True)
    with open(DLE_HERO_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=4, ensure_ascii=False)


def get_current_hero() -> dict | None:
    """Повертає загаданого героя ({"hero_id", "hero_name"}) або None."""
    return _load().get("current_hero")


def get_daly_date() -> str | None:
    """Дата, на яку загаданий поточний герой (None, якщо ще не загадували)."""
    return _load().get("date")


def save_current_hero(hero_id: int, hero_name: str) -> None:
    """Зберігає нового героя дня і скидає спроби та переможців."""
    _save({
        "date": current_date(),
        "current_hero": {"hero_id": hero_id, "hero_name": hero_name},
        "guesses": {},
        "solved": {},
    })


def get_user_guesses(user_id: int) -> list[int]:
    """Список id героїв, яких гравець уже пробував сьогодні (за порядком спроб)."""
    return list(_load().get("guesses", {}).get(str(user_id), []))


def add_user_guess(user_id: int, hero_id: int) -> int:
    """Додає спробу гравцю. Повертає загальну кількість його спроб сьогодні."""
    data = _load()
    guesses = data.setdefault("guesses", {}).setdefault(str(user_id), [])
    guesses.append(hero_id)
    _save(data)
    return len(guesses)


def get_user_reward(user_id: int) -> int | None:
    """Нагорода, яку гравець уже отримав сьогодні (None, якщо ще не вгадав)."""
    return _load().get("solved", {}).get(str(user_id))


def mark_solved(user_id: int, reward: int) -> None:
    """Позначає, що гравець вгадав героя, і запам'ятовує його нагороду."""
    data = _load()
    data.setdefault("solved", {})[str(user_id)] = reward
    _save(data)
