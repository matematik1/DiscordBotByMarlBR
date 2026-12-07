"""Сховище колекцій карток у data/cards.json.

Структура:
{
    "<discord_id>": {
        "cards": {"<hero_id>": <кількість копій>},
        "foil": {"<hero_id>": <кількість foil-копій>},   # foil не продаються, не міняються і не крафтяться
        "last_daily": "2026-12-07",     # дата останнього безкоштовного паку (Київ)
        "streak": {"count": 3, "last": "2026-12-07"},   # стрік щоденних карток
        "pity": {"epic": 4, "mythic": 40, "legendary": 40},   # карток від останньої випавшої рідкості
        "claimed": ["pct_25", "set_common"],            # вже отримані бонуси колекції
        "packs": {"standard": 10, "premium": 2}         # куплені, але ще не відкриті паки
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


def get_foils(user_id: int) -> dict[int, int]:
    """Foil-картки гравця: {hero_id: кількість}."""
    raw = _load().get(str(user_id), {}).get("foil", {})
    return {int(h): int(n) for h, n in raw.items() if int(h) in CARDS and int(n) > 0}


def add_cards(user_id: int, hero_ids: list[int], foil_flags: list[bool] | None = None) -> dict[int, bool]:
    """Додає картки в колекцію (foil_flags: яка з них foil). Повертає {hero_id: True, якщо картка нова для гравця}."""
    data = _load()
    user = data.setdefault(str(user_id), {})
    cards = user.setdefault("cards", {})
    foils = user.setdefault("foil", {})
    is_new: dict[int, bool] = {}
    for i, hero_id in enumerate(hero_ids):
        key = str(hero_id)
        if foil_flags and foil_flags[i]:
            foils[key] = foils.get(key, 0) + 1
            if hero_id not in is_new:
                is_new[hero_id] = cards.get(key, 0) == 0 and foils[key] == 1
            continue  # foil лежить окремо і не рахується як звичайна копія
        if hero_id not in is_new:
            is_new[hero_id] = cards.get(key, 0) == 0 and foils.get(key, 0) == 0
        cards[key] = cards.get(key, 0) + 1
    _save(data)
    return is_new


def owned_ids(user_id: int) -> set[int]:
    """Унікальні картки гравця (звичайні та foil)."""
    return set(get_collection(user_id)) | set(get_foils(user_id))


def _field(user_id: int, name: str, default):
    return _load().get(str(user_id), {}).get(name, default)


def _set_field(user_id: int, name: str, value) -> None:
    data = _load()
    data.setdefault(str(user_id), {})[name] = value
    _save(data)


def get_pity(user_id: int) -> dict[str, int]:
    pity = _field(user_id, "pity", {})
    return {k: int(pity.get(k, 0)) for k in ("epic", "mythic", "legendary")}


def set_pity(user_id: int, pity: dict[str, int]) -> None:
    _set_field(user_id, "pity", pity)


def get_streak(user_id: int) -> tuple[int, str | None]:
    streak = _field(user_id, "streak", {})
    return int(streak.get("count", 0)), streak.get("last")


def set_streak(user_id: int, count: int, date: str) -> None:
    _set_field(user_id, "streak", {"count": count, "last": date})


def get_claimed(user_id: int) -> set[str]:
    return set(_field(user_id, "claimed", []))


def add_claimed(user_id: int, key: str) -> None:
    claimed = get_claimed(user_id)
    claimed.add(key)
    _set_field(user_id, "claimed", sorted(claimed))


def all_collections() -> dict[int, tuple[set[int], set[int]]]:
    """Колекції всіх гравців для рейтингу: {discord_id: (унікальні картки, унікальні foil)}."""
    result = {}
    for uid, user in _load().items():
        normal = {int(h) for h, n in user.get("cards", {}).items() if int(n) > 0 and int(h) in CARDS}
        foil = {int(h) for h, n in user.get("foil", {}).items() if int(n) > 0 and int(h) in CARDS}
        if normal or foil:
            result[int(uid)] = (normal | foil, foil)
    return result


def take_duplicates(user_id: int, rarity: str, need: int, hero_id: int | None = None) -> bool:
    """Забирає `need` зайвих звичайних копій заданої рідкості (по одній копії кожної лишається).

    Якщо вказано hero_id, беруться копії лише цієї картки. False, якщо замало.
    """
    import random
    data = _load()
    cards = data.get(str(user_id), {}).get("cards", {})
    extras = [k for k, n in cards.items() if int(k) in CARDS and CARDS[int(k)].rarity == rarity
              and (hero_id is None or int(k) == hero_id) for _ in range(n - 1)]
    if len(extras) < need:
        return False
    for key in random.sample(extras, need):
        cards[key] -= 1
    _save(data)
    return True


def swap_cards(user_a: int, hero_a: int, user_b: int, hero_b: int) -> bool:
    """Обмін 1 на 1: A віддає hero_a, B віддає hero_b. Усе або нічого."""
    data = _load()
    cards_a = data.setdefault(str(user_a), {}).setdefault("cards", {})
    cards_b = data.setdefault(str(user_b), {}).setdefault("cards", {})
    if cards_a.get(str(hero_a), 0) < 1 or cards_b.get(str(hero_b), 0) < 1:
        return False
    cards_a[str(hero_a)] -= 1
    cards_b[str(hero_b)] -= 1
    cards_a[str(hero_b)] = cards_a.get(str(hero_b), 0) + 1
    cards_b[str(hero_a)] = cards_b.get(str(hero_a), 0) + 1
    _save(data)
    return True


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


def get_packs(user_id: int) -> dict[str, int]:
    """Паки в інвентарі: {"standard": n, "premium": n}."""
    packs = _field(user_id, "packs", {})
    return {k: int(packs.get(k, 0)) for k in ("standard", "premium")}


def add_packs(user_id: int, kind: str, count: int) -> None:
    packs = get_packs(user_id)
    packs[kind] += count
    _set_field(user_id, "packs", packs)


def use_pack(user_id: int, kind: str) -> bool:
    """Витрачає один пак з інвентаря. False, якщо паків немає."""
    packs = get_packs(user_id)
    if packs[kind] < 1:
        return False
    packs[kind] -= 1
    _set_field(user_id, "packs", packs)
    return True


def remove_foil(user_id: int, hero_id: int) -> bool:
    """Забирає одну foil-копію (продаж). False, якщо її немає."""
    data = _load()
    foils = data.get(str(user_id), {}).get("foil", {})
    if foils.get(str(hero_id), 0) < 1:
        return False
    foils[str(hero_id)] -= 1
    _save(data)
    return True
