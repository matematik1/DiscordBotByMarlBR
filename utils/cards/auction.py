"""Аукціон карток: сховище лотів (data/auctions.json) і логіка ставок.

Структура файлу:
{
    "next_id": 2,
    "lots": {"1": {"id": 1, "seller_id": 10, "seller_name": "A", "hero_id": 1, "start_price": 5000,
                   "buyout": 20000 або 0, "bid": 0, "bidder_id": 0, "bidder_name": "",
                   "ends": <unix-час>, "channel_id": 123}}
}
Картка на час лота забирається в продавця, ставка списується одразу, а попередня ставка повертається.
"""
import json
import os
import time

from utils.config import (
    AUCTION_COMMISSION_PERCENT, AUCTION_DURATION_HOURS, AUCTION_MAX_PER_USER, AUCTION_MIN_RARITY,
    AUCTION_MIN_STEP_PERCENT,
)
from utils.economy.currency import fmt_money
from utils.storage import add_user_money, try_spend_money
from . import storage
from .data import CARDS, RARITY_EMOJI, RARITY_RU, rarity_rank

AUCTION_FILE = os.path.join("data", "auctions.json")


def _load() -> dict:
    os.makedirs("data", exist_ok=True)
    data = {}
    if os.path.exists(AUCTION_FILE):
        try:
            with open(AUCTION_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
        except (OSError, json.JSONDecodeError):
            data = {}
    data.setdefault("next_id", 1)
    data.setdefault("lots", {})
    return data


def _save(data: dict) -> None:
    os.makedirs("data", exist_ok=True)
    with open(AUCTION_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=4, ensure_ascii=False)


def active_lots() -> list[dict]:
    """Активні лоти, найближчі до закриття першими."""
    return sorted(_load()["lots"].values(), key=lambda lot: lot["ends"])


def lot_title(lot: dict) -> str:
    card = CARDS[lot["hero_id"]]
    return f"{RARITY_EMOJI[card.rarity]} {card.name} ({RARITY_RU[card.rarity]})"


def lot_line(lot: dict) -> str:
    """Рядок лота для списку."""
    price = f"ставка **{fmt_money(lot['bid'])}**" if lot["bid"] else f"старт **{fmt_money(lot['start_price'])}**"
    buyout = f" · выкуп {fmt_money(lot['buyout'])}" if lot["buyout"] else ""
    return f"`#{lot['id']}` {lot_title(lot)} · {price}{buyout} · до <t:{int(lot['ends'])}:R> · продавец {lot['seller_name']}"


def min_next_bid(lot: dict) -> int:
    if not lot["bid"]:
        return lot["start_price"]
    return lot["bid"] + max(1, lot["bid"] * AUCTION_MIN_STEP_PERCENT // 100)


def get_lot(lot_id: int) -> dict | None:
    return _load()["lots"].get(str(lot_id))


def set_lot_message(lot_id: int, message_id: int) -> None:
    """Запамʼятовує повідомлення лота, щоб оновлювати його після ставок."""
    data = _load()
    if str(lot_id) in data["lots"]:
        data["lots"][str(lot_id)]["message_id"] = message_id
        _save(data)


def create_lot(seller_id: int, seller_name: str, hero_id: int, start_price: int, buyout: int,
               channel_id: int) -> tuple[str, dict | None]:
    """Виставляє картку. Повертає (текст, лот): лот None, якщо виставити не вдалося (текст починається з ❌)."""
    card = CARDS.get(hero_id)
    if card is None:
        return "❌ Такой карточки нет.", None
    if rarity_rank(card.rarity) < rarity_rank(AUCTION_MIN_RARITY):
        return f"❌ На аукцион можно выставлять карточки редкости {RARITY_RU[AUCTION_MIN_RARITY]} и выше.", None
    if start_price < 1:
        return "❌ Стартовая цена должна быть больше нуля.", None
    if buyout and buyout <= start_price:
        return "❌ Цена выкупа должна быть выше стартовой.", None
    data = _load()
    if sum(1 for lot in data["lots"].values() if lot["seller_id"] == seller_id) >= AUCTION_MAX_PER_USER:
        return f"❌ Можно держать не больше {AUCTION_MAX_PER_USER} лотов одновременно.", None
    if not storage.remove_card(seller_id, hero_id):
        return f"❌ У вас нет карточки **{card.name}**.", None
    lot_id = data["next_id"]
    data["next_id"] = lot_id + 1
    data["lots"][str(lot_id)] = {
        "id": lot_id, "seller_id": seller_id, "seller_name": seller_name, "hero_id": hero_id,
        "start_price": start_price, "buyout": buyout or 0, "bid": 0, "bidder_id": 0, "bidder_name": "",
        "ends": time.time() + AUCTION_DURATION_HOURS * 3600, "channel_id": channel_id,
    }
    _save(data)
    return f"🔨 Лот `#{lot_id}` выставлен. Торги {AUCTION_DURATION_HOURS} ч.", data["lots"][str(lot_id)]


def _settle(data: dict, lot: dict) -> str:
    """Завершує лот: передає картку й гроші. Лот видаляється з data (зберігати її має викликач)."""
    data["lots"].pop(str(lot["id"]), None)
    card = CARDS[lot["hero_id"]]
    if not lot["bidder_id"]:
        storage.add_cards(lot["seller_id"], [lot["hero_id"]])
        return f"⌛ Лот `#{lot['id']}` ({card.name}) закрыт без ставок, карточка вернулась <@{lot['seller_id']}>."
    storage.add_cards(lot["bidder_id"], [lot["hero_id"]])
    payout = lot["bid"] * (100 - AUCTION_COMMISSION_PERCENT) // 100
    add_user_money(lot["seller_id"], payout, lot["seller_name"])
    return (f"🏆 Лот `#{lot['id']}`: {lot_title(lot)} достаётся <@{lot['bidder_id']}> за {fmt_money(lot['bid'])}. "
            f"Продавец <@{lot['seller_id']}> получает {fmt_money(payout)} (комиссия {AUCTION_COMMISSION_PERCENT}%).")


def place_bid(lot_id: int, bidder_id: int, bidder_name: str, amount: int | None = None, buyout: bool = False) -> str:
    """Ставка (amount) або миттєвий викуп (buyout=True). Повертає текст відповіді."""
    data = _load()
    lot = data["lots"].get(str(lot_id))
    if lot is None or lot["ends"] <= time.time():
        return "❌ Лот не найден или торги уже закончились."
    if lot["seller_id"] == bidder_id:
        return "❌ Нельзя делать ставки на свой лот."
    if lot["bidder_id"] == bidder_id and not buyout:
        return "ℹ️ Ваша ставка уже лидирует."
    if buyout:
        if not lot["buyout"]:
            return "❌ У этого лота нет цены выкупа."
        amount = lot["buyout"]
    elif amount is None or amount < min_next_bid(lot):
        return f"❌ Минимальная ставка: {fmt_money(min_next_bid(lot))}."
    elif lot["buyout"] and amount >= lot["buyout"]:
        return f"❌ Ставка достигла цены выкупа, используйте выкуп ({fmt_money(lot['buyout'])})."
    if not try_spend_money(bidder_id, amount, bidder_name):
        return f"❌ Не хватает монет, нужно {fmt_money(amount)}."
    if lot["bidder_id"]:
        add_user_money(lot["bidder_id"], lot["bid"], lot["bidder_name"])  # повертаємо попередню ставку
    lot.update(bid=amount, bidder_id=bidder_id, bidder_name=bidder_name)
    if buyout:
        message = _settle(data, lot)
        _save(data)
        return message
    _save(data)
    return f"✅ Ваша ставка {fmt_money(amount)} на лот `#{lot_id}` принята. Монеты зарезервированы."


def cancel_lot(lot_id: int, user_id: int) -> str:
    """Продавець знімає лот, якщо ставок ще немає."""
    data = _load()
    lot = data["lots"].get(str(lot_id))
    if lot is None or lot["seller_id"] != user_id:
        return "❌ Это не ваш лот или он уже закрыт."
    if lot["bidder_id"]:
        return "❌ На лот уже сделана ставка, снять его нельзя."
    data["lots"].pop(str(lot_id))
    storage.add_cards(user_id, [lot["hero_id"]])
    _save(data)
    return f"↩️ Лот `#{lot_id}` снят, карточка вернулась в коллекцию."


def close_expired() -> list[tuple[dict, str]]:
    """Закриває прострочені лоти. Повертає [(лот, текст оголошення)]."""
    data = _load()
    now = time.time()
    results = [(lot, _settle(data, lot)) for lot in list(data["lots"].values()) if lot["ends"] <= now]
    if results:
        _save(data)
    return results
