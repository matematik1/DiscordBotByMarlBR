"""Логіка черги треків без Discord: додавання, перемішування, режими повтору (тестується окремо)."""
import random
from dataclasses import dataclass, field
from typing import Optional

LOOP_OFF, LOOP_TRACK, LOOP_QUEUE = "off", "track", "queue"
LOOP_CYCLE = (LOOP_OFF, LOOP_TRACK, LOOP_QUEUE)


@dataclass
class Track:
    """Один трек. url порожній для метаданих зі Spotify/Яндекс: стрім шукається прямо перед відтворенням."""
    title: str
    artist: str = ""
    duration: Optional[int] = None        # секунди
    url: Optional[str] = None             # сторінка треку (YouTube/SoundCloud) або посилання для показу
    source: str = "youtube"               # youtube | soundcloud | spotify | yandex
    thumbnail: Optional[str] = None
    requester_id: int = 0
    requester_name: str = ""
    stream_source: Optional[str] = None   # звідки реально беремо звук (youtube/soundcloud), заповнюється при відтворенні
    stream_page: Optional[str] = None     # сторінка, з якої yt-dlp бере звук (для Spotify/Яндекс: знайдений аналог)

    @property
    def search_query(self) -> str:
        return f"{self.artist} - {self.title}".strip(" -") if self.artist else self.title

    @property
    def needs_resolve(self) -> bool:
        """Треки Spotify/Яндекс не мають прямого стріму, їх треба знайти на YouTube/SoundCloud."""
        return self.source in ("spotify", "yandex")


def format_duration(seconds: Optional[int]) -> str:
    if seconds is None:
        return "—"
    seconds = int(seconds)
    h, rem = divmod(seconds, 3600)
    m, s = divmod(rem, 60)
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m}:{s:02d}"


@dataclass
class MusicQueue:
    """Поточний трек + черга очікування. Повтор черги повертає відіграний трек у кінець."""
    max_size: int = 200
    current: Optional[Track] = None
    items: list = field(default_factory=list)
    loop: str = LOOP_OFF

    def __len__(self) -> int:
        return len(self.items)

    def add(self, track: Track) -> int:
        """Додає в кінець, повертає позицію (1 = наступний). 0 якщо черга повна."""
        if len(self.items) >= self.max_size:
            return 0
        self.items.append(track)
        return len(self.items)

    def add_many(self, tracks: list) -> int:
        """Додає скільки влізе, повертає кількість доданих."""
        free = max(0, self.max_size - len(self.items))
        chunk = tracks[:free]
        self.items.extend(chunk)
        return len(chunk)

    def insert_next(self, track: Track) -> None:
        self.items.insert(0, track)

    def advance(self, skipped: bool = False) -> Optional[Track]:
        """Переходить до наступного треку. Повтор одного треку ігнорується при ручному пропуску."""
        prev = self.current
        if prev is not None and not skipped and self.loop == LOOP_TRACK:
            return prev
        if prev is not None and self.loop == LOOP_QUEUE:
            self.items.append(prev)
        self.current = self.items.pop(0) if self.items else None
        return self.current

    def remove(self, position: int) -> Optional[Track]:
        """Видаляє трек за позицією (з 1)."""
        if 1 <= position <= len(self.items):
            return self.items.pop(position - 1)
        return None

    def move(self, src: int, dst: int) -> Optional[Track]:
        if not (1 <= src <= len(self.items) and 1 <= dst <= len(self.items)):
            return None
        track = self.items.pop(src - 1)
        self.items.insert(dst - 1, track)
        return track

    def shuffle(self, rng: Optional[random.Random] = None) -> None:
        (rng or random).shuffle(self.items)

    def clear(self) -> int:
        n = len(self.items)
        self.items.clear()
        return n

    def cycle_loop(self) -> str:
        self.loop = LOOP_CYCLE[(LOOP_CYCLE.index(self.loop) + 1) % len(LOOP_CYCLE)]
        return self.loop

    def total_duration(self) -> int:
        return sum(t.duration or 0 for t in self.items)

    def page(self, page: int, per_page: int = 10) -> tuple:
        """(треки сторінки, номер першої позиції, всього сторінок); номер сторінки обрізається до діапазону."""
        pages = max(1, -(-len(self.items) // per_page))
        page = max(0, min(page, pages - 1))
        start = page * per_page
        return self.items[start:start + per_page], start + 1, pages
