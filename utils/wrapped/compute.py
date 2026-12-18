"""Підрахунок підсумків року з сирих матчів OpenDota (чиста функція, без мережі й Discord).

Вхід: список матчів із /players/{id}/matches (поля див. api.MATCH_FIELDS), словник hero_id -> назва.
Вихід: JSON-сумісний словник зі статистикою (його ж кешуємо на диску й малюємо).
"""
from __future__ import annotations

from collections import Counter
from datetime import datetime
from zoneinfo import ZoneInfo

TZ = ZoneInfo("Europe/Kyiv")

LOBBY_RANKED = 7
MODE_TURBO = 23
# id предметів у Dota 2 (стабільні): Blink Dagger, Black King Bar, Aghanim's Scepter
ITEM_BLINK, ITEM_BKB, ITEM_AGHS = 1, 116, 108
ITEM_SLOTS = [f"item_{i}" for i in range(6)] + [f"backpack_{i}" for i in range(3)]

GAME_MODES = {1: "All Pick", 2: "Captains Mode", 3: "Random Draft", 4: "Single Draft", 5: "All Random",
              16: "Captains Draft", 18: "Ability Draft", 19: "Event", 21: "1v1 Mid", 22: "All Pick", 23: "Turbo"}
LANES = {1: "Сейф-лайн", 2: "Мид", 3: "Оффлейн", 4: "Лес"}

MONTHS_GEN = ["января", "февраля", "марта", "апреля", "мая", "июня", "июля",
              "августа", "сентября", "октября", "ноября", "декабря"]


def is_win(m: dict) -> bool:
    return (m.get("player_slot", 0) < 128) == bool(m.get("radiant_win"))


def _sum(matches, key) -> int:
    return int(sum((m.get(key) or 0) for m in matches))


def _streaks(sorted_matches) -> tuple[int, int]:
    best_w = best_l = cur_w = cur_l = 0
    for m in sorted_matches:
        if is_win(m):
            cur_w, cur_l = cur_w + 1, 0
        else:
            cur_l, cur_w = cur_l + 1, 0
        best_w, best_l = max(best_w, cur_w), max(best_l, cur_l)
    return best_w, best_l


def _hero(heroes: dict, hid) -> str:
    return heroes.get(int(hid)) or heroes.get(str(hid)) or f"Hero #{hid}"


def _pick(matches, key, fn=max):
    """Матч з екстремальним значенням поля (ігноруємо порожні)."""
    pool = [m for m in matches if m.get(key) is not None]
    return fn(pool, key=lambda m: m[key]) if pool else None


def _match_ref(m, heroes, **extra) -> dict | None:
    if not m:
        return None
    return {"match_id": m["match_id"], "hero": _hero(heroes, m["hero_id"]), **extra}


def compute_wrapped(matches: list[dict], heroes: dict, year: int = 2026) -> dict | None:
    """Повертає статистику за рік або None, якщо матчів немає."""
    ms = []
    for m in matches:
        ts = m.get("start_time")
        if ts and datetime.fromtimestamp(ts, TZ).year == year and m.get("duration"):
            ms.append(m)
    if not ms:
        return None
    ms.sort(key=lambda m: m["start_time"])
    total = len(ms)
    wins = sum(1 for m in ms if is_win(m))
    total_sec = _sum(ms, "duration")
    best_streak, worst_streak = _streaks(ms)

    kills, deaths, assists = _sum(ms, "kills"), _sum(ms, "deaths"), _sum(ms, "assists")
    with_dmg = [m for m in ms if m.get("hero_damage")]
    with_gpm = [m for m in ms if m.get("gold_per_min")]
    with_xpm = [m for m in ms if m.get("xp_per_min")]

    def avg(pool, key):
        return round(sum(m[key] for m in pool) / len(pool)) if pool else 0

    # герої
    by_hero: dict[int, list] = {}
    for m in ms:
        by_hero.setdefault(m["hero_id"], []).append(m)
    top_heroes = sorted(by_hero.items(), key=lambda kv: (-len(kv[1]), kv[0]))[:5]
    heroes_top = [{
        "hero": _hero(heroes, hid), "games": len(lst),
        "wins": sum(1 for m in lst if is_win(m)),
        "winrate": round(100 * sum(1 for m in lst if is_win(m)) / len(lst), 1),
        "share": round(100 * len(lst) / total, 1),
        "kda": round((_sum(lst, "kills") + _sum(lst, "assists")) / max(1, _sum(lst, "deaths")), 2),
        "sec": _sum(lst, "duration"),
    } for hid, lst in top_heroes]
    unique_heroes = len(by_hero)

    # дні
    days = Counter(datetime.fromtimestamp(m["start_time"], TZ).date().isoformat() for m in ms)
    busiest_day, busiest_n = max(days.items(), key=lambda kv: (kv[1], kv[0]))
    months = [{"games": 0, "wins": 0} for _ in range(12)]
    weekdays, hours = [0] * 7, [0] * 24
    night = 0
    for m in ms:
        dt = datetime.fromtimestamp(m["start_time"], TZ)
        months[dt.month - 1]["games"] += 1
        months[dt.month - 1]["wins"] += is_win(m)
        weekdays[dt.weekday()] += 1
        hours[dt.hour] += 1
        night += dt.hour < 5

    # предмети у фінальному інвентарі
    def with_item(item_id):
        return sum(1 for m in ms if any(m.get(s) == item_id for s in ITEM_SLOTS))

    main_id = top_heroes[0][0]
    main_months = [0] * 12
    for m in by_hero[main_id]:
        main_months[datetime.fromtimestamp(m["start_time"], TZ).month - 1] += 1
    modes = Counter(GAME_MODES.get(m.get("game_mode"), "Другой режим") for m in ms)
    mode_name, mode_n = modes.most_common(1)[0]
    lanes = Counter(m["lane_role"] for m in ms if m.get("lane_role") in LANES)
    lane = lanes.most_common(1)[0] if lanes else None
    radiant = [m for m in ms if m.get("player_slot", 0) < 128]
    dire = [m for m in ms if m.get("player_slot", 0) >= 128]

    known_party = [m for m in ms if m.get("party_size") is not None]
    first_win = next((m for m in ms if is_win(m)), None)
    # найшвидша перемога: відсіюємо аномалії (покинуті матчі), щоб не вийшли «3 хвилини»
    quick_wins = [m for m in ms if is_win(m) and m["duration"] >= 600 and not m.get("leaver_status")]
    shortest = min(quick_wins, key=lambda m: m["duration"]) if quick_wins else None
    longest = max(ms, key=lambda m: m["duration"])
    best_gpm = _pick(with_gpm, "gold_per_min")
    best_assist = _pick(ms, "assists")
    best_kills = _pick(ms, "kills")

    return {
        "year": year,
        "total": total, "wins": wins, "losses": total - wins,
        "winrate": round(100 * wins / total, 1),
        "total_sec": total_sec, "avg_sec": total_sec // total,
        "best_streak": best_streak, "worst_streak": worst_streak,
        "kills": kills, "deaths": deaths, "assists": assists,
        "kda": round((kills + assists) / max(1, deaths), 2),
        "avg_damage": avg(with_dmg, "hero_damage"),
        "avg_gpm": avg(with_gpm, "gold_per_min"), "avg_xpm": avg(with_xpm, "xp_per_min"),
        "last_hits": _sum(ms, "last_hits"), "denies": _sum(ms, "denies"),
        "tower_damage": _sum(ms, "tower_damage"), "healing": _sum(ms, "hero_healing"),
        "ranked": sum(1 for m in ms if m.get("lobby_type") == LOBBY_RANKED),
        "turbo": sum(1 for m in ms if m.get("game_mode") == MODE_TURBO),
        "party": sum(1 for m in known_party if m["party_size"] > 1),
        "solo": sum(1 for m in known_party if m["party_size"] <= 1),
        "blink": with_item(ITEM_BLINK), "bkb": with_item(ITEM_BKB), "aghs": with_item(ITEM_AGHS),
        "heroes_top": heroes_top, "unique_heroes": unique_heroes,
        "days_played": len(days), "busiest_day": busiest_day, "busiest_n": busiest_n,
        "months": months, "weekdays": weekdays, "hours": hours, "night": night,
        "first_win": _match_ref(first_win, heroes, date=datetime.fromtimestamp(first_win["start_time"], TZ).date().isoformat(),
                                k=first_win.get("kills", 0), d=first_win.get("deaths", 0), a=first_win.get("assists", 0)) if first_win else None,
        "first_match": _match_ref(ms[0], heroes, date=datetime.fromtimestamp(ms[0]["start_time"], TZ).date().isoformat(), win=is_win(ms[0])),
        "longest": _match_ref(longest, heroes, duration=longest["duration"]),
        "shortest": _match_ref(shortest, heroes, duration=shortest["duration"]) if shortest else None,
        "best_gpm": _match_ref(best_gpm, heroes, gpm=best_gpm["gold_per_min"]) if best_gpm else None,
        "best_assists": _match_ref(best_assist, heroes, assists=best_assist["assists"]) if best_assist else None,
        "best_kills": _match_ref(best_kills, heroes, kills=best_kills["kills"]) if best_kills else None,
        "main_months": main_months,
        "mode": {"name": mode_name, "games": mode_n},
        "lane": {"name": LANES[lane[0]], "games": lane[1]} if lane else None,
        "sides": {"radiant": len(radiant), "radiant_wins": sum(1 for m in radiant if is_win(m)),
                  "dire": len(dire), "dire_wins": sum(1 for m in dire if is_win(m))},
        "has_details": bool(with_dmg),   # false = матчі без розбору: частину цифр OpenDota не знає
    }


# ---------- форматування (потрібне і в рендері, і в тестах) ----------

def fmt_int(n: int | float) -> str:
    return f"{int(n):,}".replace(",", " ")


def fmt_pct(x: float) -> str:
    return f"{x:.1f}".replace(".", ",") + "%"


def fmt_duration(sec: int) -> str:
    """Коротко: «1 ч. 58 мин.» або «8 мин. 30 с.»."""
    sec = int(sec)
    h, rest = divmod(sec, 3600)
    m, s = divmod(rest, 60)
    if h:
        return f"{h} ч. {m} мин."
    return f"{m} мин. {s} с." if s else f"{m} мин."


def fmt_total_time(sec: int) -> str:
    d, rest = divmod(int(sec), 86400)
    h = rest // 3600
    return f"{d} дн. {h} ч." if d else f"{h} ч."


def fmt_date(iso: str) -> str:
    y, mo, d = (int(x) for x in iso.split("-"))
    return f"{d} {MONTHS_GEN[mo - 1]}"


def plural(n: int, one: str, few: str, many: str) -> str:
    n = abs(int(n))
    if n % 10 == 1 and n % 100 != 11:
        return one
    if 2 <= n % 10 <= 4 and not 12 <= n % 100 <= 14:
        return few
    return many


# ---------- «характер» гравця: архетип і жартівливий вердикт ----------

def archetype(d: dict) -> dict:
    """Архетип за статистикою: перше правило, що спрацювало. Повертає title і короткий опис."""
    n = max(1, d["total"])
    top_share = d["heroes_top"][0]["games"] / n
    a_per_k = d["assists"] / max(1, d["kills"])
    deaths_pm = d["deaths"] / n
    rules = [
        (d["turbo"] / n >= 0.6, "Турбо-энтузиаст", "Зачем ждать час, если можно закончить за двадцать минут."),
        (d["night"] / n >= 0.25, "Ночной дозорный", "Когда город спит, ты забираешь трон."),
        (top_share >= 0.35, "Верный одному", "Один герой, одна любовь, тысяча тиммейтов в шоке."),
        (d["unique_heroes"] >= 60, "Коллекционер героев", "Ты пробуешь всех, а они пробуют тебя банить."),
        (a_per_k >= 2.2, "Ангел команды", "Твои ассисты спасли больше игр, чем кажется."),
        (deaths_pm >= 9, "Камикадзе", "Умирать красиво, зато часто."),
        (d["avg_gpm"] >= 600, "Золотая жила", "Фарм у тебя в крови, а тиммейты ждут кошелёк."),
        (d["kda"] >= 3.2, "Хладнокровный киллер", "Убивать много, умирать редко. Так и надо."),
    ]
    for ok, title, text in rules:
        if ok:
            return {"title": title, "text": text}
    return {"title": "Универсальный солдат", "text": "Ни одной крайности: ты закрываешь любую роль."}


def verdict(d: dict) -> dict:
    hours = d["total_sec"] / 3600
    wr = d["winrate"]
    if hours >= 600:
        t, x = "Это уже семья", "Дота стала твоим вторым домом. Первый, кажется, давно не видел тебя при дневном свете."
    elif hours >= 300:
        t, x = "Серьёзные отношения", "Вы вместе почти каждый день. Остаётся только узаконить это в налоговой."
    elif hours >= 120:
        t, x = "Регулярные встречи", "Не зависимость, а крепкая привычка. Так себе утешение, зато честно."
    elif hours >= 40:
        t, x = "Лёгкий роман", "Заходишь на пару катов, когда есть настроение. Здоровый подход."
    else:
        t, x = "Случайная связь", "Дота для тебя на разок. Но она всё помнит."
    if wr >= 55:
        x += " А ещё ты выигрываешь чаще, чем проигрываешь, и это редкость."
    elif wr < 47:
        x += " Винрейт говорит: пора в отпуск, но ты всё равно жмёшь «Найти матч»."
    return {"title": t, "text": x}
