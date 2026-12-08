# Анімації відкриття паку для голо-карток

Якщо в паці випала голо (foil) картка, замість звичайної анімації з `assets/pack_open/` грається
анімація з цієї теки за рідкістю найкращої голо-картки. Колір смужки embed на цьому етапі завжди червоний.
Налаштування: `CARD_HOLO_ENABLED`, `CARD_HOLO_DIR` у `utils/config.py`.

Картки в анімації мають напис рідкості, кількість зірок (1 для common ... 5 для legendary),
рамку кольору рідкості, значок HOLO і веселкову фольгу, що перелівається.

| Рідкість | Ефекти | Прев'ю |
| :--- | :--- | :---: |
| common | сріблясті промені, м'яка фольга | ![common](common.gif) |
| rare | сині промені, одна ударна хвиля, іскри | ![rare](rare.gif) |
| epic | фіолетово-рожеві промені, дві хвилі, більше іскор | ![epic](epic.gif) |
| mythic | багряні промені, сильна тряска, три хвилі, багато монет | ![mythic](mythic.gif) |
| legendary | повна веселка, три хвилі, 36 іскор, золоті монети | ![legendary](legendary.gif) |

## Як перерендерити
`pip install bpy numpy pillow`, потрібні ffmpeg і системні libEGL/libGL (для Eevee без GPU).
```
python tools/blender/pack_open_holo.py --rarity all
python tools/blender/pack_open_holo.py --rarity legendary --frame 80   # один кадр для перегляду
```
