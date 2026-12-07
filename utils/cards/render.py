"""Малювання зображень карток (Pillow): одна картка та смуга з кількох карток для паку."""
import io
import math
from functools import lru_cache

from PIL import Image, ImageDraw, ImageFont

from .data import RARITIES, RARITY_COLOR, RARITY_EN, Card

CARD_W, CARD_H = 300, 420
GAP = 16
_ART_SIZE = 240

# Шрифти пробуємо по черзі (Windows, Linux); якщо жодного немає, беремо вбудований Pillow
_FONT_CANDIDATES = ("arialbd.ttf", "segoeuib.ttf", "DejaVuSans-Bold.ttf", "LiberationSans-Bold.ttf")


@lru_cache(maxsize=16)
def _font(size: int) -> ImageFont.ImageFont:
    for name in _FONT_CANDIDATES:
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            continue
    return ImageFont.load_default(size)


@lru_cache(maxsize=256)
def _load_art(path: str) -> Image.Image:
    """Перший кадр гіф героя, збільшений до _ART_SIZE."""
    with Image.open(path) as gif:
        gif.seek(0)
        frame = gif.convert("RGBA")
    return frame.resize((_ART_SIZE, _ART_SIZE), Image.Resampling.LANCZOS)


def _mix(color: tuple, other: tuple, ratio: float) -> tuple:
    return tuple(int(c * (1 - ratio) + o * ratio) for c, o in zip(color, other))


def _text_centered(draw: ImageDraw.ImageDraw, y: int, text: str, font, fill, width: int = CARD_W) -> None:
    """Текст по центру; задовгі назви зменшуємо, щоб влізли."""
    while font.size > 12 and draw.textlength(text, font=font) > width - 40:
        font = _font(font.size - 2)
    draw.text((width // 2, y), text, font=font, fill=fill, anchor="mm")


def _holo(size: tuple[int, int], strong: bool) -> Image.Image:
    """Голографічний райдужний відблиск (для легендарних і міфічних карток)."""
    import colorsys
    w, h = size
    layer = Image.new("RGBA", size, (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    alpha = 48 if strong else 30
    for k in range(-h, w + h, 6):  # діагональні смуги з плавною зміною відтінку
        r, g, b = colorsys.hsv_to_rgb(((k + h) % 260) / 260, 0.6, 1.0)
        d.line([(k, h), (k + h, 0)], fill=(int(r * 255), int(g * 255), int(b * 255), alpha), width=7)
    return layer


def render_card(card: Card, count: int = 0) -> Image.Image:
    """Колекційна картка: смугаста рамка за рідкістю, арт на всю картку, число сили, банер рідкості, шестикутний значок."""
    from .data import ATTRIBUTE_SHORT
    color = RARITY_COLOR[card.rarity]
    light = _mix(color, (255, 255, 255), 0.55)
    dark = _mix(color, (0, 0, 0), 0.55)
    img = Image.new("RGBA", (CARD_W, CARD_H), dark + (255,))
    draw = ImageDraw.Draw(img)

    # Діагональні смуги по всій картці: видно лише на рамці, бо арт закриє середину
    for k in range(-CARD_H, CARD_W, 26):
        draw.line([(k, CARD_H), (k + CARD_H, 0)], fill=color + (255,), width=13)
        draw.line([(k + 13, CARD_H), (k + 13 + CARD_H, 0)], fill=light + (255,), width=3)

    # Арт на всю внутрішню область (обрізаємо по центру до пропорцій картки)
    ax0, ay0, ax1, ay1 = 12, 12, CARD_W - 12, CARD_H - 12
    aw, ah = ax1 - ax0, ay1 - ay0
    src = Image.open(card.art_path)
    src.seek(0)
    src = src.convert("RGBA")
    scale = ah / src.height
    art = src.resize((max(aw, int(src.width * scale)), ah), Image.Resampling.LANCZOS)
    left = (art.width - aw) // 2
    art = art.crop((left, 0, left + aw, ah))
    img.paste(art, (ax0, ay0))
    draw.rectangle((ax0 - 1, ay0 - 1, ax1, ay1), outline=(0, 0, 0, 255), width=2)

    # Низ: темна смуга з назвою і підписом
    band = Image.new("RGBA", (aw, 92), (0, 0, 0, 0))
    bd = ImageDraw.Draw(band)
    for y in range(92):
        bd.line([(0, y), (aw, y)], fill=(8, 10, 16, int(235 * min(1, y / 40))))
    img.alpha_composite(band, (ax0, ay1 - 92))
    _text_centered(draw, ay1 - 40, card.name.upper(), _font(26), (255, 255, 255))
    _text_centered(draw, ay1 - 16, f"{card.attribute.upper()} · DOTA 2", _font(13), light)

    # Верх: число сили в скошеному блоці та банер рідкості
    draw.polygon([(ax0, ay0), (ax0 + 74, ay0), (ax0 + 58, ay0 + 52), (ax0, ay0 + 52)], fill=(10, 12, 18, 235), outline=light)
    draw.text((ax0 + 28, ay0 + 26), str(card.power), font=_font(34), fill=(255, 255, 255), anchor="mm")
    draw.polygon([(ax0 + 74, ay0), (ax1, ay0), (ax1, ay0 + 26), (ax0 + 66, ay0 + 26)], fill=color + (240,))
    draw.text(((ax0 + 70 + ax1) // 2, ay0 + 13), RARITY_EN[card.rarity], font=_font(16), fill=(255, 255, 255), anchor="mm")

    # Шестикутний значок атрибута під банером
    cx, cy, r = ax1 - 26, ay0 + 54, 21
    hexagon = [(cx + r * math.cos(math.radians(60 * i + 30)), cy + r * math.sin(math.radians(60 * i + 30))) for i in range(6)]
    draw.polygon(hexagon, fill=(10, 12, 18, 235), outline=light)
    draw.text((cx, cy), ATTRIBUTE_SHORT.get(card.attribute, "?"), font=_font(12), fill=(255, 255, 255), anchor="mm")

    # Голографія для легендарних і міфічних
    if card.rarity in ("legendary", "mythic"):
        img.alpha_composite(_holo(img.size, card.rarity == "mythic"))

    if count > 1:
        draw.rounded_rectangle((CARD_W - 64, CARD_H - 150, CARD_W - 18, CARD_H - 120), radius=8, fill=(0, 0, 0, 215))
        draw.text((CARD_W - 41, CARD_H - 135), f"x{count}", font=_font(18), fill=(255, 255, 255), anchor="mm")

    # Скруглені краї картки
    mask = Image.new("L", (CARD_W, CARD_H), 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, CARD_W - 1, CARD_H - 1), radius=18, fill=255)
    img.putalpha(mask)
    return img


def card_png(card: Card, count: int = 0) -> io.BytesIO:
    buffer = io.BytesIO()
    render_card(card, count).save(buffer, format="PNG")
    buffer.seek(0)
    return buffer


def pack_png(cards: list[Card], columns: int = 3) -> io.BytesIO:
    """Картки паку сіткою (до `columns` у рядку) на прозорому фоні."""
    cols = min(len(cards), columns)
    rows = -(-len(cards) // columns)
    strip = Image.new("RGBA", (CARD_W * cols + GAP * (cols - 1), CARD_H * rows + GAP * (rows - 1)), (0, 0, 0, 0))
    for i, card in enumerate(cards):
        strip.paste(render_card(card), ((i % columns) * (CARD_W + GAP), (i // columns) * (CARD_H + GAP)))
    buffer = io.BytesIO()
    strip.save(buffer, format="PNG")
    buffer.seek(0)
    return buffer


# ---------- GIF-анімація відкриття паку ----------
_GIF_CARD_W, _GIF_CARD_H = 150, 210
_GIF_GAP = 14
_GIF_H = 300
_GIF_BG = (30, 31, 34, 255)  # колір фону embed у Discord
_PACK_W, _PACK_H = 170, 250
GIF_FRAME_MS = 70
GIF_HOLD_MS = 900


def _draw_pack(canvas: Image.Image, cx: int, top: int, color: tuple, flap: float = 0.0) -> None:
    """Фольгований пак: корпус із градієнтом і смугами, зубчаста верхівка, яка відривається (flap 0..1)."""
    pad, flap_h = 50, 26
    layer = Image.new("RGBA", (_PACK_W + pad * 2, _PACK_H + pad * 2), (0, 0, 0, 0))
    draw = ImageDraw.Draw(layer)
    x0, body_top = pad, pad + flap_h
    body_h = _PACK_H - flap_h
    # Корпус: вертикальний градієнт
    body = Image.new("RGBA", (_PACK_W, body_h))
    bd = ImageDraw.Draw(body)
    for y in range(body_h):
        bd.line([(0, y), (_PACK_W, y)], fill=_mix(_mix(color, (255, 255, 255), 0.35), _mix(color, (0, 0, 0), 0.45), y / body_h) + (255,))
    # Діагональні блискучі смуги всередині корпусу
    stripes = Image.new("RGBA", body.size, (0, 0, 0, 0))
    sd = ImageDraw.Draw(stripes)
    for k in range(-body_h, _PACK_W, 40):
        sd.line([(k, body_h), (k + body_h, 0)], fill=(255, 255, 255, 45), width=10)
    body.alpha_composite(stripes)
    bd = ImageDraw.Draw(body)
    bd.rectangle((0, 0, _PACK_W - 1, body_h - 1), outline=_mix(color, (255, 255, 255), 0.6), width=3)
    layer.alpha_composite(body, (x0, body_top))
    draw.text((pad + _PACK_W // 2, body_top + body_h // 2 - 6), "DOTA", font=_font(34), fill=(255, 255, 255, 255), anchor="mm")
    draw.text((pad + _PACK_W // 2, body_top + body_h // 2 + 28), "CARDS", font=_font(22), fill=(255, 255, 255, 230), anchor="mm")
    # Верхівка із зубцями, обертається навколо лівого нижнього кута
    teeth = [(_PACK_W - i * 14, (flap_h - 8) if i % 2 else flap_h - 18) for i in range(13)]
    pts = [(0, flap_h - 18)] + [(0, flap_h)] + [(_PACK_W, flap_h)] + [(_PACK_W, flap_h - 18)] + teeth[::-1][:0]
    pts = [(0, 0), (_PACK_W, 0), (_PACK_W, flap_h)] + [(_PACK_W - i * 14, flap_h - (7 if i % 2 else 0)) for i in range(1, 13)] + [(0, flap_h)]
    angle = math.radians(-40 * flap)
    hx, hy = x0, body_top
    rot = [(hx + px * math.cos(angle) - (py - flap_h) * math.sin(angle),
            hy + px * math.sin(angle) + (py - flap_h) * math.cos(angle)) for px, py in pts]
    draw.polygon(rot, fill=_mix(color, (255, 255, 255), 0.5) + (255,), outline=(255, 255, 255, 255))
    canvas.alpha_composite(layer, (cx - _PACK_W // 2 - pad, top - pad)) if (cx - _PACK_W // 2 - pad) >= 0 and (top - pad) >= 0 \
        else _paste_clipped(canvas, layer, cx - _PACK_W // 2 - pad, top - pad)


def _paste_clipped(canvas: Image.Image, layer: Image.Image, x: int, y: int) -> None:
    """alpha_composite не вміє негативні координати, тому вставляємо з обрізкою."""
    cx0, cy0 = max(0, -x), max(0, -y)
    part = layer.crop((cx0, cy0, layer.width, layer.height))
    if part.width > 0 and part.height > 0:
        canvas.alpha_composite(part, (max(0, x), max(0, y)))


def _card_back(color: tuple) -> Image.Image:
    """Сорочка картки зі знаком питання кольору рідкості."""
    img = Image.new("RGBA", (_GIF_CARD_W, _GIF_CARD_H), (22, 24, 32, 255))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle((3, 3, _GIF_CARD_W - 4, _GIF_CARD_H - 4), radius=12, outline=color, width=3)
    d.text((_GIF_CARD_W // 2, _GIF_CARD_H // 2), "?", font=_font(80), fill=color, anchor="mm")
    return img


def _rounded(img: Image.Image) -> Image.Image:
    mask = Image.new("L", img.size, 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, img.width - 1, img.height - 1), radius=12, fill=255)
    out = img.copy()
    out.putalpha(mask)
    return out


def render_open_gif(cards: list[Card]) -> tuple[io.BytesIO, float]:
    """GIF відкриття паку: трясіння, відрив верхівки, картки виїжджають сорочкою догори і перевертаються.

    Повертає (буфер GIF, тривалість у секундах). Колір паку і спалаху задає найрідкісніша картка.
    """
    from .data import rarity_rank
    n = len(cards)
    width = max(n * (_GIF_CARD_W + _GIF_GAP) + _GIF_GAP, 360)
    best = max(cards, key=lambda c: rarity_rank(c.rarity))
    best_color = RARITY_COLOR[best.rarity]
    faces = [_rounded(render_card(c).resize((_GIF_CARD_W, _GIF_CARD_H), Image.Resampling.LANCZOS)) for c in cards]
    backs = [_rounded(_card_back(RARITY_COLOR[c.rarity])) for c in cards]
    slots = [(width - (n * _GIF_CARD_W + (n - 1) * _GIF_GAP)) // 2 + i * (_GIF_CARD_W + _GIF_GAP) for i in range(n)]
    pack_top = (_GIF_H - _PACK_H) // 2
    card_y = (_GIF_H - _GIF_CARD_H) // 2

    def base() -> Image.Image:
        return Image.new("RGBA", (width, _GIF_H), _GIF_BG)

    frames: list[Image.Image] = []
    durations: list[int] = []

    def add(img: Image.Image, ms: int = GIF_FRAME_MS) -> None:
        frames.append(img)
        durations.append(ms)

    # 1. Пак трясеться (амплітуда росте)
    for i in range(10):
        f = base()
        _draw_pack(f, width // 2 + int((-1) ** i * (2 + i)), pack_top, best_color)
        add(f)
    # 2. Верхівка відривається
    for i in range(1, 6):
        f = base()
        _draw_pack(f, width // 2, pack_top, best_color, flap=i / 5)
        add(f)
    # 3. Спалах кольору рідкості
    for alpha in (90, 170, 90):
        f = base()
        _draw_pack(f, width // 2, pack_top, best_color, flap=1)
        f.alpha_composite(Image.new("RGBA", f.size, best_color + (alpha,)))
        add(f)
    # 4. Картки виїжджають догори, пак опускається
    steps = 7
    for s in range(1, steps + 1):
        t = s / steps
        f = base()
        for i in range(n):
            x = int(width // 2 - _GIF_CARD_W // 2 + (slots[i] - (width // 2 - _GIF_CARD_W // 2)) * t)
            y = int(pack_top + 40 + (card_y - pack_top - 40) * t)
            f.alpha_composite(backs[i], (x, y))
        _draw_pack(f, width // 2, pack_top + int(130 * t), best_color, flap=1)
        add(f)
    # 5. Переворот: звужуємо сорочку до нуля, потім розширюємо лицьову сторону
    flip_steps = 8
    for s in range(flip_steps + 1):
        scale = abs(math.cos(math.pi * s / flip_steps))
        showing_face = s > flip_steps // 2
        f = base()
        for i in range(n):
            src = faces[i] if showing_face else backs[i]
            w = max(2, int(_GIF_CARD_W * scale))
            f.alpha_composite(src.resize((w, _GIF_CARD_H), Image.Resampling.BILINEAR),
                              (slots[i] + (_GIF_CARD_W - w) // 2, card_y))
        add(f)
    # 6. Фінальний кадр із підсвіткою рамки найкращої картки
    f = base()
    for i in range(n):
        f.alpha_composite(faces[i], (slots[i], card_y))
    durations[-1] = GIF_HOLD_MS
    frames[-1] = f

    buffer = io.BytesIO()
    paletted = [fr.convert("RGB").quantize(colors=128, method=Image.Quantize.FASTOCTREE, dither=Image.Dither.NONE)
                for fr in frames]
    paletted[0].save(buffer, format="GIF", save_all=True, append_images=paletted[1:], duration=durations, loop=1, optimize=False)
    buffer.seek(0)
    return buffer, sum(durations) / 1000
