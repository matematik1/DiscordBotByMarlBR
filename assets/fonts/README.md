# Шрифти для картинки профілю (/me)

`DejaVuSans.ttf` і `DejaVuSans-Bold.ttf`: урізані (підмножина Latin + кирилиця + кілька символів, ~150 КБ разом) копії шрифту
[DejaVu Sans](https://dejavu-fonts.github.io/) (вільна ліцензія Bitstream Vera / DejaVu, дозволяє вбудовувати й поширювати).
Вони потрібні, щоб кирилиця малювалась однаково на Windows і на Linux-хості без системних шрифтів.
Шлях задає `PROFILE_FONT_DIR` у `utils/config.py`.

Для `/wrapped` додано `DejaVuSerif-Bold.ttf` (заголовки слайдів) і кілька символів-значків (♥ ⚡ ☠ ✚ ❄ ☄ ⚙ ☽ тощо) у Sans.
