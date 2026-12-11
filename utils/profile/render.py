"""Малювання картинки профілю (Pillow) у стилі карток: темне тіло, червоні акценти, рамка."""
import io
import os
from functools import lru_cache

from PIL import Image, ImageDraw, ImageFont

from utils.config import PROFILE_FONT_DIR
from .achievements import ACHIEVEMENTS, earned_keys
from .model import ProfileData

W, H = 1000, 760
RED = (220, 38, 38)
GOLD = (255, 196, 64)
TEXT, DIM = (240, 240, 245), (150, 152, 165)
TILE = (36, 36, 44)

_FALLBACKS = {"bold": ("DejaVuSans-Bold.ttf", "arialbd.ttf", "LiberationSans-Bold.ttf"),
              "regular": ("DejaVuSans.ttf", "arial.ttf", "LiberationSans-Regular.ttf")}


@lru_cache(maxsize=32)
def _font(size: int, bold: bool = False) -> ImageFont.ImageFont:
    kind = "bold" if bold else "regular"
    bundled = os.path.join(PROFILE_FONT_DIR, _FALLBACKS[kind][0])
    for name in (bundled, *_FALLBACKS[kind][1:]):
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            continue
    return ImageFont.load_default(size)   # крайній випадок: без кирилиці, але бот не впаде


def _mix(c1: tuple, c2: tuple, r: float) -> tuple:
    return tuple(int(a * (1 - r) + b * r) for a, b in zip(c1, c2))


def _fit(draw, text: str, size: int, max_w: int, bold: bool = False) -> ImageFont.ImageFont:
    """Шрифт, який зменшується, поки текст не влізе; якщо і мінімум не влізає, скорочуємо в _clip."""
    while size > 11 and draw.textlength(text, font=_font(size, bold)) > max_w:
        size -= 1
    return _font(size, bold)


def _clip(draw, text: str, font, max_w: int) -> str:
    if draw.textlength(text, font=font) <= max_w:
        return text
    while text and draw.textlength(text + "…", font=font) > max_w:
        text = text[:-1]
    return text + "…"


def _vgradient(size, top, bottom) -> Image.Image:
    w, h = size
    img = Image.new("RGB", size)
    d = ImageDraw.Draw(img)
    for y in range(h):
        d.line([(0, y), (w, y)], fill=_mix(top, bottom, y / max(1, h - 1)))
    return img


def _coin(draw, cx: int, cy: int, r: int) -> None:
    draw.ellipse((cx - r, cy - r, cx + r, cy + r), fill=GOLD, outline=(176, 128, 20), width=2)
    draw.ellipse((cx - r + 5, cy - r + 5, cx + r - 5, cy + r - 5), outline=(176, 128, 20), width=2)


def _tile(draw, box, label: str) -> None:
    draw.rounded_rectangle(box, radius=14, fill=TILE, outline=(58, 58, 70), width=1)
    draw.text((box[0] + 18, box[1] + 16), label.upper(), font=_font(13, True), fill=DIM)


def _avatar(avatar: bytes | None, name: str, size: int) -> Image.Image:
    img = None
    if avatar:
        try:
            img = Image.open(io.BytesIO(avatar)).convert("RGBA").resize((size, size), Image.Resampling.LANCZOS)
        except OSError:
            img = None
    if img is None:   # заглушка: коло з першою літерою
        h = sum(map(ord, name)) % 360
        import colorsys
        base = tuple(int(c * 255) for c in colorsys.hsv_to_rgb(h / 360, 0.5, 0.55))
        img = Image.new("RGBA", (size, size), base + (255,))
        ImageDraw.Draw(img).text((size // 2, size // 2), (name[:1] or "?").upper(), font=_font(size // 2, True),
                                 fill=TEXT, anchor="mm")
    mask = Image.new("L", (size, size), 0)
    ImageDraw.Draw(mask).ellipse((0, 0, size - 1, size - 1), fill=255)
    img.putalpha(mask)
    return img


def render_profile(data: ProfileData, avatar: bytes | None = None) -> io.BytesIO:
    img = _vgradient((W, H), (30, 30, 37), (16, 16, 20)).convert("RGBA")
    d = ImageDraw.Draw(img)
    d.rectangle((0, 0, W, 6), fill=RED)

    # ---- шапка: аватар, імʼя, ранг Dota, рівень ----
    ring = Image.new("RGBA", (146, 146), (0, 0, 0, 0))
    ImageDraw.Draw(ring).ellipse((0, 0, 145, 145), fill=RED)
    img.alpha_composite(ring, (34, 34))
    img.alpha_composite(_avatar(avatar, data.name, 134), (40, 40))

    name_font = _fit(d, data.name, 46, 560, True)
    d.text((210, 44), _clip(d, data.name, name_font, 560), font=name_font, fill=TEXT)

    if data.rank_image and os.path.isfile(data.rank_image):
        try:
            with Image.open(data.rank_image) as r:
                badge = r.convert("RGBA")
            badge.thumbnail((44, 44), Image.Resampling.LANCZOS)
            img.alpha_composite(badge, (210, 104))
        except OSError:
            pass
    rank_text = f"Dota 2: {data.rank_name}" if data.rank_name else "Ранг Dota не указан"
    has_badge = bool(data.rank_image and os.path.isfile(data.rank_image))
    d.text((262 if has_badge else 210, 126), rank_text, font=_font(21, True), fill=TEXT if data.rank_name else DIM, anchor="lm")

    # рівень справа
    d.rounded_rectangle((770, 44, 960, 120), radius=16, fill=(50, 22, 26), outline=RED, width=2)
    d.text((865, 66), "УРОВЕНЬ", font=_font(13, True), fill=(240, 150, 150), anchor="mm")
    d.text((865, 96), str(data.level), font=_font(36, True), fill=TEXT, anchor="mm")

    # XP-бар
    bx0, bx1, by = 210, 960, 160
    need = max(1, data.xp_need)
    ratio = min(max(data.xp / need, 0.0), 1.0)
    d.rounded_rectangle((bx0, by, bx1, by + 16), radius=8, fill=(44, 44, 54))
    if ratio > 0:
        d.rounded_rectangle((bx0, by, bx0 + max(16, int((bx1 - bx0) * ratio)), by + 16), radius=8, fill=RED)
    d.text((bx1, by + 36), f"{data.xp:,} / {need:,} XP до следующего уровня".replace(",", " "),
           font=_font(14), fill=DIM, anchor="rm")

    # ---- плитки статистики ----
    tw, gap, ty = 215, 20, 224
    tiles_y = (ty, ty + 120)

    def box(i):
        x = 40 + i * (tw + gap)
        return (x, tiles_y[0], x + tw, tiles_y[1])

    b = box(0); _tile(d, b, "Баланс")
    _coin(d, b[0] + 34, b[1] + 62, 14)
    bal = f"{data.balance:,}".replace(",", " ")
    d.text((b[0] + 58, b[1] + 62), bal, font=_fit(d, bal, 30, tw - 76, True), fill=TEXT, anchor="lm")
    d.text((b[0] + 18, b[1] + 98), "монет на счету", font=_font(13), fill=DIM, anchor="lm")

    b = box(1); _tile(d, b, "Серия карточек")
    d.text((b[0] + 18, b[1] + 62), f"{data.daily_streak}", font=_font(34, True), fill=TEXT, anchor="lm")
    d.text((b[0] + 18 + d.textlength(str(data.daily_streak), font=_font(34, True)) + 10, b[1] + 70),
           "дн. подряд", font=_font(15), fill=DIM, anchor="lm")
    d.text((b[0] + 18, b[1] + 98), "ежедневная карточка", font=_font(13), fill=DIM, anchor="lm")

    b = box(2); _tile(d, b, "Дуэли")
    d.text((b[0] + 18, b[1] + 62), f"{data.duel_wins}", font=_font(34, True), fill=(110, 220, 140), anchor="lm")
    x = b[0] + 18 + d.textlength(str(data.duel_wins), font=_font(34, True))
    d.text((x, b[1] + 62), f" / {data.duel_losses}", font=_font(34, True), fill=(240, 110, 110), anchor="lm")
    games = data.duel_wins + data.duel_losses
    sub = (f"{round(100 * data.duel_wins / games)}% побед" if games else "боёв пока нет")
    if data.duel_place:
        sub += f" · #{data.duel_place}"
    d.text((b[0] + 18, b[1] + 98), sub, font=_font(13), fill=DIM, anchor="lm")

    b = box(3); _tile(d, b, "Открыто паков")
    d.text((b[0] + 18, b[1] + 62), f"{data.packs_opened}", font=_font(34, True), fill=TEXT, anchor="lm")
    d.text((b[0] + 18, b[1] + 98), "обычных и премиум", font=_font(13), fill=DIM, anchor="lm")

    # ---- рядок 2: найрідкісніша картка та колекція ----
    ry = (366, 466)
    wide = (tw * 2 + gap)
    b = (40, ry[0], 40 + wide, ry[1])
    _tile(d, b, "Редчайшая карточка")
    if data.rarest:
        c = data.rarest.color
        d.rounded_rectangle((b[0] + 18, b[1] + 42, b[0] + 18 + 34, b[1] + 42 + 46), radius=5,
                            fill=_mix(c, (0, 0, 0), 0.55), outline=c, width=2)
        d.rectangle((b[0] + 24, b[1] + 50, b[0] + 46, b[1] + 70), fill=_mix(c, (255, 255, 255), 0.25))
        cx0 = b[0] + 66
        nm = data.rarest.name + ("  (foil)" if data.rarest.foil else "")
        f = _fit(d, nm, 26, wide - 84, True)
        d.text((cx0, b[1] + 56), _clip(d, nm, f, wide - 84), font=f, fill=TEXT, anchor="lm")
        d.text((cx0, b[1] + 82), data.rarest.rarity_label, font=_font(16, True), fill=c, anchor="lm")
    else:
        d.text((b[0] + 18, b[1] + 66), "Карточек пока нет: /cards daily", font=_font(18), fill=DIM, anchor="lm")

    b = (40 + wide + gap, ry[0], 960, ry[1])
    _tile(d, b, "Коллекция героев")
    pct = (data.owned / data.total_cards) if data.total_cards else 0
    d.text((b[0] + 18, b[1] + 56), f"{data.owned} / {data.total_cards}", font=_font(30, True), fill=TEXT, anchor="lm")
    d.text((b[2] - 18, b[1] + 56), f"{round(pct * 100)}%", font=_font(22, True), fill=GOLD, anchor="rm")
    d.rounded_rectangle((b[0] + 18, b[1] + 78, b[2] - 18, b[1] + 88), radius=5, fill=(44, 44, 54))
    if pct > 0:
        d.rounded_rectangle((b[0] + 18, b[1] + 78, b[0] + 18 + max(10, int((b[2] - b[0] - 36) * pct)), b[1] + 88),
                            radius=5, fill=GOLD)

    # ---- досягнення ----
    got = earned_keys(data)
    d.text((40, 500), "ДОСТИЖЕНИЯ", font=_font(15, True), fill=DIM, anchor="lm")
    d.text((960, 500), f"{len(got)} / {len(ACHIEVEMENTS)}", font=_font(17, True), fill=GOLD, anchor="rm")
    d.line((40, 518, 960, 518), fill=(58, 58, 70), width=1)
    per_row = 8
    cell = 920 // per_row
    for i, ach in enumerate(ACHIEVEMENTS):
        cx = 40 + (i % per_row) * cell + cell // 2
        cy = 566 + (i // per_row) * 100
        on = ach.key in got
        r = 27
        base = ach.color if on else (52, 52, 62)
        d.ellipse((cx - r - 3, cy - r - 3, cx + r + 3, cy + r + 3),
                  fill=_mix(base, (0, 0, 0), 0.55), outline=base, width=2)
        d.ellipse((cx - r, cy - r, cx + r, cy + r), fill=_mix(base, (255, 255, 255), 0.12) if on else (40, 40, 48))
        gf = _fit(d, ach.glyph, 26, 2 * r - 10, True)
        d.text((cx, cy), ach.glyph, font=gf, fill=(20, 20, 26) if on else (84, 84, 98), anchor="mm")
        tf = _fit(d, ach.title, 13, cell - 8, on)
        d.text((cx, cy + 46), _clip(d, ach.title, tf, cell - 8), font=tf, fill=TEXT if on else (96, 98, 110), anchor="mm")

    # ---- скруглені краї + рамка ----
    d.rounded_rectangle((1, 1, W - 2, H - 2), radius=22, outline=RED, width=2)
    mask = Image.new("L", (W, H), 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, W - 1, H - 1), radius=22, fill=255)
    img.putalpha(mask)
    out = io.BytesIO()
    img.save(out, "PNG", optimize=True)
    out.seek(0)
    return out
