"""Кеш відповідей OpenDota/Stratz на диску: не ходимо в мережу при кожному запуску команди.

Дані гравця (сирі JSON, не картинки) зберігаються в data/opendota_cache.json і оновлюються не частіше разу на добу.
Якщо мережа лягла, а в кеші є застарілі дані, віддаємо їх замість помилки.

    value = await cached(f"profile:{account_id}", fetch)     # fetch: async-функція без аргументів
"""
from __future__ import annotations

import logging
import time
from typing import Any, Awaitable, Callable

from utils.config import OPENDOTA_CACHE_FILE, OPENDOTA_CACHE_TTL
from utils.jsonstore import read_json, update_json

log = logging.getLogger(__name__)


async def cached(key: str, fetch: Callable[[], Awaitable[Any]], ttl: int = OPENDOTA_CACHE_TTL) -> Any:
    """Свіже значення з кешу або результат fetch(). None з fetch не кешується; помилка fetch, а в кеші є старе: беремо старе."""
    entry = read_json(OPENDOTA_CACHE_FILE, default={}).get(key)
    if entry and time.time() - entry["ts"] < ttl:
        return entry["data"]
    try:
        data = await fetch()
    except Exception:
        if entry:
            log.warning("opendota_cache: %s не оновився, віддаю застарілі дані", key)
            return entry["data"]
        raise
    if data is None:
        return entry["data"] if entry else None
    with update_json(OPENDOTA_CACHE_FILE, default={}) as cache:
        cache[key] = {"ts": time.time(), "data": data}
    return data
