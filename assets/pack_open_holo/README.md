# Анімації відкриття паку для голо-карток

Якщо в паці випала голо (foil) картка, замість звичайної анімації з `assets/pack_open/` грається
анімація з цієї теки за рідкістю найкращої голо-картки. Колір смужки embed на цьому етапі завжди червоний.
Пак такий самий, як звичайний, щоб інтрига трималась до кінця: голо видно лише на картках і в ефектах, а **рідкість на паку не пишеться і не підсвічується**; вона відкривається лише на картках
(напис, зірки від 1 до 5, рамка кольору рідкості, значок HOLO, веселкова фольга).

Преміум-пак має власні теки: `assets/pack_open_premium/` (звичайні) і `assets/pack_open_premium_holo/` (з голо-карткою), лише rare+.
Пошук у боті: преміум+голо -> преміум -> голо -> звичайна (`play_open_animation`).

| Рідкість | Ефекти | Прев'ю |
| :--- | :--- | :---: |
| common | сріблясті промені, м'яка фольга | ![common](common.gif) |
| rare | сині промені, одна ударна хвиля, іскри | ![rare](rare.gif) |
| epic | фіолетово-рожеві промені, дві хвилі, більше іскор | ![epic](epic.gif) |
| mythic | багряні промені, сильна тряска, три хвилі, багато монет | ![mythic](mythic.gif) |
| legendary | повна веселка, три хвилі, 36 іскор | ![legendary](legendary.gif) |

## Як перерендерити
`pip install bpy numpy pillow`, потрібні ffmpeg і системні libEGL/libGL (для Eevee без GPU).
```
python tools/blender/pack_open_holo.py --variant holo --rarity all            # assets/pack_open_holo
python tools/blender/pack_open_holo.py --variant premium --rarity all         # assets/pack_open_premium
python tools/blender/pack_open_holo.py --variant premium_holo --rarity all    # assets/pack_open_premium_holo
python tools/blender/pack_open_holo.py --variant premium --rarity epic --frame 60   # один кадр для перегляду
```
