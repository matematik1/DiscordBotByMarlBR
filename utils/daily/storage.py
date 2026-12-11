"""Сховище панелі /daily у файлі data/daily_panel.json.

Структура:
{
    "<discord_id>": {
        "streak": 3,                  # скільки днів поспіль виконано ВСЕ
        "last_full": "2026-12-10",    # дата останнього повного дня (Київ)
        "bonus_date": "2026-12-10",   # дата, за яку бонус уже видано
        "full_days": 12               # усього повних днів
    }
}
Читання й запис лише через utils/jsonstore.py. Самі активності (картка, колесо, DLE)
зберігають свій стан у своїх файлах, тут лише бонус за «закрив усе за день».
"""
import os
from datetime import date, timedelta

from utils.jsonstore import read_json, update_json

DAILY_FILE = os.path.join("data", "daily_panel.json")


def get_state(user_id: int) -> dict:
    user = read_json(DAILY_FILE, default={}).get(str(user_id), {})
    return {"streak": int(user.get("streak", 0)), "last_full": user.get("last_full"),
            "bonus_date": user.get("bonus_date"), "full_days": int(user.get("full_days", 0))}


def _yesterday(today: str) -> str:
    return (date.fromisoformat(today) - timedelta(days=1)).isoformat()


def mark_full_day(user_id: int, today: str) -> int | None:
    """Фіксує повний день і повертає новий стрік. Якщо бонус за сьогодні вже видано, повертає None."""
    with update_json(DAILY_FILE, default={}) as data:
        user = data.setdefault(str(user_id), {})
        if user.get("bonus_date") == today:
            return None
        prev = int(user.get("streak", 0)) if user.get("last_full") == _yesterday(today) else 0
        user["streak"] = prev + 1
        user["last_full"] = today
        user["bonus_date"] = today
        user["full_days"] = int(user.get("full_days", 0)) + 1
        return user["streak"]
