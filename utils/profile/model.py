"""Дані профілю, які малює картинка. Звичайний датаклас: його легко зібрати з фейкових даних для тесту."""
from dataclasses import dataclass, field


@dataclass
class RarestCard:
    name: str
    rarity_label: str            # напр. "Легендарная"
    color: tuple                 # RGB рідкості
    foil: bool = False


@dataclass
class ProfileData:
    name: str
    level: int = 1
    xp: int = 0
    xp_need: int = 1             # скільки XP потрібно на наступний рівень
    balance: int = 0
    rank_name: str | None = None         # ранг Dota (за роллю), None = не вказано
    rank_image: str | None = None        # шлях до картинки рангу
    daily_streak: int = 0                # днів поспіль щоденної картки
    duel_wins: int = 0
    duel_losses: int = 0
    duel_place: int | None = None        # місце в рейтингу дуелей
    duel_streak: int = 0
    best_duel_streak: int = 0
    packs_opened: int = 0
    dle_solved: int = 0
    dle_best: int | None = None
    owned: int = 0                       # унікальних карток
    total_cards: int = 0
    rarest: RarestCard | None = None
    has_legendary: bool = False
    unlocked_dates: dict = field(default_factory=dict)   # ключ досягнення -> дата, якщо вже збережене раніше
