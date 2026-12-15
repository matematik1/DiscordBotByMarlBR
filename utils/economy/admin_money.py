"""Адмінська видача/забирання монет (логіка без Discord, щоб її можна було тестувати).

Використовується командами `!adm give_money` / `/adm give_money` та `take_money`.
Баланс ніколи не стає меншим за 0: якщо забрати більше, ніж є, знімається весь баланс.
"""
from dataclasses import dataclass

from utils import storage

# Захист від випадкових величезних чисел (опечатка в кількості нулів).
MAX_ADMIN_AMOUNT = 1_000_000_000


class MoneyInputError(ValueError):
    """Некоректна сума (0, завелика)."""


@dataclass
class MoneyResult:
    before: int
    after: int
    requested: int  # зі знаком: + видати, - забрати
    applied: int    # реально змінено (зі знаком), з урахуванням обмеження балансу ≥ 0

    @property
    def clamped(self) -> bool:
        return self.applied != self.requested


def apply_admin_money(user_id: int, amount: int, username: str = None, *, store=storage) -> MoneyResult:
    """amount > 0 видає монети, amount < 0 забирає. 0 і завеликі суми відхиляються."""
    amount = int(amount)
    if amount == 0:
        raise MoneyInputError("Сума не може бути 0.")
    if abs(amount) > MAX_ADMIN_AMOUNT:
        raise MoneyInputError(f"Сума занадто велика (максимум {MAX_ADMIN_AMOUNT:,}).".replace(",", " "))

    before = int(store.get_user_money(user_id).get("money", 0))
    if amount > 0:
        data = store.add_user_money(user_id, amount, username=username)
    else:
        data = store.remove_user_money(user_id, -amount, username=username)
    after = int(data.get("money", 0))
    return MoneyResult(before=before, after=after, requested=amount, applied=after - before)
