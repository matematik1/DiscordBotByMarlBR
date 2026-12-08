# Голографічні анімації карток за рідкістю

Показуються другим етапом після GIF відкриття паку (`utils/cards/helpers.py`, `find_holo_animation`).
Рідкість береться за найкращою карткою паку. Колір смужки embed під час етапу завжди червоний, рідкість не видається.
Налаштування: `CARD_HOLO_ENABLED`, `CARD_HOLO_DIR`, `CARD_HOLO_SECONDS` у `utils/config.py`.

| Рідкість | Стиль | Прев'ю |
| :--- | :--- | :---: |
| common | сталевий фольгований відблиск, м'яке погойдування | ![common](common.gif) |
| rare | блакитна смугаста голограма, діагональний проблиск, бульбашки-іскри вгору | ![rare](rare.gif) |
| epic | фіолетова призма (комірки Вороного), повний оберт, орбітальні іскри | ![epic](epic.gif) |
| mythic | багряна плазма, левітація, два енергетичні кільця, жар вгору | ![mythic](mythic.gif) |
| legendary | золоті промені, два оберти з веселковою фольгою, спалах-фінал | ![legendary](legendary.gif) |

## Як перерендерити
Потрібні `pip install bpy pillow numpy` (Python 3.13 для bpy 5.x).

```
python tools/holo/render_holo.py all /tmp/frames 48 20   # або одна рідкість: legendary
python tools/holo/make_gifs.py /tmp/frames assets/pack_open_holo 6
```
Текстуру картки задають змінні `CARD_TEX` / `CARD_BACK` (за замовчуванням файли з pack_textured).
