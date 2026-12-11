"""Сховище колеса фортуни у data/wheel.json.

Структура:
{
    "<discord_id>": {
        "last_spin": "2026-12-10",   # дата останнього обертання (Київ)
        "spins": 12,                 # усього обертань
        "coins": 3400, "xp": 900, "packs": 4   # сумарно виграно
    }
}
Читання й запис через utils/jsonstore.py (атомарний запис, .bak).
"""
import os

from utils.jsonstore import read_json, update_json

WHEEL_FILE = os.path.join("data", "wheel.json")


def get_last_spin(user_id: int) -> str | None:
    return read_json(WHEEL_FILE, default={}).get(str(user_id), {}).get("last_spin")


def get_stats(user_id: int) -> dict:
    user = read_json(WHEEL_FILE, default={}).get(str(user_id), {})
    return {k: int(user.get(k, 0)) for k in ("spins", "coins", "xp", "packs")}


def record_spin(user_id: int, today: str, kind: str, amount: int) -> None:
    """Фіксує обертання: дату та виграш (kind: coins | xp | packs)."""
    with update_json(WHEEL_FILE, default={}) as data:
        user = data.setdefault(str(user_id), {})
        user["last_spin"] = today
        user["spins"] = int(user.get("spins", 0)) + 1
        user[kind] = int(user.get(kind, 0)) + int(amount)
