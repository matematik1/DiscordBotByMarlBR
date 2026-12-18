"""Завантаження даних року з OpenDota з чергою запитів і кешем на диску.

Ліміти OpenDota без ключа: ~60 запитів/хв і 2000/добу. Тому:
- усі запити йдуть через одну чергу з паузою (_throttle), 429 повторюємо з очікуванням;
- на гравця потрібно 4 запити (профіль, матчі, хмара слів, напарники), готовий результат кешується (WRAPPED_CACHE_TTL);
- довідник героїв кешується на тиждень.
Необовʼязковий ключ OPENDOTA_API_KEY у .env підвищує ліміти.
"""
from __future__ import annotations

import asyncio
import logging
import time
from datetime import datetime, timezone

import aiohttp

from utils.config import OPENDOTA_API_KEY, WRAPPED_CACHE_FILE, WRAPPED_CACHE_TTL, WRAPPED_YEAR
from utils.jsonstore import read_json, update_json
from .compute import compute_wrapped

log = logging.getLogger(__name__)
BASE = "https://api.opendota.com/api"
MATCH_FIELDS = ["match_id", "player_slot", "radiant_win", "duration", "game_mode", "lobby_type", "hero_id",
                "start_time", "lane_role", "kills", "deaths", "assists", "party_size", "leaver_status",
                "gold_per_min", "xp_per_min", "last_hits", "denies", "hero_damage", "tower_damage", "hero_healing",
                *[f"item_{i}" for i in range(6)], *[f"backpack_{i}" for i in range(3)]]

_gate = asyncio.Lock()
_last_call = 0.0
MIN_GAP = 1.1            # секунд між запитами (≈55/хв)
_inflight: dict[int, asyncio.Future] = {}


class WrappedError(Exception):
    """Помилка з готовим текстом для користувача (російською)."""


async def _get(session: aiohttp.ClientSession, path: str, params: dict | None = None, timeout: int = 60):
    global _last_call
    params = dict(params or {})
    if OPENDOTA_API_KEY:
        params["api_key"] = OPENDOTA_API_KEY
    for attempt in range(4):
        async with _gate:                       # пауза між запитами, незалежно від користувачів
            wait = MIN_GAP - (time.monotonic() - _last_call)
            if wait > 0:
                await asyncio.sleep(wait)
            _last_call = time.monotonic()
        try:
            async with session.get(f"{BASE}{path}", params=params, timeout=aiohttp.ClientTimeout(total=timeout)) as r:
                if r.status == 429 or r.status >= 500:
                    await asyncio.sleep(3 * (attempt + 1))
                    continue
                if r.status != 200:
                    raise WrappedError(f"OpenDota ответил кодом {r.status}.")
                return await r.json(content_type=None)
        except (aiohttp.ClientError, asyncio.TimeoutError):
            await asyncio.sleep(2 * (attempt + 1))
    raise WrappedError("OpenDota сейчас не отвечает. Попробуйте через пару минут.")


async def _heroes(session) -> dict[int, str]:
    cache = read_json(WRAPPED_CACHE_FILE, default={})
    ent = cache.get("_heroes")
    if ent and time.time() - ent["ts"] < 7 * 86400:
        return {int(k): v for k, v in ent["data"].items()}
    try:
        raw = await _get(session, "/constants/heroes", timeout=30)
        heroes = {int(h["id"]): h["localized_name"] for h in raw.values()}
    except Exception:
        log.warning("wrapped: довідник героїв з OpenDota недоступний, беремо локальний")
        from utils.event.dle.helpers import HeroInfo
        heroes = {int(h["heroId"]): h["championName"] for h in HeroInfo}
        return heroes
    with update_json(WRAPPED_CACHE_FILE, default={}) as c:
        c["_heroes"] = {"ts": time.time(), "data": {str(k): v for k, v in heroes.items()}}
    return heroes


def _days_back() -> int:
    """Скільки діб назад від сьогодні до 1 січня року (OpenDota приймає фільтр date=дні)."""
    start = datetime(WRAPPED_YEAR, 1, 1, tzinfo=timezone.utc)
    return max(1, (datetime.now(timezone.utc) - start).days + 2)


def _top_words(wc: dict | None, limit: int = 45) -> list[list]:
    words = (wc or {}).get("my_word_counts") or {}
    items = [(w, c) for w, c in words.items() if len(w) > 1 and not w.isdigit()]
    items.sort(key=lambda kv: -kv[1])
    return [[w, c] for w, c in items[:limit]]


async def _build(account_id: int) -> dict:
    headers = {"User-Agent": "DiscordBot-Wrapped/1.0"}
    async with aiohttp.ClientSession(headers=headers, trust_env=True) as s:
        heroes = await _heroes(s)
        date = {"date": _days_back()}
        # профіль: лише щоб відрізнити приватний профіль від порожнього року
        profile = await _get(s, f"/players/{account_id}", timeout=30)
        if not isinstance(profile, dict) or not profile.get("profile"):
            raise WrappedError("OpenDota не знает такой аккаунт. Проверьте Friend ID через `/dota connect`.")
        matches = await _get(s, f"/players/{account_id}/matches",
                             {**date, "project": MATCH_FIELDS, "significant": 0}, timeout=120)
        if not isinstance(matches, list):
            matches = []
        data = compute_wrapped(matches, heroes, WRAPPED_YEAR)
        if data is None:
            raise WrappedError(
                f"За {WRAPPED_YEAR} год у OpenDota нет ваших матчей. Возможно, профиль закрыт: в Dota 2 откройте "
                "Настройки → Социальные сети → «Показывать публичные данные матчей», сыграйте матч и повторите.")
        try:
            words = _top_words(await _get(s, f"/players/{account_id}/wordcloud", date, timeout=60))
        except WrappedError:
            words = []
        peers = []
        try:
            raw = await _get(s, f"/players/{account_id}/peers", date, timeout=60)
            raw = [p for p in raw if p.get("account_id") != account_id and p.get("with_games", 0) >= 3]
            raw.sort(key=lambda p: -p["with_games"])
            peers = [{"name": p.get("personaname") or f"ID {p['account_id']}", "games": p["with_games"],
                      "wins": p.get("with_win", 0)} for p in raw[:4]]
        except WrappedError:
            pass
        data.update(words=words, peers=peers, persona=(profile["profile"].get("personaname") or ""),
                    avatar_url=(profile["profile"].get("avatarfull") or ""),
                    ts=time.time())
        return data


async def get_wrapped(account_id: int, force: bool = False) -> dict:
    """Дані для слайдів: з кешу або з OpenDota. Одночасні запити одного гравця обʼєднуються."""
    cache = read_json(WRAPPED_CACHE_FILE, default={})
    ent = cache.get(str(account_id))
    if ent and not force and time.time() - ent["ts"] < WRAPPED_CACHE_TTL and ent.get("year") == WRAPPED_YEAR:
        return ent
    fut = _inflight.get(account_id)
    if fut:
        return await asyncio.shield(fut)
    fut = asyncio.get_running_loop().create_future()
    _inflight[account_id] = fut
    try:
        try:
            data = await _build(account_id)
        except WrappedError:
            if ent and ent.get("year") == WRAPPED_YEAR:      # OpenDota ліг: показуємо вчорашні (збережені) дані
                log.warning("wrapped: OpenDota недоступний, віддаю збережені дані %s", account_id)
                fut.set_result(ent)
                return ent
            raise
        with update_json(WRAPPED_CACHE_FILE, default={}) as c:
            c[str(account_id)] = data
        fut.set_result(data)
        return data
    except BaseException as e:
        fut.set_exception(e if isinstance(e, Exception) else WrappedError("Отменено."))
        fut.exception()          # позначаємо як прочитану, щоб asyncio не лаявся
        raise
    finally:
        _inflight.pop(account_id, None)
