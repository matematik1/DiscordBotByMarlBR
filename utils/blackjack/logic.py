"""Правила блекджека без Discord: колода, підрахунок очок, дії гравця, гра дилера та виплати.

Гроші тут не чіпаємо: гра лише повідомляє, скільки коштує дія (extra_cost), а списання/виплату
робить виклик зверху. Так логіку легко тестувати.

Правила: дилер добирає до 17 і зупиняється на будь-якому 17 (включно з м'якими); блекджек платить 3:2;
подвоєння на перших двох картах руки; спліт пари однакових рангів (один раз, туз після спліту
отримує одну карту); страховка (до половини ставки) коли в дилера туз; здача (половина ставки)
лише першою дією без спліту.
"""
import random
from dataclasses import dataclass, field

RANKS = ["A", "2", "3", "4", "5", "6", "7", "8", "9", "10", "J", "Q", "K"]
SUITS = ["S", "H", "D", "C"]   # піки, черви, бубни, хрести

Card = tuple[str, str]

# Фази гри
INSURANCE, PLAYER, DONE = "insurance", "player", "done"

# Результати руки
BLACKJACK, WIN, PUSH, LOSE, BUST, SURRENDER = "blackjack", "win", "push", "lose", "bust", "surrender"
RESULT_TEXT = {BLACKJACK: "БЛЕКДЖЕК", WIN: "ПОБЕДА", PUSH: "НИЧЬЯ", LOSE: "ПРОИГРЫШ",
               BUST: "ПЕРЕБОР", SURRENDER: "СДАЛСЯ"}


def card_points(rank: str) -> int:
    if rank == "A":
        return 11
    return 10 if rank in ("10", "J", "Q", "K") else int(rank)


def hand_value(cards: list[Card]) -> tuple[int, bool]:
    """(очки, чи «м'яка» рука: туз рахується як 11)."""
    total = sum(card_points(r) for r, _ in cards)
    aces = sum(1 for r, _ in cards if r == "A")
    while total > 21 and aces:
        total -= 10
        aces -= 1
    return total, aces > 0 and total <= 21


def is_natural(cards: list[Card]) -> bool:
    return len(cards) == 2 and hand_value(cards)[0] == 21


@dataclass
class Hand:
    cards: list[Card] = field(default_factory=list)
    bet: int = 0
    from_split: bool = False
    doubled: bool = False
    stood: bool = False
    surrendered: bool = False
    result: str | None = None
    payout: int = 0

    @property
    def value(self) -> int:
        return hand_value(self.cards)[0]

    @property
    def busted(self) -> bool:
        return self.value > 21

    @property
    def natural(self) -> bool:
        """Блекджек = 21 з двох карт, не після спліту."""
        return is_natural(self.cards) and not self.from_split

    @property
    def finished(self) -> bool:
        return self.stood or self.surrendered or self.busted or self.value == 21


def new_shoe(decks: int, rng: random.Random | None = None) -> list[Card]:
    shoe = [(r, s) for _ in range(decks) for r in RANKS for s in SUITS]
    (rng or random).shuffle(shoe)
    return shoe


class Game:
    def __init__(self, owner_id: int, bet: int, shoe: list[Card] | None = None, decks: int = 4,
                 rng: random.Random | None = None):
        self.owner_id = owner_id
        self.shoe = shoe if shoe is not None else new_shoe(decks, rng)
        self.hands = [Hand(bet=bet)]
        self.dealer: list[Card] = []
        self.active = 0
        self.insurance = 0           # внесена сума страховки
        self.invested = bet          # скільки всього списано з балансу гравця
        self.phase = PLAYER
        self.hole_hidden = True
        self.dealer_drawn: list[Card] = []   # карти, які дилер добрав після розкриття (для анімації)
        self.payout_total = 0
        self.deal()

    # ---------- допоміжне ----------
    def _draw(self) -> Card:
        return self.shoe.pop()

    @property
    def hand(self) -> Hand:
        return self.hands[self.active]

    @property
    def dealer_blackjack(self) -> bool:
        return is_natural(self.dealer)

    @property
    def upcard_is_ace(self) -> bool:
        return self.dealer[0][0] == "A"

    # ---------- роздача ----------
    def deal(self) -> None:
        h = self.hands[0]
        h.cards.append(self._draw())
        self.dealer.append(self._draw())
        h.cards.append(self._draw())
        self.dealer.append(self._draw())     # закрита карта дилера
        if self.upcard_is_ace:
            self.phase = INSURANCE           # спершу пропонуємо страховку, потім дилер заглядає
            return
        self._peek()

    def _peek(self) -> None:
        """Дилер із 10/тузом заглядає в закриту карту; гра закінчується, якщо в когось блекджек."""
        if self.dealer_blackjack or self.hands[0].natural:
            self._finish()
        else:
            self.phase = PLAYER

    # ---------- страховка ----------
    def insurance_cost(self) -> int:
        return self.hands[0].bet // 2

    def can_insure(self) -> bool:
        return self.phase == INSURANCE and self.insurance_cost() > 0

    def answer_insurance(self, take: bool) -> None:
        """Викликати після списання страховки (якщо take). Далі дилер заглядає."""
        assert self.phase == INSURANCE
        if take:
            self.insurance = self.insurance_cost()
            self.invested += self.insurance
        self._peek()

    # ---------- дії гравця ----------
    def can_hit(self) -> bool:
        return self.phase == PLAYER and not self.hand.finished and not (self.hand.from_split and self.hand.cards[0][0] == "A")

    def can_double(self) -> bool:
        return self.phase == PLAYER and len(self.hand.cards) == 2 and not self.hand.finished and not (
            self.hand.from_split and self.hand.cards[0][0] == "A")

    def can_split(self) -> bool:
        h = self.hand
        return (self.phase == PLAYER and len(self.hands) == 1 and len(h.cards) == 2
                and h.cards[0][0] == h.cards[1][0] and not h.finished)

    def can_surrender(self) -> bool:
        return (self.phase == PLAYER and len(self.hands) == 1 and len(self.hand.cards) == 2
                and not self.hand.from_split)

    def extra_cost(self, action: str) -> int:
        """Скільки монет треба додатково списати для дії (double / split / insurance)."""
        if action in ("double", "split"):
            return self.hand.bet
        if action == "insurance":
            return self.insurance_cost()
        return 0

    def hit(self) -> None:
        assert self.can_hit()
        self.hand.cards.append(self._draw())
        self._advance()

    def stand(self) -> None:
        assert self.phase == PLAYER
        self.hand.stood = True
        self._advance()

    def double(self) -> None:
        """Ставку подвоює зовнішній код (списав extra_cost); тут додаємо одну карту й зупиняємось."""
        assert self.can_double()
        self.invested += self.hand.bet
        self.hand.bet *= 2
        self.hand.doubled = True
        self.hand.cards.append(self._draw())
        self.hand.stood = True
        self._advance()

    def split(self) -> None:
        assert self.can_split()
        h = self.hand
        self.invested += h.bet
        second = Hand(cards=[h.cards.pop()], bet=h.bet, from_split=True)
        h.from_split = True
        h.cards.append(self._draw())
        second.cards.append(self._draw())
        self.hands.append(second)
        for hand in self.hands:                 # туз після спліту: рівно одна карта
            if hand.cards[0][0] == "A":
                hand.stood = True
        self._advance()

    def surrender(self) -> None:
        assert self.can_surrender()
        self.hand.surrendered = True
        self._advance()

    def _advance(self) -> None:
        """Переходить до наступної незакінченої руки або до гри дилера."""
        while self.active < len(self.hands) and self.hands[self.active].finished:
            self.active += 1
        if self.active >= len(self.hands):
            self.active = len(self.hands) - 1
            self._finish()

    def auto_stand(self) -> None:
        """Таймаут: усі решту рук автоматично «Стоп» (страховку відхиляємо)."""
        if self.phase == INSURANCE:
            self.answer_insurance(False)
        while self.phase == PLAYER:
            self.stand()

    # ---------- дилер і виплати ----------
    def _finish(self) -> None:
        self.hole_hidden = False
        live = [h for h in self.hands if not h.busted and not h.surrendered]
        natural_only = len(self.hands) == 1 and self.hands[0].natural
        if live and not (natural_only or self.dealer_blackjack):
            while hand_value(self.dealer)[0] < 17:       # дилер стоїть на будь-якому 17
                card = self._draw()
                self.dealer.append(card)
                self.dealer_drawn.append(card)
        self.phase = DONE
        self._settle()

    def _settle(self) -> None:
        d_val = hand_value(self.dealer)[0]
        d_bj = self.dealer_blackjack
        total = 0
        for h in self.hands:
            if h.surrendered:
                h.result, h.payout = SURRENDER, h.bet // 2
            elif h.busted:
                h.result, h.payout = BUST, 0
            elif h.natural:
                if d_bj:
                    h.result, h.payout = PUSH, h.bet
                else:
                    h.result, h.payout = BLACKJACK, h.bet + h.bet * 3 // 2
            elif d_bj:
                h.result, h.payout = LOSE, 0
            elif d_val > 21 or h.value > d_val:
                h.result, h.payout = WIN, h.bet * 2
            elif h.value == d_val:
                h.result, h.payout = PUSH, h.bet
            else:
                h.result, h.payout = LOSE, 0
            total += h.payout
        if self.insurance and d_bj:
            total += self.insurance * 3          # 2:1 плюс повернена сама страховка
        self.payout_total = total

    @property
    def net(self) -> int:
        return self.payout_total - self.invested

    @property
    def outcome(self) -> str:
        """Загальний підсумок для анімації: win / lose / push."""
        return "win" if self.net > 0 else "lose" if self.net < 0 else "push"
