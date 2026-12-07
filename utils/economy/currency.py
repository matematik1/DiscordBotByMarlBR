"""Валюта: назва, емодзі (кастомне з сервера або запасне) і форматування сум."""
import disnake

from utils.config import CURRENCY_EMOJI_NAME, CURRENCY_FALLBACK_SYMBOL, CURRENCY_NAME

_symbol = CURRENCY_FALLBACK_SYMBOL


def resolve_currency_symbol(bot: disnake.Client) -> str:
    """Шукає серед емодзі сервера емодзі з імʼям CURRENCY_EMOJI_NAME (викликати після on_ready)."""
    global _symbol
    emoji = disnake.utils.get(bot.emojis, name=CURRENCY_EMOJI_NAME)
    _symbol = str(emoji) if emoji else CURRENCY_FALLBACK_SYMBOL
    return _symbol


def symbol() -> str:
    return _symbol


def fmt_money(amount: int) -> str:
    """Сума з емодзі валюти: 1 500 <:dota_coin:...>."""
    return f"{int(amount):,}".replace(",", " ") + f" {_symbol}"


def currency_name() -> str:
    return CURRENCY_NAME


def fmt_plain(amount: int) -> str:
    """Сума текстом без емодзі (для списків вибору, де кастомні емодзі не рендеряться)."""
    return f"{int(amount):,}".replace(",", " ") + " дота-коинов"
