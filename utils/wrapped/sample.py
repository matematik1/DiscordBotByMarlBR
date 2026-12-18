"""Синтетичні дані для тестів і прев'ю слайдів (без мережі)."""
import random
from datetime import datetime

from .compute import TZ, compute_wrapped

HEROES = {1: "Anti-Mage", 14: "Pudge", 105: "Techies", 101: "Skywrath Mage", 113: "Arc Warden",
          5: "Crystal Maiden", 135: "Dawnbreaker", 35: "Sniper", 53: "Nature's Prophet", 11: "Shadow Fiend",
          74: "Invoker", 8: "Juggernaut", 44: "Phantom Assassin", 21: "Windranger"}


def sample_matches(n: int = 606, seed: int = 7, year: int = 2026) -> list[dict]:
    rnd = random.Random(seed)
    start = int(datetime(year, 1, 2, 18, tzinfo=TZ).timestamp())
    end = int(datetime(year, 12, 17, 23, tzinfo=TZ).timestamp())
    ids = list(HEROES)
    weights = [3, 55, 49, 27, 23, 20, 12, 10, 9, 8, 6, 5, 4, 3]
    out, t, win_chance = [], start, 0.525
    for i in range(n):
        t += rnd.randint(1800, 2 * (end - start) // n)
        if t > end:
            t = end - (n - i) * 60
        dur = max(540, int(rnd.gauss(1950, 520)))
        win = rnd.random() < win_chance
        slot = rnd.choice([0, 1, 2, 3, 4, 128, 129, 130, 131, 132])
        m = {"match_id": 8_600_000_000 + i * 913, "player_slot": slot, "radiant_win": win == (slot < 128),
             "duration": dur, "game_mode": rnd.choice([23, 23, 22, 22, 22, 1]), "lobby_type": rnd.choice([0, 7, 7, 0]),
             "hero_id": rnd.choices(ids, weights)[0], "start_time": t, "lane_role": rnd.choice([1, 1, 2, 3, 3, 4]),
             "kills": max(0, int(rnd.gauss(7.5, 4))), "deaths": max(0, int(rnd.gauss(9.5, 3.5))),
             "assists": max(0, int(rnd.gauss(15, 6))), "party_size": rnd.choice([1, 1, 1, 2, 3]),
             "leaver_status": 0, "gold_per_min": int(rnd.gauss(560, 140)), "xp_per_min": int(rnd.gauss(640, 150)),
             "last_hits": int(rnd.gauss(120, 60)), "denies": int(rnd.gauss(4, 3)) if rnd.random() < .8 else 0,
             "hero_damage": int(rnd.gauss(28000, 9000)), "tower_damage": int(rnd.gauss(2300, 1500)),
             "hero_healing": int(abs(rnd.gauss(650, 900)))}
        inv = [rnd.choice([1, 116, 108, 63, 50, 41, 0, 0]) for _ in range(6)]
        for k, v in enumerate(inv):
            m[f"item_{k}"] = v
        out.append(m)
    return out


def sample_data() -> dict:
    d = compute_wrapped(sample_matches(), HEROES, 2026)
    d["words"] = [["gg", 120], ["прайм", 90], ["mid", 64], ["report", 41], ["ну блин", 33], ["sorry", 30], ["gl", 28],
                  ["pos", 25], ["wp", 24], ["lol", 22], ["давай", 21], ["тильт", 19], ["фид", 18], ["ez", 17],
                  ["pls", 16], ["ахах", 14], ["bruh", 13], ["push", 12], ["roshan", 11], ["glhf", 10], ["нуб", 9],
                  ["mmr", 9], ["go", 8], ["ща", 8], ["бкб", 7], ["hello", 6], ["ward", 6], ["cringe", 5], ["fun", 4]]
    d["peers"] = [{"name": "Satanit", "games": 88, "wins": 49}, {"name": "Pudge Enjoyer", "games": 61, "wins": 30},
                  {"name": "Mamatkunem", "games": 40, "wins": 22}, {"name": "ВасяПупкин", "games": 17, "wins": 9}]
    d["persona"] = "Matem"
    return d
