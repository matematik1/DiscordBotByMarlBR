"""Безпечне JSON-сховище: атомарний запис, блокування, резервна копія.

Навіщо: раніше кожен модуль сам читав і перезаписував JSON-файл. Якщо бот падав
посеред запису, файл ставав обрізаним, а наступне читання повертало порожні
дані, які потім перезаписували все. Тут це виправлено в одному місці.

Найпростіше використання (див. README, розділ «Сховище JSON»):

    from utils.jsonstore import read_json, update_json

    # прочитати (файлу немає, значить буде default)
    data = read_json("data/mygame.json", default={})

    # змінити й зберегти одним блоком: усередині файл заблокований,
    # збереження станеться саме при виході з `with` (якщо не було помилки)
    with update_json("data/mygame.json", default={}) as data:
        data["scores"] = data.get("scores", 0) + 1

Гарантії:
- запис атомарний (тимчасовий файл + os.replace): файл завжди або старий, або новий;
- перед заміною попередня версія копіюється в `<файл>.bak`;
- якщо основний файл пошкоджений, береться `.bak`; пошкоджений файл не стирається,
  а переіменовується в `<файл>.corrupt-<час>`, щоб його можна було переглянути;
- один файл змінює лише один потік одночасно (threading.RLock на файл). Код бота
  синхронний і виконується в одному потоці, тож між читанням і записом усередині
  `with update_json(...)` інша команда не втрутиться; блокування захищає ще й від
  `asyncio.to_thread`. Не робіть `await` усередині `with update_json(...)`.
- якщо всередині `with` виникла помилка, нічого не зберігається.
"""
from __future__ import annotations

import copy
import json
import logging
import os
import shutil
import tempfile
import threading
import time
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterator

log = logging.getLogger(__name__)

_locks: dict[str, threading.RLock] = {}
_locks_guard = threading.Lock()


def _key(path: str | os.PathLike) -> str:
    return os.path.abspath(os.fspath(path))


def _lock_for(path: str | os.PathLike) -> threading.RLock:
    key = _key(path)
    with _locks_guard:
        return _locks.setdefault(key, threading.RLock())


def _read_file(path: str) -> Any:
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def _quarantine(path: str) -> None:
    """Відкладає пошкоджений файл убік, щоб його не перезаписали."""
    target = f"{path}.corrupt-{int(time.time())}"
    try:
        os.replace(path, target)
        log.error("Файл %s пошкоджений, збережено як %s", path, target)
    except OSError:
        log.exception("Не вдалося перемістити пошкоджений файл %s", path)


def _load_unlocked(path: str, default: Any) -> Any:
    path = os.fspath(path)
    backup = path + ".bak"
    if os.path.exists(path):
        try:
            return _read_file(path)
        except (OSError, ValueError):
            log.exception("Не вдалося прочитати %s", path)
            _quarantine(path)
    if os.path.exists(backup):
        try:
            data = _read_file(backup)
            log.warning("Дані %s відновлено з резервної копії", path)
            return data
        except (OSError, ValueError):
            log.exception("Резервна копія %s теж пошкоджена", backup)
    return copy.deepcopy(default)


def _write_unlocked(path: str, data: Any) -> None:
    path = os.fspath(path)
    folder = os.path.dirname(os.path.abspath(path))
    os.makedirs(folder, exist_ok=True)
    text = json.dumps(data, indent=4, ensure_ascii=False)  # якщо дані не серіалізуються, файл не чіпаємо
    fd, tmp = tempfile.mkstemp(dir=folder, prefix=os.path.basename(path) + ".", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(text)
            f.flush()
            os.fsync(f.fileno())
        if os.path.exists(path):
            try:
                # копія саме валідної версії: пошкоджену в .bak не кладемо
                _read_file(path)
                shutil.copyfile(path, path + ".bak")
            except (OSError, ValueError):
                pass
        os.replace(tmp, path)
    except BaseException:
        try:
            os.remove(tmp)
        except OSError:
            pass
        raise


def read_json(path: str | os.PathLike, default: Any = None) -> Any:
    """Читає JSON. Немає файлу (і копії) → копія default. Не змінює файл на диску."""
    with _lock_for(path):
        return _load_unlocked(os.fspath(path), {} if default is None else default)


def write_json(path: str | os.PathLike, data: Any) -> None:
    """Повністю замінює вміст файлу (атомарно). Для зміни наявних даних краще update_json."""
    with _lock_for(path):
        _write_unlocked(os.fspath(path), data)


@contextmanager
def update_json(path: str | os.PathLike, default: Any = None) -> Iterator[Any]:
    """Блокує файл, віддає дані для зміни і зберігає їх при виході з `with`.

    Змінюйте об'єкт на місці. Якщо всередині виникла помилка, зміни не зберігаються.
    Якщо потрібно «не зберігати» без помилки, нічого не міняйте: запис тоді пропускається.
    """
    with _lock_for(path):
        data = _load_unlocked(os.fspath(path), {} if default is None else default)
        snapshot = json.dumps(data, sort_keys=True, ensure_ascii=False)
        yield data
        if json.dumps(data, sort_keys=True, ensure_ascii=False) != snapshot or not os.path.exists(path):
            _write_unlocked(os.fspath(path), data)


# Для сумісності зі старим кодом, який має окремі _load/_save.
load_json = read_json
save_json = write_json
