"""Лічильники для профілю та отримані досягнення (data/profile.json).

Структура:
{
    "<discord_id>": {
        "packs_opened": 12,       # відкрито паків (звичайних і преміум)
        "duel_streak": 2,         # поточна серія перемог у дуелях
        "best_duel_streak": 5,    # найкраща серія
        "dle_solved": 3,          # скільки разів вгадано героя DLE
        "dle_best": 1,            # найменше спроб, за які вгадано
        "unlocked": {"packs_100": "2026-12-11"}   # досягнення і дата отримання (Київ)
    }
}
Усе, що можна порахувати з уже наявних даних (колекція, баланс, рівень, перемоги в дуелях), тут не зберігається:
воно перераховується при перегляді профілю. Тут лише те, що бот раніше не запамʼятовував.
Функції record_* викликаються з ігрового коду і ніколи не кидають помилок: профіль не має ламати гру.
"""
import logging
from datetime import datetime
from zoneinfo import ZoneInfo

from utils.config import PROFILE_FILE
from utils.jsonstore import read_json, update_json

log = logging.getLogger(__name__)


def _today() -> str:
    return datetime.now(ZoneInfo("Europe/Kyiv")).date().isoformat()


def _entry(data: dict, user_id: int) -> dict:
    return data.setdefault(str(user_id), {})


def get_counters(user_id: int) -> dict:
    """Лічильники гравця (відсутні значення = 0 / None)."""
    raw = read_json(PROFILE_FILE, default={}).get(str(user_id), {})
    return {
        "packs_opened": int(raw.get("packs_opened", 0)),
        "duel_streak": int(raw.get("duel_streak", 0)),
        "best_duel_streak": int(raw.get("best_duel_streak", 0)),
        "dle_solved": int(raw.get("dle_solved", 0)),
        "dle_best": raw.get("dle_best"),
        "unlocked": dict(raw.get("unlocked", {})),
    }


def record_pack_opened(user_id: int, count: int = 1) -> None:
    try:
        with update_json(PROFILE_FILE, default={}) as data:
            e = _entry(data, user_id)
            e["packs_opened"] = int(e.get("packs_opened", 0)) + count
    except Exception:
        log.exception("profile: не вдалося записати відкритий пак")


def record_duel(winner_id: int, loser_id: int) -> None:
    """Оновлює серії перемог: у переможця +1, у того, хто програв, серія обнуляється."""
    try:
        with update_json(PROFILE_FILE, default={}) as data:
            w = _entry(data, winner_id)
            w["duel_streak"] = int(w.get("duel_streak", 0)) + 1
            w["best_duel_streak"] = max(int(w.get("best_duel_streak", 0)), w["duel_streak"])
            _entry(data, loser_id)["duel_streak"] = 0
    except Exception:
        log.exception("profile: не вдалося записати результат дуелі")


def record_dle_solved(user_id: int, attempts: int) -> None:
    try:
        with update_json(PROFILE_FILE, default={}) as data:
            e = _entry(data, user_id)
            e["dle_solved"] = int(e.get("dle_solved", 0)) + 1
            best = e.get("dle_best")
            e["dle_best"] = attempts if best is None else min(int(best), attempts)
    except Exception:
        log.exception("profile: не вдалося записати відгаданого героя DLE")


def save_unlocked(user_id: int, keys: set[str]) -> None:
    """Запамʼятовує отримані досягнення (з датою першого отримання). Раніше отримані не стираються."""
    if not keys:
        return
    with update_json(PROFILE_FILE, default={}) as data:
        unlocked = _entry(data, user_id).setdefault("unlocked", {})
        for key in keys:
            unlocked.setdefault(key, _today())
