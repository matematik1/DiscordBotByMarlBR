"""Сховище колеса фортуни у data/wheel.json.

Структура:
{
    "<discord_id>": {
        "last_spin": "2026-12-10",   # дата останнього обертання (Київ)
        "spins": 12,                 # усього обертань
        "coins": 3400, "xp": 900, "packs": 4   # сумарно виграно
    }
}
Запис атомарний (тимчасовий файл + os.replace), тому збій посеред запису не пошкодить JSON.
"""
import json
import os

WHEEL_FILE = os.path.join("data", "wheel.json")


def _load() -> dict:
    os.makedirs("data", exist_ok=True)
    if not os.path.exists(WHEEL_FILE):
        return {}
    try:
        with open(WHEEL_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except (OSError, json.JSONDecodeError):
        return {}


def _save(data: dict) -> None:
    os.makedirs("data", exist_ok=True)
    tmp = WHEEL_FILE + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=4, ensure_ascii=False)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, WHEEL_FILE)


def get_last_spin(user_id: int) -> str | None:
    return _load().get(str(user_id), {}).get("last_spin")


def get_stats(user_id: int) -> dict:
    user = _load().get(str(user_id), {})
    return {k: int(user.get(k, 0)) for k in ("spins", "coins", "xp", "packs")}


def record_spin(user_id: int, today: str, kind: str, amount: int) -> None:
    """Фіксує обертання: дату та виграш (kind: coins | xp | packs)."""
    data = _load()
    user = data.setdefault(str(user_id), {})
    user["last_spin"] = today
    user["spins"] = int(user.get("spins", 0)) + 1
    user[kind] = int(user.get(kind, 0)) + int(amount)
    _save(data)
