# Анімація колеса фортуни

`spin.gif` — універсальна анімація для `/wheel` (шлях `WHEEL_ANIMATION` у `utils/config.py`). Вона не залежить від призу:
результат бот показує в embed після GIF. Файл до 8 МБ (`WHEEL_ANIMATION_MAX_MB`), інакше бот одразу покаже результат.
Перерендер: `python tools/blender/wheel_spin.py`.
