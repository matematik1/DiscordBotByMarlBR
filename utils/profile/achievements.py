"""Досягнення: список, умови та автоматичне присвоєння.

Умови рахуються з ProfileData при кожному перегляді профілю (дешево), а нові досягнення
запамʼятовуються в data/profile.json з датою, тому вже отримане не зникає, навіть якщо
статистика потім впаде (наприклад, баланс).
"""
from dataclasses import dataclass
from typing import Callable

from utils.config import PROFILE_ACH as A
from .model import ProfileData


@dataclass(frozen=True)
class Achievement:
    key: str
    title: str
    glyph: str            # символ або число всередині значка
    color: tuple          # колір значка
    check: Callable[[ProfileData], bool]


GOLD, BLUE, PURPLE, RED, GREEN, ORANGE = (255, 196, 64), (74, 144, 255), (176, 92, 255), (232, 56, 72), (80, 200, 120), (255, 140, 50)
_p1, _p2, _p3 = A["packs"]
_w1, _w2 = A["duel_wins"]
_c1, _c2 = A["collection_percent"]
_l1, _l2 = A["level"]
_d1, _d2 = A["daily_streak"]


def _pct(d: ProfileData) -> float:
    return 100 * d.owned / d.total_cards if d.total_cards else 0


ACHIEVEMENTS: list[Achievement] = [
    Achievement("packs_1", "Первый пак", "1", BLUE, lambda d: d.packs_opened >= _p1),
    Achievement("packs_100", f"{_p2} паков", str(_p2), BLUE, lambda d: d.packs_opened >= _p2),
    Achievement("packs_500", f"{_p3} паков", str(_p3), PURPLE, lambda d: d.packs_opened >= _p3),
    Achievement("legendary", "Легенда", "★", GOLD, lambda d: d.has_legendary),
    Achievement("coll_50", f"Коллекция {_c1}%", "◆", PURPLE, lambda d: _pct(d) >= _c1),
    Achievement("coll_100", "Вся коллекция", "♛", GOLD, lambda d: d.total_cards > 0 and d.owned >= d.total_cards),
    Achievement("duel_1", "Первая победа", "⚔", RED, lambda d: d.duel_wins >= _w1),
    Achievement("duel_10", f"{_w2} побед", str(_w2), RED, lambda d: d.duel_wins >= _w2),
    Achievement("duel_streak", f"{A['duel_streak']} подряд", "×" + str(A["duel_streak"]), ORANGE,
                lambda d: max(d.duel_streak, d.best_duel_streak) >= A["duel_streak"]),
    Achievement("dle_first", "DLE с 1 попытки", "1", GREEN, lambda d: d.dle_best == 1),
    Achievement("dle_10", f"{A['dle_solved']} героев DLE", str(A["dle_solved"]), GREEN, lambda d: d.dle_solved >= A["dle_solved"]),
    Achievement("lvl_1", f"Уровень {_l1}", str(_l1), BLUE, lambda d: d.level >= _l1),
    Achievement("lvl_2", f"Уровень {_l2}", str(_l2), PURPLE, lambda d: d.level >= _l2),
    Achievement("rich", f"{A['balance']:,} монет".replace(",", " "), "$", GOLD, lambda d: d.balance >= A["balance"]),
    Achievement("daily_1", f"Серия {_d1} дней", str(_d1), ORANGE, lambda d: d.daily_streak >= _d1),
    Achievement("daily_2", f"Серия {_d2} дней", str(_d2), ORANGE, lambda d: d.daily_streak >= _d2),
]


def earned_keys(data: ProfileData) -> set[str]:
    """Ключі досягнень: виконані зараз плюс уже збережені раніше."""
    keys = {a.key for a in ACHIEVEMENTS if a.check(data)}
    return keys | (set(data.unlocked_dates) & {a.key for a in ACHIEVEMENTS})
