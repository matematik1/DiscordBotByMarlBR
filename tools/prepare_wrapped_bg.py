"""Готує фони для Dota 2 Wrapped: обрізає під 1080x1350 і стискає в JPEG (~100-200 КБ).

Використання: python tools/prepare_wrapped_bg.py вхідне.jpg вихідне.jpg [зсув_по_x 0..1]
Файли кладуться в assets/wrapped_bg/bgNN.jpg (порядок = порядок слайдів), джерела й ліцензії в CREDITS.md.
"""
import sys

from PIL import Image

W, H = 1080, 1350


def main(src: str, dst: str, shift: float = 0.5) -> None:
    im = Image.open(src).convert("RGB")
    scale = max(W / im.width, H / im.height)
    im = im.resize((round(im.width * scale), round(im.height * scale)), Image.Resampling.LANCZOS)
    left = round((im.width - W) * shift)
    top = (im.height - H) // 2
    im.crop((left, top, left + W, top + H)).save(dst, "JPEG", quality=74, optimize=True, progressive=True)


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2], float(sys.argv[3]) if len(sys.argv) > 3 else 0.5)
