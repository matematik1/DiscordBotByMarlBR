"""Стан магазину у data/shop.json: бустери XP та терміни тимчасових ролей.

Структура:
{
    "boosts": {"<discord_id>": <unix-час закінчення>},
    "role_expiry": [{"user_id": 1, "guild_id": 2, "role_id": 3, "expires": <unix-час>}]
}
"""
import json
import os
import time

from utils.config import XP_BOOST_MULTIPLIER

SHOP_STATE_FILE = os.path.join("data", "shop.json")


def _load() -> dict:
    os.makedirs("data", exist_ok=True)
    if not os.path.exists(SHOP_STATE_FILE):
        return {"boosts": {}, "role_expiry": []}
    try:
        with open(SHOP_STATE_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, json.JSONDecodeError):
        data = {}
    data.setdefault("boosts", {})
    data.setdefault("role_expiry", [])
    return data


def _save(data: dict) -> None:
    os.makedirs("data", exist_ok=True)
    with open(SHOP_STATE_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=4, ensure_ascii=False)


# ---------- Бустер XP ----------
def get_boost_expiry(user_id: int) -> float | None:
    """Unix-час закінчення бустера або None, якщо бустер не активний."""
    expires = _load()["boosts"].get(str(user_id))
    return expires if expires and expires > time.time() else None


def add_boost(user_id: int, hours: int) -> float:
    """Активує бустер (або продовжує поточний). Повертає час закінчення."""
    data = _load()
    start = max(time.time(), data["boosts"].get(str(user_id), 0))
    data["boosts"][str(user_id)] = start + hours * 3600
    _save(data)
    return data["boosts"][str(user_id)]


def xp_multiplier(user_id: int) -> int:
    """Множник XP для гравця: бустер, якщо активний, інакше 1."""
    return XP_BOOST_MULTIPLIER if get_boost_expiry(user_id) else 1


# ---------- Тимчасові ролі ----------
def add_role_expiry(user_id: int, guild_id: int, role_id: int, days: int) -> float:
    """Запамʼятовує, коли забрати роль. Повторна покупка продовжує термін."""
    data = _load()
    entry = next((e for e in data["role_expiry"]
                  if e["user_id"] == user_id and e["role_id"] == role_id), None)
    if entry is None:
        entry = {"user_id": user_id, "guild_id": guild_id, "role_id": role_id, "expires": time.time()}
        data["role_expiry"].append(entry)
    entry["expires"] = max(entry["expires"], time.time()) + days * 86400
    _save(data)
    return entry["expires"]


def pop_expired_roles() -> list[dict]:
    """Повертає записи з простроченими ролями і видаляє їх зі сховища."""
    data = _load()
    now = time.time()
    expired = [e for e in data["role_expiry"] if e["expires"] <= now]
    if expired:
        data["role_expiry"] = [e for e in data["role_expiry"] if e["expires"] > now]
        _save(data)
    return expired
