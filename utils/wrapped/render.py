"""Малювання слайдів Dota 2 Wrapped (Pillow). Усе процедурне: фон, гірлянди, ялинки, лавр, діаграми.

Головна функція: build_slides(data, name, avatar_bytes) -> список Slide (ключ, назва, JPEG-байти, підпис).
Шрифти беремо з assets/fonts (DejaVu Sans + Serif Bold із кирилицею), як і в /me.
"""
from __future__ import annotations

import io
import math
import os
import random
from dataclasses import dataclass
from functools import lru_cache

from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont

from utils.config import PROFILE_FONT_DIR, WRAPPED_YEAR
from . import compute as C

W, H = 1080, 1350
GOLD, CREAM, LAV, DIM = (236, 200, 110), (247, 240, 224), (210, 196, 255), (168, 170, 196)
WHITE = (255, 255, 255)
RED = (230, 60, 70)
BRAND = "MarlBR · Dota 2 Wrapped"

# (верх, низ, акцент, колір свічення): різна «погода» для слайдів
THEMES = [
    ((22, 20, 52), (8, 8, 22), (176, 120, 255), (110, 70, 220)),
    ((14, 28, 58), (6, 10, 24), (96, 190, 255), (50, 110, 210)),
    ((30, 18, 54), (10, 7, 22), (206, 150, 255), (140, 70, 200)),
    ((16, 34, 52), (6, 12, 22), (110, 220, 200), (40, 140, 150)),
    ((44, 18, 44), (14, 7, 20), (255, 140, 170), (200, 60, 110)),
    ((20, 24, 60), (7, 8, 24), (140, 160, 255), (80, 90, 220)),
]


@dataclass
class Slide:
    key: str
    title: str
    jpg: bytes
    caption: str = ""


# ---------------------------------------------------------------- шрифти / базові примітиви

@lru_cache(maxsize=64)
def font(size: int, kind: str = "bold") -> ImageFont.FreeTypeFont:
    name = {"bold": "DejaVuSans-Bold.ttf", "reg": "DejaVuSans.ttf", "serif": "DejaVuSerif-Bold.ttf"}[kind]
    for path in (os.path.join(PROFILE_FONT_DIR, name), name, "arial.ttf", "LiberationSans-Regular.ttf"):
        try:
            return ImageFont.truetype(path, size)
        except OSError:
            continue
    return ImageFont.load_default(size)


def tw(d, text, f) -> float:
    return d.textlength(text, font=f)


def fit(d, text, kind, size, max_w, min_size=18):
    while size > min_size and tw(d, text, font(size, kind)) > max_w:
        size -= 2
    return font(size, kind)


def clip(d, text, f, max_w):
    if tw(d, text, f) <= max_w:
        return text
    while text and tw(d, text + "…", f) > max_w:
        text = text[:-1]
    return text + "…"


def wrap(d, text, f, max_w) -> list[str]:
    lines, cur = [], ""
    for word in text.split():
        trial = (cur + " " + word).strip()
        if tw(d, trial, f) <= max_w or not cur:
            cur = trial
        else:
            lines.append(cur)
            cur = word
    return lines + ([cur] if cur else [])


def spaced(d, x, y, text, f, fill, sp=4, anchor="l"):
    width = sum(tw(d, ch, f) for ch in text) + sp * (len(text) - 1)
    if anchor == "r":
        x -= width
    elif anchor == "m":
        x -= width / 2
    for ch in text:
        d.text((x, y), ch, font=f, fill=fill)
        x += tw(d, ch, f) + sp


def mix(a, b, r):
    return tuple(int(x * (1 - r) + y * r) for x, y in zip(a, b))


def layer() -> Image.Image:
    return Image.new("RGBA", (W, H), (0, 0, 0, 0))


def panel(img, box, r=30, fill=(255, 255, 255, 22), outline=(255, 255, 255, 54), width=2):
    lay = Image.new("RGBA", img.size, (0, 0, 0, 0))
    ImageDraw.Draw(lay).rounded_rectangle(box, r, fill=fill, outline=outline, width=width)
    img.alpha_composite(lay)


def rgba(c, a):
    return (*c[:3], a)


# ---------------------------------------------------------------- фон

BG_DIR = os.path.join("assets", "wrapped_bg")


@lru_cache(maxsize=1)
def _photo_files() -> tuple[str, ...]:
    """Фото-фони (assets/wrapped_bg/*.jpg, джерела в CREDITS.md). Немає файлів, малюємо процедурний фон."""
    try:
        return tuple(sorted(os.path.join(BG_DIR, f) for f in os.listdir(BG_DIR) if f.lower().endswith((".jpg", ".jpeg", ".png"))))
    except OSError:
        return ()


def _photo(seed: int) -> Image.Image | None:
    files = _photo_files()
    if not files:
        return None
    try:
        with Image.open(files[(seed - 1) % len(files)]) as im:
            im = im.convert("RGBA")
            scale = max(W / im.width, H / im.height)
            im = im.resize((round(im.width * scale), round(im.height * scale)), Image.Resampling.LANCZOS)
            left, top = (im.width - W) // 2, (im.height - H) // 2
            return im.crop((left, top, left + W, top + H)).filter(ImageFilter.GaussianBlur(1.2))
    except Exception:
        return None


@lru_cache(maxsize=24)
def _bg_cached(theme: int, seed: int) -> bytes:
    top, bot, acc, glow = THEMES[theme % len(THEMES)]
    rnd = random.Random(seed * 131 + theme)
    photo = _photo(seed)
    img = Image.new("RGBA", (W, H))
    d = ImageDraw.Draw(img)
    for y in range(H):
        d.line([(0, y), (W, y)], fill=mix(top, bot, y / (H - 1)) + (255,))
    if photo is not None:
        # фото під темним тонованим шаром: текст лишається читабельним, а фон у кожного слайда свій
        img.alpha_composite(photo)
        col = Image.new("RGBA", (1, H))
        col.putdata([(*mix(top, bot, y / (H - 1)), int(105 + 80 * y / (H - 1))) for y in range(H)])
        img.alpha_composite(col.resize((W, H)))
        d = ImageDraw.Draw(img)
    # м'яке свічення (малюємо в 1/4 розміру, потім розтягуємо)
    g = Image.new("RGBA", (W // 4, H // 4), (0, 0, 0, 0))
    gd = ImageDraw.Draw(g)
    gd.ellipse((W // 4 * .1, H // 4 * .28, W // 4 * .9, H // 4 * .78), fill=rgba(glow, 70))
    gd.ellipse((-40, H // 4 * .78, W // 4 * .5, H // 4 * 1.2), fill=rgba(acc, 34))
    g = g.filter(ImageFilter.GaussianBlur(26)).resize((W, H), Image.Resampling.BILINEAR)
    img.alpha_composite(g)
    # ялинки внизу (без фото-фону)
    trees = layer()
    td = ImageDraw.Draw(trees)
    for cx, base, hgt, shade in ((90, H + 20, 520, 0), (1000, H + 30, 600, 1), (300, H + 40, 380, 2), (790, H + 40, 340, 2)):
        col = mix(top, (0, 0, 0), .35 + .12 * shade)
        tiers = 6
        for t in range(tiers):
            ty = base - hgt + t * hgt / tiers * .86
            half = 40 + t * (hgt / 7)
            td.polygon([(cx, ty - 30), (cx - half, ty + hgt / tiers + 40), (cx + half, ty + hgt / tiers + 40)],
                       fill=rgba(col, 230))
    if photo is None:
        img.alpha_composite(trees)
    # гірлянда
    glow_l, crisp = layer(), layer()
    gl, cd = ImageDraw.Draw(glow_l), ImageDraw.Draw(crisp)
    colors = [(255, 90, 100), (255, 200, 80), (110, 220, 140), (110, 170, 255), (200, 130, 255)]
    pts = []
    for i in range(0, 25):
        x = i * W / 24
        pts.append((x, 24 + 30 * math.sin(i / 24 * math.pi * 3) ** 2))
    cd.line(pts, fill=(40, 40, 60, 255), width=3, joint="curve")
    for i, (x, y) in enumerate(pts):
        c = colors[i % len(colors)]
        gl.ellipse((x - 17, y - 5, x + 17, y + 29), fill=rgba(c, 190))
        cd.ellipse((x - 6, y + 2, x + 6, y + 16), fill=rgba(mix(c, WHITE, .35), 255))
    img.alpha_composite(glow_l.filter(ImageFilter.GaussianBlur(9)))
    img.alpha_composite(crisp)
    # сніг
    snow, sd = layer(), None
    sd = ImageDraw.Draw(snow)
    for _ in range(170):
        x, y, r = rnd.randrange(W), rnd.randrange(H), rnd.choice((1, 1, 1, 2, 2, 3))
        sd.ellipse((x - r, y - r, x + r, y + r), fill=(255, 255, 255, rnd.randint(50, 170)))
    img.alpha_composite(snow)
    big = layer()
    bd = ImageDraw.Draw(big)
    for _ in range(14):
        x, y, r = rnd.randrange(W), rnd.randrange(H), rnd.randint(5, 10)
        bd.ellipse((x - r, y - r, x + r, y + r), fill=(255, 255, 255, 60))
    img.alpha_composite(big.filter(ImageFilter.GaussianBlur(3)))
    # віньєтка
    vig = Image.new("L", (W // 6, H // 6), 0)
    ImageDraw.Draw(vig).ellipse((-W // 14, -H // 14, W // 6 + W // 14, H // 6 + H // 14), fill=255)
    vig = vig.filter(ImageFilter.GaussianBlur(30)).resize((W, H), Image.Resampling.BILINEAR)
    dark = Image.new("RGBA", (W, H), (0, 0, 0, 120))
    dark.putalpha(ImageChops.invert(vig).point(lambda v: v * 120 // 255))
    img.alpha_composite(dark)
    buf = io.BytesIO()   # у кеші тримаємо JPEG, а не сирі пікселі (4 МБ на фон)
    img.convert("RGB").save(buf, "JPEG", quality=95, subsampling=0)
    return buf.getvalue()


def background(theme: int, seed: int = 1) -> Image.Image:
    return Image.open(io.BytesIO(_bg_cached(theme, seed))).convert("RGBA")


def frame(theme: int, title: str | None, sub: str, *, seed: int = 1, title_size=80, header=True):
    """Фон + шапка; повертає (img, draw, y початку контенту)."""
    img = background(theme, seed)
    d = ImageDraw.Draw(img)
    acc = THEMES[theme % len(THEMES)][2]
    if header:
        spaced(d, 72, 78, "DOTA 2 WRAPPED", font(24), GOLD, 6)
        spaced(d, W - 72, 78, str(WRAPPED_YEAR), font(24), GOLD, 4, "r")
    y = 150
    if title:
        f = font(title_size, "serif")
        for line in wrap(d, title, f, W - 144):
            d.text((72, y), line, font=f, fill=CREAM)
            y += int(title_size * 1.1)
        d.text((72, y + 8), clip(d, sub, font(28, "reg"), W - 144), font=font(28, "reg"), fill=mix(acc, WHITE, .35))
        y += 62
        d.line([(72, y), (W - 72, y)], fill=rgba(GOLD, 130) if False else mix(GOLD, (20, 20, 40), .45), width=2)
        y += 44
    d.text((72, H - 78), "Источник · OpenDota", font=font(22, "reg"), fill=DIM)
    d.text((W - 72, H - 78), BRAND, font=font(22), fill=mix(CREAM, DIM, .3), anchor="ra")
    return img, d, y


def to_jpg(img: Image.Image) -> bytes:
    """JPEG q90: фото-фони в PNG виходять по ~1 МБ і довго кодуються, а Discord однаково показує прев'ю."""
    buf = io.BytesIO()
    img.convert("RGB").save(buf, "JPEG", quality=90, subsampling=0)
    return buf.getvalue()


# ---------------------------------------------------------------- компоненти

def tile(img, d, box, value, label, acc, vsize=44):
    panel(img, box, 26, fill=rgba(acc, 40), outline=rgba(acc, 120))
    x0, y0, x1, y1 = box
    cx = (x0 + x1) / 2
    f = fit(d, value, "serif", vsize, x1 - x0 - 24)
    d.text((cx, y0 + (y1 - y0) * .42), value, font=f, fill=mix(LAV, WHITE, .3), anchor="mm")
    d.text((cx, y0 + (y1 - y0) * .78), label, font=font(21, "reg"), fill=DIM, anchor="mm")


def rows(img, d, y, items, acc, row_h=84, x0=72, x1=W - 72, val_color=CREAM):
    """Таблиця «ярлик ... значення» з тонкими лініями."""
    panel(img, (x0 - 24, y - 8, x1 + 24, y + row_h * len(items) + 8), 28, fill=(8, 6, 24, 110), outline=(255, 255, 255, 30))
    d = ImageDraw.Draw(img)
    for label, value in items:
        d.text((x0, y + row_h / 2), label, font=font(30, "reg"), fill=DIM, anchor="lm")
        d.text((x1, y + row_h / 2), value, font=fit(d, value, "bold", 34, x1 - x0 - 380), fill=val_color, anchor="rm")
        y += row_h
        d.line([(x0, y), (x1, y)], fill=rgba(WHITE, 40)[:3] and mix((255, 255, 255), (20, 20, 40), .85), width=1)
    return y


def circle_crop(im: Image.Image, size: int) -> Image.Image:
    im = im.convert("RGBA")
    s = min(im.size)
    im = im.crop(((im.width - s) // 2, (im.height - s) // 2, (im.width + s) // 2, (im.height + s) // 2))
    im = im.resize((size, size), Image.Resampling.LANCZOS)
    mask = Image.new("L", (size * 2, size * 2), 0)
    ImageDraw.Draw(mask).ellipse((0, 0, size * 2 - 1, size * 2 - 1), fill=255)
    mask = mask.resize((size, size), Image.Resampling.LANCZOS)
    out = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    out.paste(im, (0, 0), mask)
    return out


def initials_avatar(name: str, size: int, acc) -> Image.Image:
    im = Image.new("RGBA", (size, size), mix(acc, (20, 16, 40), .55) + (255,))
    d = ImageDraw.Draw(im)
    d.text((size / 2, size / 2), (name.strip()[:1] or "?").upper(), font=font(int(size * .5), "serif"),
           fill=CREAM, anchor="mm")
    return circle_crop(im, size)


@lru_cache(maxsize=1)
def _cards():
    try:
        from utils.cards.data import CARDS
        import re
        norm = lambda t: re.sub(r"[^a-z0-9]", "", t.lower())
        return {norm(c.name): c for c in CARDS.values()}
    except Exception:
        return {}


def hero_card(name: str):
    import re
    return _cards().get(re.sub(r"[^a-z0-9]", "", name.lower()))


def hero_portrait(name: str, size: int, acc) -> Image.Image:
    """Кругла картинка героя з арту карток (перший кадр GIF); якщо арту немає, ініціал."""
    card = hero_card(name)
    if card and os.path.isfile(card.art_path):
        try:
            with Image.open(card.art_path) as im:
                im.seek(0)
                return circle_crop(im.convert("RGBA"), size)
        except Exception:
            pass
    return initials_avatar(name, size, acc)


def ring(img, center, r, color, width=6):
    lay = Image.new("RGBA", img.size, (0, 0, 0, 0))
    cx, cy = center
    ImageDraw.Draw(lay).ellipse((cx - r, cy - r, cx + r, cy + r), outline=color, width=width)
    img.alpha_composite(lay)


def glow_text(img, xy, text, f, color, glow, anchor="mm", blur=14):
    lay = Image.new("RGBA", img.size, (0, 0, 0, 0))
    ImageDraw.Draw(lay).text(xy, text, font=f, fill=rgba(glow, 200), anchor=anchor)
    img.alpha_composite(lay.filter(ImageFilter.GaussianBlur(blur)))
    ImageDraw.Draw(img).text(xy, text, font=f, fill=color, anchor=anchor)


def bars(img, d, box, values, labels, acc, *, hi=None):
    """Стовпчики зі скругленою верхівкою, підписи зверху й знизу."""
    x0, y0, x1, y1 = box
    n = len(values)
    mx = max(max(values), 1)
    slot = (x1 - x0) / n
    bw = min(46, slot * .62)
    base = y1 - 34
    avail = base - y0 - 36
    for i, v in enumerate(values):
        cx = x0 + slot * (i + .5)
        h = max(4, v / mx * avail) if v else 0
        if v:
            top = base - h
            col_top = mix(acc, WHITE, .55 if i == hi else .3)
            col_bot = mix(acc, (30, 20, 70), .15 if i == hi else .35)
            bar = Image.new("RGBA", (int(bw), int(h)), (0, 0, 0, 0))
            bd = ImageDraw.Draw(bar)
            for yy in range(int(h)):
                bd.line([(0, yy), (bw, yy)], fill=mix(col_top, col_bot, yy / max(1, h)) + (255,))
            m = Image.new("L", bar.size, 0)
            ImageDraw.Draw(m).rounded_rectangle((0, 0, bar.width - 1, bar.height + 40), min(bw / 2, 22), fill=255)
            bar.putalpha(m)
            img.alpha_composite(bar, (int(cx - bw / 2), int(top)))
            d.text((cx, top - 14), str(v), font=font(20), fill=CREAM, anchor="mm")
        d.text((cx, base + 22), labels[i], font=font(18), fill=DIM, anchor="mm")


# ---------------------------------------------------------------- лавр і корона (обкладинка)

def _leaf(size=(96, 40), c1=(255, 236, 160), c2=(190, 130, 40)) -> Image.Image:
    w, h = size
    s = 3
    im = Image.new("RGBA", (w * s, h * s), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    pts = []
    for i in range(41):
        t = i / 40
        pts.append((t * w * s, h * s / 2 - math.sin(t * math.pi) * h * s / 2 * (1 - .25 * t)))
    for i in range(40, -1, -1):
        t = i / 40
        pts.append((t * w * s, h * s / 2 + math.sin(t * math.pi) * h * s / 2 * (1 - .25 * t)))
    mask = Image.new("L", im.size, 0)
    ImageDraw.Draw(mask).polygon(pts, fill=255)
    grad = Image.new("RGBA", im.size)
    gd = ImageDraw.Draw(grad)
    for x in range(im.width):
        gd.line([(x, 0), (x, im.height)], fill=mix(c2, c1, x / im.width) + (255,))
    im.paste(grad, (0, 0), mask)
    d.line([(4, h * s / 2), (w * s * .92, h * s / 2)], fill=(255, 250, 220, 150), width=4)
    return im.resize((w, h), Image.Resampling.LANCZOS)


def laurel_and_crown(img, center, r, acc=GOLD):
    cx, cy = center
    leaf = _leaf()
    for side in (-1, 1):
        for i in range(11):
            t = i / 10
            ang = math.radians(100 + 150 * t)            # від низу вгору по дузі
            ang = math.pi - ang if side == 1 else ang
            R = r + 44 - 8 * t
            x, y = cx + R * math.cos(ang), cy + R * math.sin(ang)
            heading = math.degrees(ang) + (90 if side == -1 else -90)
            sc = 1 - .25 * abs(t - .35)
            lf = leaf.resize((int(leaf.width * sc), int(leaf.height * sc)), Image.Resampling.LANCZOS)
            for tilt in (-24, 24):                      # по два листки на гілці: назовні й всередину
                rot = lf.rotate(-(heading + tilt) + (180 if side == 1 else 0), expand=True, resample=Image.Resampling.BICUBIC)
                img.alpha_composite(rot, (int(x - rot.width / 2), int(y - rot.height / 2)))
    d = ImageDraw.Draw(img)
    top = cy - r - 62
    crown = [(cx - 62, top + 52), (cx - 70, top + 2), (cx - 33, top + 28), (cx, top - 12), (cx + 33, top + 28),
             (cx + 70, top + 2), (cx + 62, top + 52)]
    d.polygon(crown, fill=mix(acc, (160, 100, 20), .25))
    d.line(crown + [crown[0]], fill=(255, 245, 200), width=3, joint="curve")
    for px, py in ((cx - 70, top + 2), (cx, top - 12), (cx + 70, top + 2)):
        d.ellipse((px - 8, py - 8, px + 8, py + 8), fill=(255, 245, 200))
    d.rectangle((cx - 62, top + 52, cx + 62, top + 64), fill=mix(acc, (120, 70, 10), .3))


# ---------------------------------------------------------------- слайди

def s_cover(data, name, avatar):
    img, d, _ = frame(0, None, "", seed=1)
    acc = THEMES[0][2]
    cx, cy, r = W // 2, 400, 150
    av = circle_crop(avatar, 2 * r) if avatar else initials_avatar(name, 2 * r, acc)
    glow = Image.new("RGBA", img.size, (0, 0, 0, 0))
    ImageDraw.Draw(glow).ellipse((cx - r - 40, cy - r - 40, cx + r + 40, cy + r + 40), fill=rgba(GOLD, 90))
    img.alpha_composite(glow.filter(ImageFilter.GaussianBlur(40)))
    img.alpha_composite(av, (cx - r, cy - r))
    ring(img, (cx, cy), r + 4, rgba(GOLD, 255), 8)
    laurel_and_crown(img, (cx, cy), r + 4)
    d = ImageDraw.Draw(img)
    d.text((cx, 690), "Итоги года", font=font(74, "serif"), fill=CREAM, anchor="mm")
    d.text((cx, 748), clip(d, name, font(30, "reg"), 800), font=font(30, "reg"), fill=mix(acc, WHITE, .4), anchor="mm")
    glow_text(img, (cx, 880), C.fmt_int(data["total"]), font(176, "serif"), mix(LAV, WHITE, .35), acc)
    d = ImageDraw.Draw(img)
    d.text((cx, 996), C.plural(data["total"], "матч за год", "матча за год", "матчей за год"), font=font(34),
           fill=CREAM, anchor="mm")
    tw_, gap, y0 = 292, 24, 1040
    x = (W - (3 * tw_ + 2 * gap)) // 2
    for val, lab in ((C.fmt_total_time(data["total_sec"]), "время в матчах"), (C.fmt_pct(data["winrate"]), "винрейт"),
                     (str(data["best_streak"]), "лучшая серия побед")):
        tile(img, d, (x, y0, x + tw_, y0 + 150), val, lab, acc)
        x += tw_ + gap
    d.text((cx, 1222), f"{data['wins']} побед · {data['losses']} поражений", font=font(28, "reg"), fill=DIM, anchor="mm")
    return img


def s_first(data, name, avatar):
    img, d, y = frame(1, "С чего всё началось", name, seed=2)
    acc = THEMES[1][2]
    fw = data.get("first_win")
    if not fw:
        d.text((W // 2, 600), "Побед в этом году пока нет.", font=font(40, "serif"), fill=CREAM, anchor="mm")
        d.text((W // 2, 670), "Но всё ещё впереди!", font=font(30, "reg"), fill=DIM, anchor="mm")
        return img
    cx = W // 2
    portrait = hero_portrait(fw["hero"], 260, acc)
    img.alpha_composite(portrait, (cx - 130, y + 10))
    ring(img, (cx, y + 140), 134, rgba(acc, 255), 7)
    d = ImageDraw.Draw(img)
    glow_text(img, (cx, y + 350), C.fmt_date(fw["date"]), font(92, "serif"), CREAM, acc)
    d = ImageDraw.Draw(img)
    d.text((cx, y + 430), fw["hero"], font=fit(d, fw["hero"], "bold", 48, 900), fill=GOLD, anchor="mm")
    d.text((cx, y + 486), "Первая победа года", font=font(30, "reg"), fill=DIM, anchor="mm")
    ty, gap, w3 = y + 540, 22, 292
    x = (W - (3 * w3 + 2 * gap)) // 2
    for val, lab in ((fw["k"], "убийств"), (fw["d"], "смертей"), (fw["a"], "помощи")):
        tile(img, d, (x, ty, x + w3, ty + 140), str(val), lab, acc, 56)
        x += w3 + gap
    d.text((cx, ty + 196), f"Матч #{fw['match_id']}", font=font(30), fill=CREAM, anchor="mm")
    fm = data.get("first_match")
    if fm and not fm["win"]:
        d.text((cx, ty + 244), f"А самый первый матч года ({C.fmt_date(fm['date'])}) закончился поражением.",
               font=font(22, "reg"), fill=DIM, anchor="mm")
    return img


def s_time(data, name, avatar):
    img, d, y = frame(2, "Сколько времени ушло на катки", name, seed=3, title_size=70)
    acc = THEMES[2][2]
    panel(img, (72, y, W - 72, y + 250), 34, fill=rgba(acc, 46), outline=rgba(acc, 120))
    d = ImageDraw.Draw(img)
    glow_text(img, (W // 2, y + 105), C.fmt_total_time(data["total_sec"]), fit(d, C.fmt_total_time(data["total_sec"]), "serif", 118, 880), mix(LAV, WHITE, .3), acc)
    d = ImageDraw.Draw(img)
    d.text((W // 2, y + 205), "чистого времени в матчах", font=font(26, "reg"), fill=DIM, anchor="mm")
    sessions = data["total_sec"] // 900
    y2 = y + 290
    text = (f"За это время можно было провести {C.fmt_int(sessions)} "
            f"{C.plural(sessions, 'сеанс', 'сеанса', 'сеансов')} медитации. Возможно, даже перестал бы тильтовать.")
    f = font(31)
    for line in wrap(d, text, f, W - 144):
        d.text((72, y2), line, font=f, fill=mix(LAV, WHITE, .2))
        y2 += 46
    peak = max(range(24), key=lambda h: data["hours"][h])
    y2 += 30
    rows(img, d, y2, [
        ("Полных суток", str(data["total_sec"] // 86400)),
        ("Средняя катка", C.fmt_duration(data["avg_sec"])),
        ("Дней с матчами", str(data["days_played"])),
        ("Пик времени", f"{peak:02d}:00"),
    ], acc)
    return img


def s_stats(data, name, avatar):
    img, d, y = frame(3, "Что было в катках", name, seed=4)
    acc = THEMES[3][2]
    w3, gap = 292, 22
    x = (W - (3 * w3 + 2 * gap)) // 2
    for val, lab in ((str(data["wins"]), "побед"), (str(data["losses"]), "поражений"), (f"{data['kda']:.2f}".replace(".", ","), "KDA")):
        tile(img, d, (x, y, x + w3, y + 140), val, lab, acc, 58)
        x += w3 + gap
    items = [("Убийства", C.fmt_int(data["kills"])), ("Смерти", C.fmt_int(data["deaths"])),
             ("Помощь", C.fmt_int(data["assists"])), ("Урон по героям за матч", C.fmt_int(data["avg_damage"])),
             ("Урон по строениям", C.fmt_int(data["tower_damage"])), ("Исцеление", C.fmt_int(data["healing"])),
             ("Добито крипов", C.fmt_int(data["last_hits"])), ("Денаи", C.fmt_int(data["denies"])),
             ("GPM / XPM", f"{C.fmt_int(data['avg_gpm'])} / {C.fmt_int(data['avg_xpm'])}")]
    rows(img, d, y + 170, items, acc, row_h=76)
    return img


def s_quiz(data, name, avatar):
    img, d, y = frame(4, "Твои герои года", name, seed=5)
    acc = THEMES[4][2]
    cx = W // 2
    d.text((cx, y + 10), "Кого ты пикал чаще всего?", font=font(40, "serif"), fill=CREAM, anchor="ma")
    panel(img, (72, y + 110, W - 72, y + 620), 36, fill=rgba(acc, 34), outline=rgba(acc, 110))
    glow_text(img, (cx, y + 330), "?", font(300, "serif"), mix(CREAM, acc, .2), acc, blur=22)
    d = ImageDraw.Draw(img)
    d.text((cx, y + 540), "Выбери ответ кнопками под картинкой", font=font(28, "reg"), fill=DIM, anchor="mm")
    return img


def s_heroes(data, name, avatar):
    img, d, y = frame(4, "Твои герои года", name, seed=5)
    acc = THEMES[4][2]
    for i, h in enumerate(data["heroes_top"][:5]):
        top = y + i * 148
        panel(img, (72, top, W - 72, top + 132), 28, fill=rgba(acc, 34 if i else 60), outline=rgba(acc, 110 if i else 190))
        img.alpha_composite(hero_portrait(h["hero"], 100, acc), (96, top + 16))
        d = ImageDraw.Draw(img)
        d.text((222, top + 40), f"{i + 1}. {h['hero']}", font=fit(d, h["hero"], "bold", 36, 560), fill=GOLD if i == 0 else CREAM, anchor="lm")
        card = hero_card(h["hero"])
        sub = f"{h['games']} {C.plural(h['games'], 'игра', 'игры', 'игр')} · {C.fmt_pct(h['share'])} от всех · KDA {h['kda']:.2f}".replace(".", ",", 1) if False else \
            f"{h['games']} {C.plural(h['games'], 'игра', 'игры', 'игр')} · {C.fmt_pct(h['share'])} · KDA {str(h['kda']).replace('.', ',')} · {C.fmt_total_time(h['sec'])}"
        d.text((222, top + 90), sub, font=font(22, "reg"), fill=DIM, anchor="lm")
        wr = h["winrate"]
        d.text((W - 100, top + 46), C.fmt_pct(wr), font=font(40, "serif"),
               fill=(130, 230, 160) if wr >= 50 else (255, 150, 150), anchor="rm")
        d.text((W - 100, top + 92), "винрейт", font=font(20, "reg"), fill=DIM, anchor="rm")
    d.text((72, y + 5 * 148 + 20), f"Всего за год ты сыграл на {data['unique_heroes']} "
           f"{C.plural(data['unique_heroes'], 'герое', 'героях', 'героях')}.", font=font(26, "reg"), fill=DIM)
    return img


def s_main_months(data, name, avatar):
    hero = data["heroes_top"][0]["hero"]
    img, d, y = frame(0, "Как менялся твой мейн", name, seed=6)
    acc = THEMES[0][2]
    d.text((72, y - 12), f"{hero} шёл с тобой весь год", font=font(30), fill=mix(acc, WHITE, .4))
    panel(img, (72, y + 50, W - 72, y + 720), 34, fill=(255, 255, 255, 18))
    vals = data["main_months"]
    bars(img, ImageDraw.Draw(img), (96, y + 80, W - 96, y + 700), vals, MONTHS_SHORT, acc, hi=vals.index(max(vals)))
    d = ImageDraw.Draw(img)
    best = vals.index(max(vals))
    d.text((72, y + 760), f"Пик: {MONTHS_NOM[best]}, {max(vals)} {C.plural(max(vals), 'матч', 'матча', 'матчей')} на этом герое.",
           font=font(28, "reg"), fill=CREAM)
    return img


MONTHS_SHORT = ["ЯНВ", "ФЕВ", "МАР", "АПР", "МАЙ", "ИЮН", "ИЮЛ", "АВГ", "СЕН", "ОКТ", "НОЯ", "ДЕК"]
MONTHS_NOM = ["январь", "февраль", "март", "апрель", "май", "июнь", "июль", "август", "сентябрь", "октябрь", "ноябрь", "декабрь"]


def s_rhythm(data, name, avatar):
    img, d, y = frame(5, "Ритм твоего года", name, seed=7)
    acc = THEMES[5][2]
    panel(img, (72, y, W - 72, y + 470), 34, fill=(255, 255, 255, 18))
    vals = [m["games"] for m in data["months"]]
    bars(img, d, (96, y + 24, W - 96, y + 450), vals, MONTHS_SHORT, acc, hi=vals.index(max(vals)))
    d = ImageDraw.Draw(img)
    w2, gap, ty = 466, 24, y + 500
    tile(img, d, (72, ty, 72 + w2, ty + 130), C.fmt_date(data["busiest_day"]), f"самый активный день · {data['busiest_n']} матчей", acc, 44)
    tile(img, d, (72 + w2 + gap, ty, W - 72, ty + 130), MONTHS_NOM[vals.index(max(vals))].capitalize(), "самый активный месяц", acc, 44)
    tile(img, d, (72, ty + 154, 72 + w2, ty + 284), str(data["best_streak"]), "лучшая серия побед", acc, 56)
    tile(img, d, (72 + w2 + gap, ty + 154, W - 72, ty + 284), str(data["worst_streak"]), "самая длинная серия поражений", acc, 56)
    return img


def s_modes(data, name, avatar):
    img, d, y = frame(1, "Режимы и стороны", name, seed=8)
    acc = THEMES[1][2]
    d.text((72, y), "Чаще всего играл", font=font(24, "reg"), fill=DIM)
    d.text((72, y + 34), data["mode"]["name"], font=font(54, "serif"), fill=CREAM)
    d.text((72, y + 104), f"{data['mode']['games']} матчей", font=font(24, "reg"), fill=DIM)
    y2 = y + 160
    if data.get("lane"):
        d.line([(72, y2), (W - 72, y2)], fill=mix((255, 255, 255), (20, 20, 40), .85), width=1)
        d.text((72, y2 + 24), "Где играл чаще всего", font=font(24, "reg"), fill=DIM)
        d.text((72, y2 + 58), data["lane"]["name"], font=font(54, "serif"), fill=CREAM)
        d.text((72, y2 + 128), f"{data['lane']['games']} матчей · по данным линии", font=font(24, "reg"), fill=DIM)
        y2 += 215
    sd = data["sides"]
    w2 = 466
    for i, (lab, g, w) in enumerate((("Radiant", sd["radiant"], sd["radiant_wins"]), ("Dire", sd["dire"], sd["dire_wins"]))):
        x0 = 72 + i * (w2 + 24)
        col = (130, 230, 160) if i == 0 else (255, 140, 140)
        panel(img, (x0, y2 + 10, x0 + w2, y2 + 190), 28, fill=rgba(col, 28), outline=rgba(col, 120))
        d = ImageDraw.Draw(img)
        d.text((x0 + w2 / 2, y2 + 62), lab, font=font(44, "serif"), fill=col, anchor="mm")
        d.text((x0 + w2 / 2, y2 + 118), f"{g} матчей", font=font(26), fill=CREAM, anchor="mm")
        d.text((x0 + w2 / 2, y2 + 158), f"{C.fmt_pct(100 * w / g) if g else '–'} побед", font=font(22, "reg"), fill=DIM, anchor="mm")
    y3 = y2 + 230
    d.text((72, y3), "Когда ты играл (по часам)", font=font(24, "reg"), fill=DIM)
    hrs = data["hours"]
    mx = max(hrs) or 1
    bw = (W - 144) / 24
    base = y3 + 190
    peak = hrs.index(mx)
    for h, v in enumerate(hrs):
        hh = max(3, 140 * v / mx) if v else 0
        col = mix(acc, WHITE, .5) if h == peak else mix(acc, (30, 20, 70), .3)
        if v:
            d.rounded_rectangle((72 + h * bw + 3, base - hh, 72 + (h + 1) * bw - 3, base), 5, fill=col)
        if h % 3 == 0:
            d.text((72 + h * bw + bw / 2, base + 20), f"{h:02d}", font=font(17), fill=DIM, anchor="mm")
    return img


def s_friends(data, name, avatar):
    img, d, y = frame(3, "Любимые друзья", name, seed=9)
    acc = THEMES[3][2]
    peers = data.get("peers") or []
    for i, p in enumerate(peers[:5]):
        top = y + i * 148
        panel(img, (72, top, W - 72, top + 128), 28, fill=rgba(acc, 34), outline=rgba(acc, 110))
        img.alpha_composite(initials_avatar(p["name"], 92, acc), (98, top + 18))
        d = ImageDraw.Draw(img)
        d.text((220, top + 44), clip(d, p["name"], font(36), 560), font=font(36), fill=GOLD if i == 0 else CREAM, anchor="lm")
        d.text((220, top + 92), f"{p['games']} {C.plural(p['games'], 'матч', 'матча', 'матчей')} вместе", font=font(24, "reg"), fill=DIM, anchor="lm")
        wr = 100 * p["wins"] / max(1, p["games"])
        d.text((W - 100, top + 50), C.fmt_pct(wr), font=font(40, "serif"), fill=(130, 230, 160) if wr >= 50 else (255, 150, 150), anchor="rm")
        d.text((W - 100, top + 94), "винрейт в паре", font=font(20, "reg"), fill=DIM, anchor="rm")
    d.text((72, y + len(peers[:5]) * 148 + 14), "Считаем игроков, с которыми было хотя бы 3 общих матча.", font=font(22, "reg"), fill=DIM)
    return img


def achievements(data) -> list[tuple[str, str, str, int | None, tuple]]:
    """(заголовок, подпись, значок, матч, цвет). Порядок как в слайдах."""
    n = lambda x: C.fmt_int(x)
    out = []
    ba = data.get("best_assists")
    if ba:
        out.append(("Командный Санта", f"{ba['assists']} помощи в одном матче · {ba['hero']}", "♥", ba["match_id"], (255, 120, 150)))
    out += [
        ("Криповый бухгалтер", f"{n(data['last_hits'])} ластхитов за год", "✦", None, (255, 210, 110)),
        ("Денаи по расписанию", f"{n(data['denies'])} денаев за год", "⚔", None, (150, 190, 255)),
        ("Снос по графику", f"{n(data['tower_damage'])} урона по строениям за год", "⚑", None, (255, 140, 170)),
        ("Аптечка на ногах", f"{n(data['healing'])} исцеления за год", "✚", None, (120, 230, 190)),
        ("Очередь в рейтинг", f"{n(data['ranked'])} рейтинговых матчей", "★", None, (190, 160, 255)),
        ("Пати на связи", f"{n(data['party'])} матчей в пати", "☽", None, (120, 220, 220)),
        ("Соло по привычке", f"{n(data['solo'])} матчей без пати", "♟", None, (150, 200, 255)),
        ("Блинк на готове", f"Blink Dagger в финальном инвентаре · {n(data['blink'])} матчей", "⚡", None, (130, 220, 255)),
        ("Король в БКБ", f"Black King Bar в финальном инвентаре · {n(data['bkb'])} матчей", "♛", None, (255, 205, 100)),
        ("Печать Аганима", f"Aghanim's Scepter в финальном инвентаре · {n(data['aghs'])} матчей", "❄", None, (150, 190, 255)),
        ("Словил винстрик", f"{data['best_streak']} {C.plural(data['best_streak'], 'победа', 'победы', 'побед')} подряд", "☄", None, (255, 170, 90)),
        ("Ускорение рутины", f"{n(data['turbo'])} матчей в Turbo", "⚙", None, (130, 220, 255)),
        ("Пик без раздумий", f"{data['heroes_top'][0]['hero']} · {data['heroes_top'][0]['games']} матчей", "✓", None, (200, 160, 255)),
        ("Одна последняя", f"{data['busiest_n']} матчей за один день", "☕", None, (255, 150, 170)),
        ("Неделя у Древних", f"{C.fmt_total_time(data['total_sec'])} в матчах", "☀", None, (255, 210, 120)),
        ("Ночная смена", f"{n(data['night'])} матчей после полуночи", "✶" if False else "☽", None, (170, 150, 255)),
    ]
    g = data.get("best_gpm")
    if g:
        out.append(("Карманный алхимик", f"{n(g['gpm'])} GPM · {g['hero']}", "✦", g["match_id"], (255, 215, 100)))
    lg = data.get("longest")
    if lg:
        out.append(("До последнего трона", f"{C.fmt_duration(lg['duration'])} · {lg['hero']}", "☠", lg["match_id"], (190, 170, 255)))
    sh = data.get("shortest")
    if sh:
        out.append(("Трон до лейта", f"{C.fmt_duration(sh['duration'])} · {sh['hero']}", "★", sh["match_id"], (255, 150, 170)))
    return out


def s_achievements(data, name, avatar, part: int, per=10):
    items = achievements(data)
    chunk = items[part * per:(part + 1) * per]
    pages = math.ceil(len(items) / per)
    img, d, y = frame(2, "История достижений", f"{name} · {part + 1}/{pages}", seed=10 + part, title_size=70)
    acc = THEMES[2][2]
    row_h, gap = 82, 9
    for i, (title, text, icon, match, col) in enumerate(chunk):
        top = y - 18 + i * (row_h + gap)
        panel(img, (60, top, W - 60, top + row_h), 24, fill=rgba(acc, 30), outline=rgba(acc, 100))
        panel(img, (76, top + 9, 140, top + 73), 18, fill=(10, 8, 30, 170), outline=rgba(col, 110))
        d = ImageDraw.Draw(img)
        d.text((108, top + 41), icon, font=font(34), fill=col, anchor="mm")
        right = 150 if not match else 330
        d.text((160, top + 27), title, font=font(29), fill=CREAM, anchor="lm")
        d.text((160, top + 59), clip(d, text, font(21, "reg"), W - 60 - 160 - (200 if match else 24)), font=font(21, "reg"), fill=DIM, anchor="lm")
        if match:
            d.text((W - 84, top + 41), f"#{match}", font=font(21), fill=mix(acc, WHITE, .5), anchor="rm")
    return img


def s_words(data, name, avatar):
    img, d, y = frame(5, "Слова года", name, seed=12)
    acc = THEMES[5][2]
    words = data["words"]
    cx, cy, R = W // 2, y + 400, 440
    cy = min(cy, H - R - 130)
    lay = layer()
    ImageDraw.Draw(lay).ellipse((cx - R, cy - R, cx + R, cy + R), fill=(18, 12, 44, 200), outline=(255, 255, 255, 40), width=2)
    img.alpha_composite(lay)
    d = ImageDraw.Draw(img)
    palette = [(120, 225, 255), (255, 210, 110), (255, 120, 150), (190, 150, 255), (140, 235, 130), (255, 165, 90)]
    mx, mn = words[0][1], words[-1][1]
    placed: list[tuple[float, float, float, float]] = []
    rnd = random.Random(5)
    for idx, (word, cnt) in enumerate(words[:40]):
        k = (cnt - mn) / max(1, mx - mn)
        size = int(26 + 92 * math.sqrt(k))
        f = font(size)
        bbox = d.textbbox((0, 0), word, font=f)
        w_, h_ = bbox[2] - bbox[0], bbox[3] - bbox[1]
        ang, rad = rnd.random() * 6.28, 0.0
        ok = False
        for _ in range(900):
            x = cx + rad * math.cos(ang) * 1.0 - w_ / 2
            y_ = cy + rad * math.sin(ang) * .82 - h_ / 2
            box = (x - 8, y_ - 6, x + w_ + 8, y_ + h_ + 10)
            corners = [(box[0], box[1]), (box[2], box[1]), (box[0], box[3]), (box[2], box[3])]
            inside = all((px - cx) ** 2 + (py - cy) ** 2 <= (R - 14) ** 2 for px, py in corners)
            if inside and not any(not (box[2] < p[0] or box[0] > p[2] or box[3] < p[1] or box[1] > p[3]) for p in placed):
                placed.append(box)
                d.text((x - bbox[0], y_ - bbox[1]), word, font=f, fill=palette[idx % len(palette)])
                ok = True
                break
            ang += .35
            rad += .9
        if not ok and size < 40:
            continue
    top = words[0]
    d.text((W // 2, cy + R + 52), f"Главное слово года: «{top[0]}» · {top[1]} раз", font=font(26), fill=CREAM, anchor="mm")
    return img


def s_archetype(data, name, avatar):
    img, d, y = frame(4, "Твой игровой архетип", name, seed=13)
    acc = THEMES[4][2]
    arch, ver = C.archetype(data), C.verdict(data)
    cx = W // 2
    panel(img, (72, y + 10, W - 72, y + 250), 36, fill=rgba(acc, 46), outline=rgba(acc, 140))
    d = ImageDraw.Draw(img)
    f = fit(d, arch["title"], "serif", 78, W - 200)
    glow_text(img, (cx, y + 100), arch["title"], f, mix(LAV, WHITE, .35), acc)
    d = ImageDraw.Draw(img)
    for i, line in enumerate(wrap(d, arch["text"], font(26, "reg"), W - 220)[:2]):
        d.text((cx, y + 180 + i * 36), line, font=font(26, "reg"), fill=mix(CREAM, DIM, .2), anchor="mm")
    chips = [f"GPM · {data['avg_gpm']}", f"KDA · {str(data['kda']).replace('.', ',')}", f"Героев · {data['unique_heroes']}"]
    x = 0
    widths = [tw(d, c, font(26)) + 48 for c in chips]
    x = (W - sum(widths) - 20 * (len(chips) - 1)) / 2
    for c, w_ in zip(chips, widths):
        panel(img, (x, y + 290, x + w_, y + 344), 27, fill=(255, 255, 255, 22))
        d = ImageDraw.Draw(img)
        d.text((x + w_ / 2, y + 317), c, font=font(26), fill=CREAM, anchor="mm")
        x += w_ + 20
    y2 = y + 420
    d.text((72, y2), "Статус отношений с Дотой", font=font(34, "serif"), fill=GOLD)
    panel(img, (72, y2 + 62, W - 72, y2 + 330), 32, fill=(255, 255, 255, 18))
    d = ImageDraw.Draw(img)
    d.text((100, y2 + 112), ver["title"], font=fit(d, ver["title"], "serif", 54, W - 200), fill=CREAM, anchor="lm")
    for i, line in enumerate(wrap(d, ver["text"], font(27, "reg"), W - 200)[:5]):
        d.text((100, y2 + 168 + i * 38), line, font=font(27, "reg"), fill=mix(CREAM, DIM, .25))
    d.text((cx, H - 130), "С Новым годом, и пусть в 2027 будет больше побед!", font=font(26), fill=mix(acc, WHITE, .5), anchor="mm")
    return img


# ---------------------------------------------------------------- збірка

def build_slides(data: dict, name: str, avatar_bytes: bytes | None = None) -> list[Slide]:
    avatar = None
    if avatar_bytes:
        try:
            avatar = Image.open(io.BytesIO(avatar_bytes)).convert("RGBA")
        except Exception:
            avatar = None
    plan: list[tuple[str, str, object]] = [
        ("cover", "Итоги года", s_cover),
        ("first", "С чего всё началось", s_first),
        ("time", "Время в матчах", s_time),
        ("stats", "Что было в катках", s_stats),
        ("quiz", "Кого ты пикал чаще всего?", s_quiz),
        ("heroes", "Твои герои года", s_heroes),
        ("main", "Как менялся твой мейн", s_main_months),
        ("rhythm", "Ритм года", s_rhythm),
        ("modes", "Режимы и стороны", s_modes),
    ]
    if data.get("peers"):
        plan.append(("friends", "Любимые друзья", s_friends))
    n_ach = math.ceil(len(achievements(data)) / 10)
    for p in range(n_ach):
        plan.append((f"ach{p}", f"Достижения {p + 1}/{n_ach}", lambda dd, nn, av, p=p: s_achievements(dd, nn, av, p)))
    if data.get("words"):
        plan.append(("words", "Слова года", s_words))
    plan.append(("arch", "Твой архетип", s_archetype))
    captions = {"time": "", "quiz": "Кого ты пикал чаще всего? Выбери кнопкой."}
    return [Slide(k, t, to_jpg(fn(data, name, avatar)), captions.get(k, "")) for k, t, fn in plan]
