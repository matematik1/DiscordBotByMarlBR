"""Збирає GIF із PNG-кадрів render_holo.py: bloom-свічення + стиснення палітри.
Запуск: python make_gifs.py <frames_dir> <out_dir> [max_mb]"""
import glob, os, sys
import numpy as np
from PIL import Image, ImageFilter

RARITIES = ("common", "rare", "epic", "mythic", "legendary")


def bloom(img: Image.Image, strength: float = 0.55) -> Image.Image:
    a = np.asarray(img.convert("RGB"), dtype=np.float32) / 255
    bright = np.clip(a - 0.62, 0, 1) * 2.6
    glow = Image.fromarray((np.clip(bright, 0, 1) * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(9))
    glow2 = Image.fromarray((np.clip(bright, 0, 1) * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(3))
    out = a + strength * np.asarray(glow, dtype=np.float32) / 255 + 0.3 * np.asarray(glow2, dtype=np.float32) / 255
    return Image.fromarray((np.clip(out, 0, 1) * 255).astype(np.uint8))


def build(rarity: str, frames_dir: str, out_dir: str, max_mb: float):
    files = sorted(glob.glob(os.path.join(frames_dir, f"{rarity}_*.png")))
    if not files:
        return
    imgs = [bloom(Image.open(f)) for f in files]
    path = os.path.join(out_dir, f"{rarity}.gif")
    for colors in (128, 96, 64, 48):
        pal = [im.quantize(colors=colors, method=Image.Quantize.MEDIANCUT, dither=Image.Dither.FLOYDSTEINBERG) for im in imgs]
        pal[0].save(path, save_all=True, append_images=pal[1:], duration=40, loop=0, optimize=True, disposal=1)
        mb = os.path.getsize(path) / 1024 / 1024
        print(f"{rarity}: {len(files)} кадрів, {colors} кольорів, {mb:.2f} МБ")
        if mb <= max_mb:
            break


if __name__ == "__main__":
    frames, out = sys.argv[1], sys.argv[2]
    mx = float(sys.argv[3]) if len(sys.argv) > 3 else 6.0
    os.makedirs(out, exist_ok=True)
    for r in RARITIES:
        build(r, frames, out, mx)
