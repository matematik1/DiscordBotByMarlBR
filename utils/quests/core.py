"""Ядро тижневих квестів: вибір квестів, прогрес, нагороди, тижневий топ.

Без залежності від disnake (легко тестувати). Дані в data/quests.json через utils.jsonstore.
Зміна тижня «лінива»: виконується при першому зверненні після понеділка, тому якщо бот
у понеділок був офлайн, нічого не губиться (минулий тиждень архівується при першому ж виклику).

Для інших модулів (/me, /daily):
    get_user_weekly_stats(user_id) -> dict   (очки, місце, квести, титул)
    get_weekly_top(limit) -> list[dict]
    record_event(user_id, event, amount, username)  (безпечна обгортка: safe_record)
"""
import logging
import os
import random
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from utils.config import (
    QUEST_ALL_DONE_PACKS, QUEST_COMPLETE_POINTS, QUEST_COUNT, QUEST_POINTS, QUEST_POOL,
    QUEST_TOP_LIMIT, QUEST_TOP_REWARDS, QUEST_TOP_TITLES,
)
from utils.jsonstore import read_json, update_json

log = logging.getLogger(__name__)
QUESTS_FILE = os.path.join("data", "quests.json")
_POOL = {q["id"]: q for q in QUEST_POOL}


# ---------------- час ----------------
def now_kyiv() -> datetime:
    return datetime.now(ZoneInfo("Europe/Kyiv"))


def week_start(now: datetime | None = None) -> str:
    """Понеділок поточного тижня (YYYY-MM-DD, київський час): ідентифікатор тижня."""
    d = (now or now_kyiv()).date()
    return (d - timedelta(days=d.weekday())).isoformat()


def week_end_date(week: str) -> date:
    return date.fromisoformat(week) + timedelta(days=7)


# ---------------- вибір квестів ----------------
def roll_quests(week: str) -> list[dict]:
    """Обирає QUEST_COUNT різних квестів. Seed = тиждень, тож результат стабільний і відтворюваний."""
    rng = random.Random(f"quests:{week}")
    ids = rng.sample(sorted(_POOL), k=min(QUEST_COUNT, len(_POOL)))
    out = []
    for qid in ids:
        t = rng.choice(_POOL[qid]["targets"])
        out.append({"id": qid, "target": int(t["target"]), "coins": int(t["coins"])})
    return out


def _new_state(week: str) -> dict:
    return {"week": week, "quests": roll_quests(week), "users": {}}


def _top_rows(users: dict, limit: int) -> list[dict]:
    rows = [{"user_id": uid, "name": u.get("name", "Unknown"), "points": u.get("points", 0)}
            for uid, u in users.items() if u.get("points", 0) > 0]
    # Спершу очки, потім стабільно за id, щоб порядок при рівності не «стрибав»
    rows.sort(key=lambda r: (-r["points"], int(r["user_id"])))
    return rows[:limit]


def _rollover(data: dict, week: str) -> None:
    """Якщо тиждень змінився: архівує минулий (топ-3 і виплати) і починає новий. Змінює data на місці."""
    if data.get("week") == week and data.get("quests"):
        return
    old_week = data.get("week")
    if old_week and old_week != week:
        top = _top_rows(data.get("users", {}), 3)
        data["last_week"] = {"week": old_week, "top": top}
        pending = data.setdefault("pending_payouts", [])
        for i, row in enumerate(top):
            if i < len(QUEST_TOP_REWARDS) and QUEST_TOP_REWARDS[i] > 0:
                pending.append({"user_id": int(row["user_id"]), "name": row["name"],
                                "coins": QUEST_TOP_REWARDS[i], "place": i + 1})
    data.update(_new_state(week))


def _grant(user_id: int, name: str, coins: int = 0, packs: int = 0) -> None:
    """Видає нагороду. Імпорти ліниві, щоб ядро тестувалося без disnake."""
    if coins:
        from utils.storage import add_user_money
        add_user_money(user_id, coins, name)
    if packs:
        from utils.cards import storage as cards_storage
        cards_storage.add_packs(user_id, "standard", packs)


def _flush_payouts() -> list[dict]:
    """Виплачує накопичені нагороди топу. Спершу очищаємо список у файлі, потім платимо:
    при збої краще не виплатити, ніж виплатити двічі."""
    with update_json(QUESTS_FILE, default={}) as data:
        pending = data.get("pending_payouts") or []
        data["pending_payouts"] = []
    for p in pending:
        try:
            _grant(p["user_id"], p.get("name"), coins=p["coins"])
        except Exception:
            log.exception("Не вдалося виплатити нагороду топу %s", p)
    return pending


def ensure_current_week(now: datetime | None = None) -> None:
    """Перевіряє/виконує зміну тижня та виплачує нагороди топу минулого тижня."""
    week = week_start(now)
    with update_json(QUESTS_FILE, default={}) as data:
        _rollover(data, week)
    _flush_payouts()


# ---------------- прогрес ----------------
def record_event(user_id: int, event: str, amount: int = 1, username: str | None = None,
                 now: datetime | None = None) -> list[dict]:
    """Зараховує подію: прогрес квестів, очки, нагороди. Повертає список щойно виконаних квестів."""
    if amount <= 0:
        return []
    week = week_start(now)
    completed: list[dict] = []
    all_done = False
    with update_json(QUESTS_FILE, default={}) as data:
        _rollover(data, week)
        u = data["users"].setdefault(str(user_id), {"name": username or "Unknown", "points": 0, "progress": {},
                                                    "done": [], "events": {}, "all_done": False})
        if username:
            u["name"] = username
        u["events"][event] = u["events"].get(event, 0) + amount
        u["points"] = round(u["points"] + QUEST_POINTS.get(event, 0) * amount, 2)
        for q in data["quests"]:
            if _POOL.get(q["id"], {}).get("event") != event or q["id"] in u["done"]:
                continue
            u["progress"][q["id"]] = min(q["target"], u["progress"].get(q["id"], 0) + amount)
            if u["progress"][q["id"]] >= q["target"]:
                u["done"].append(q["id"])
                u["points"] = round(u["points"] + QUEST_COMPLETE_POINTS, 2)
                completed.append(q)
        if len(u["done"]) >= len(data["quests"]) and not u["all_done"]:
            u["all_done"] = True
            all_done = True
        name = u["name"]
    # Нагороди поза блокуванням (позначка виконання вже збережена: подвійної видачі не буде)
    for q in completed:
        _grant(user_id, name, coins=q["coins"])
    if all_done and QUEST_ALL_DONE_PACKS:
        _grant(user_id, name, packs=QUEST_ALL_DONE_PACKS)
    _flush_payouts()
    return completed


def safe_record(user_id: int, event: str, amount: int = 1, username: str | None = None) -> None:
    """Обгортка для хуків в інших модулях: квести ніколи не ламають основну команду."""
    try:
        record_event(user_id, event, amount, username)
    except Exception:
        log.exception("Квести: не вдалося записати подію %s для %s", event, user_id)


# ---------------- читання ----------------
def _current(now: datetime | None = None) -> dict:
    ensure_current_week(now)
    return read_json(QUESTS_FILE, default={})


def get_weekly_top(limit: int = QUEST_TOP_LIMIT, now: datetime | None = None) -> list[dict]:
    return _top_rows(_current(now).get("users", {}), limit)


def get_last_week_top(now: datetime | None = None) -> dict | None:
    return _current(now).get("last_week")


def get_title(user_id: int, now: datetime | None = None) -> str | None:
    """Титул топ-3 минулого тижня або None (для профілю /me)."""
    last = get_last_week_top(now)
    for i, row in enumerate((last or {}).get("top", [])):
        if int(row["user_id"]) == int(user_id) and i < len(QUEST_TOP_TITLES):
            return QUEST_TOP_TITLES[i]
    return None


def get_user_weekly_stats(user_id: int, now: datetime | None = None) -> dict:
    """Зведення для /me та інших: тиждень, очки, місце, квести з прогресом, титул."""
    data = _current(now)
    u = data.get("users", {}).get(str(user_id), {})
    rank = None
    for i, row in enumerate(_top_rows(data.get("users", {}), 10 ** 9)):
        if int(row["user_id"]) == int(user_id):
            rank = i + 1
            break
    quests = []
    for q in data["quests"]:
        meta = _POOL.get(q["id"], {})
        quests.append({**q, "text": meta.get("text", q["id"]), "progress": u.get("progress", {}).get(q["id"], 0),
                       "done": q["id"] in u.get("done", [])})
    return {"week": data["week"], "ends": week_end_date(data["week"]).isoformat(), "points": u.get("points", 0),
            "rank": rank, "quests": quests, "completed": sum(q["done"] for q in quests), "total": len(quests),
            "all_done": u.get("all_done", False), "title": get_title(user_id, now)}
