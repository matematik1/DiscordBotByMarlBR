"""Малювання зображень карток (Pillow): одна картка та смуга з кількох карток для паку."""
import io
import math
import os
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


LOGO_PATH = os.path.join("tools", "blender", "src", "dota.png")  # червоний логотип з анімації паку


@lru_cache(maxsize=8)
def _logo(size: int) -> Image.Image | None:
    try:
        with Image.open(LOGO_PATH) as img:
            return img.convert("RGBA").resize((size, size), Image.Resampling.LANCZOS)
    except OSError:
        return None


def _vgradient(size: tuple[int, int], top: tuple, bottom: tuple) -> Image.Image:
    """Вертикальний градієнт на всю область."""
    w, h = size
    img = Image.new("RGBA", size)
    d = ImageDraw.Draw(img)
    for y in range(h):
        d.line([(0, y), (w, y)], fill=_mix(top, bottom, y / max(1, h - 1)) + (255,))
    return img


def _frame(color: tuple, foil: bool = False) -> Image.Image:
    """Єдина рамка всіх карток, як у анімації: темне тіло, метал кольору рідкості, подвійна окантовка.

    У foil-картки метал рамки райдужний (окрема розкраска), решта шаблону та сама.
    """
    light, dark = _mix(color, (255, 255, 255), 0.45), _mix(color, (0, 0, 0), 0.5)
    img = _vgradient((CARD_W, CARD_H), light, dark)  # «метал» рамки
    if foil:
        img = Image.new("RGBA", (CARD_W, CARD_H), (40, 40, 48, 255))
        img.alpha_composite(_holo((CARD_W, CARD_H), 255))
    d = ImageDraw.Draw(img)
    inner = (11, 11, CARD_W - 12, CARD_H - 12)
    body = _vgradient((inner[2] - inner[0], inner[3] - inner[1]), (44, 44, 50), (22, 22, 26))
    img.paste(body, (inner[0], inner[1]))
    d.rectangle(inner, outline=_mix(color, (0, 0, 0), 0.65), width=2)
    d.rectangle((14, 14, CARD_W - 15, CARD_H - 15), outline=color + (255,), width=1)
    return img


def _finish(img: Image.Image) -> Image.Image:
    """Скруглені краї картки."""
    mask = Image.new("L", img.size, 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, img.width - 1, img.height - 1), radius=18, fill=255)
    img.putalpha(mask)
    return img


def _star_points(cx: float, cy: float, r: float) -> list[tuple[float, float]]:
    """Вершини п'ятикутної зірки (зовнішній і внутрішній радіуси чергуються)."""
    pts = []
    for i in range(10):
        radius = r if i % 2 == 0 else r * 0.45
        angle = math.radians(-90 + 36 * i)
        pts.append((cx + radius * math.cos(angle), cy + radius * math.sin(angle)))
    return pts


def _draw_stars(draw: ImageDraw.ImageDraw, right: int, cy: int, count: int, color: tuple, size: int = 6, gap: int = 3) -> None:
    """Зірки рідкості, намальовані фігурами (шрифти Pillow часто не мають символу ★). Вирівнювання по правому краю."""
    step = size * 2 + gap
    for i in range(count):
        cx = right - size - (count - 1 - i) * step
        draw.polygon(_star_points(cx, cy, size), fill=color + (255,), outline=_mix(color, (0, 0, 0), 0.5) + (255,))


def _holo(size: tuple[int, int], alpha: int) -> Image.Image:
    """Райдужний голографічний відблиск для foil-карток."""
    import colorsys
    w, h = size
    layer = Image.new("RGBA", size, (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    for k in range(-h, w + h, 6):
        r, g, b = colorsys.hsv_to_rgb(((k + h) % 260) / 260, 0.55, 1.0)
        d.line([(k, h), (k + h, 0)], fill=(int(r * 255), int(g * 255), int(b * 255), alpha), width=7)
    return layer


def render_card(card: Card, count: int = 0, foil: bool = False) -> Image.Image:
    """Картка: єдиний шаблон (темне тіло, рамка кольору рідкості, червоні акценти і логотип як в анімації паку)."""
    from .data import ATTRIBUTE_SHORT
    color = RARITY_COLOR[card.rarity]
    light = _mix(color, (255, 255, 255), 0.5)
    img = _frame(color, foil)
    draw = ImageDraw.Draw(img)

    # Верхня планка: число сили, назва рідкості, логотип
    draw.text((40, 36), str(card.power), font=_font(30), fill=light, anchor="mm")
    draw.text((CARD_W // 2, 36), RARITY_EN[card.rarity], font=_font(17), fill=color, anchor="mm")
    logo = _logo(30)
    if logo:
        img.alpha_composite(logo, (CARD_W - 52, 21))
    draw.line([(22, 58), (CARD_W - 22, 58)], fill=_mix(color, (0, 0, 0), 0.4), width=2)

    # Вікно з артом (обрізаємо по центру), рамка кольору рідкості
    ax0, ay0, ax1, ay1 = 24, 68, CARD_W - 24, 308
    aw, ah = ax1 - ax0, ay1 - ay0
    src = Image.open(card.art_path)
    src.seek(0)
    src = src.convert("RGBA")
    scale = max(aw / src.width, ah / src.height)
    art = src.resize((int(src.width * scale) + 1, int(src.height * scale) + 1), Image.Resampling.LANCZOS)
    left, top = (art.width - aw) // 2, (art.height - ah) // 2
    img.paste(art.crop((left, top, left + aw, top + ah)), (ax0, ay0))
    draw.rectangle((ax0 - 2, ay0 - 2, ax1 + 1, ay1 + 1), outline=color + (255,), width=3)

    # Табличка з іменем, значок атрибута і зірки
    draw.rectangle((24, 320, CARD_W - 25, 360), fill=(12, 12, 16, 255), outline=_mix(color, (0, 0, 0), 0.4))
    _text_centered(draw, 340, card.name.upper(), _font(24), (255, 255, 255))
    draw.text((34, 384), ATTRIBUTE_SHORT.get(card.attribute, "?"), font=_font(15), fill=light, anchor="lm")
    stars = RARITIES.index(card.rarity) + 1
    _draw_stars(draw, CARD_W - 34, 384, stars, color)
    draw.text((CARD_W // 2, 384), "FOIL" if foil else "DOTA 2", font=_font(13),
              fill=(255, 224, 120) if foil else (150, 150, 160), anchor="mm")

    # Відблиск для двох найвищих рідкостей: світла діагональ поверх усієї картки
    if card.rarity in ("mythic", "legendary"):
        sheen = Image.new("RGBA", img.size, (0, 0, 0, 0))
        sd = ImageDraw.Draw(sheen)
        for k in range(0, 90, 3):
            sd.line([(CARD_W - 60 + k - 150, CARD_H), (CARD_W - 60 + k + 150, 0)], fill=(255, 255, 255, max(0, 34 - abs(k - 45) // 2)), width=3)
        img.alpha_composite(sheen)

    if foil:  # відблиск лише всередині рамки: райдужна рамка лишається чистою
        glow = _holo(img.size, 60)
        glow_mask = Image.new("L", img.size, 0)
        ImageDraw.Draw(glow_mask).rectangle((24, 68, CARD_W - 25, 308), fill=255)
        glow.putalpha(Image.composite(glow.getchannel("A"), Image.new("L", img.size, 0), glow_mask))
        img.alpha_composite(glow)

    if count > 1:
        draw.rounded_rectangle((CARD_W - 62, 316 - 40, CARD_W - 28, 316 - 12), radius=8, fill=(0, 0, 0, 215))
        draw.text((CARD_W - 45, 316 - 26), f"x{count}", font=_font(16), fill=(255, 255, 255), anchor="mm")
    return _finish(img)


NEUTRAL_COLOR = (226, 178, 70)  # золото: однаковий колір до розкриття, щоб не видавати рідкість


def render_back(rarity: str | None, dim: float = 0.0) -> Image.Image:
    """Рубашка картки в тому ж стилі: золоте коло з червоним логотипом по центру (dim затемнює для альбому)."""
    color = RARITY_COLOR[rarity] if rarity else NEUTRAL_COLOR  # rarity=None: нейтральна рубашка без підказок
    img = _frame(color)
    draw = ImageDraw.Draw(img)
    cx, cy = CARD_W // 2, CARD_H // 2
    gold = (226, 178, 70)
    draw.ellipse((cx - 92, cy - 92, cx + 92, cy + 92), fill=(30, 28, 26, 255), outline=gold, width=5)
    draw.ellipse((cx - 80, cy - 80, cx + 80, cy + 80), outline=_mix(gold, (0, 0, 0), 0.4), width=2)
    logo = _logo(120)
    if logo:
        img.alpha_composite(logo, (cx - 60, cy - 60))
    if rarity:
        draw.text((cx, 38), RARITY_EN[rarity], font=_font(17), fill=color, anchor="mm")
    draw.text((cx, CARD_H - 38), "DOTA CARDS", font=_font(15), fill=_mix(color, (255, 255, 255), 0.3), anchor="mm")
    if dim:
        img.alpha_composite(Image.new("RGBA", img.size, (0, 0, 0, int(255 * dim))))
    return _finish(img)


def card_png(card: Card, count: int = 0, foil: bool = False) -> io.BytesIO:
    buffer = io.BytesIO()
    render_card(card, count, foil).save(buffer, format="PNG")
    buffer.seek(0)
    return buffer


def pack_png(cards: list[Card], columns: int = 3, foils: list[bool] | None = None) -> io.BytesIO:
    """Картки паку сіткою (до `columns` у рядку) на прозорому фоні."""
    cols = min(len(cards), columns)
    rows = -(-len(cards) // columns)
    strip = Image.new("RGBA", (CARD_W * cols + GAP * (cols - 1), CARD_H * rows + GAP * (rows - 1)), (0, 0, 0, 0))
    for i, card in enumerate(cards):
        strip.paste(render_card(card, foil=bool(foils and foils[i])), ((i % columns) * (CARD_W + GAP), (i // columns) * (CARD_H + GAP)))
    buffer = io.BytesIO()
    strip.save(buffer, format="PNG")
    buffer.seek(0)
    return buffer


# ---------- Альбом колекції ----------
ALBUM_COLS, ALBUM_ROWS = 4, 3
ALBUM_PER_PAGE = ALBUM_COLS * ALBUM_ROWS
_AL_W, _AL_H, _AL_GAP, _AL_CAP = 150, 210, 12, 30


@lru_cache(maxsize=256)
def _album_face(card: Card) -> Image.Image:
    return render_card(card).resize((_AL_W, _AL_H), Image.Resampling.LANCZOS)


@lru_cache(maxsize=256)
def _album_foil(card: Card) -> Image.Image:
    return render_card(card, foil=True).resize((_AL_W, _AL_H), Image.Resampling.LANCZOS)


@lru_cache(maxsize=8)
def _album_back(rarity: str) -> Image.Image:
    return render_back(rarity, dim=0.45).resize((_AL_W, _AL_H), Image.Resampling.LANCZOS)


def album_pages(foil_count: int = 0) -> int:
    """Кількість сторінок альбому: спочатку foil-картки гравця, потім увесь каталог."""
    from .data import CATALOG
    return max(1, -(-(len(CATALOG) + foil_count) // ALBUM_PER_PAGE))


def render_album(owned: dict[int, int], page: int, foils: dict[int, int] | None = None) -> io.BytesIO:
    """Сторінка альбому: на початку foil-картки (лише ті, що випали), далі каталог: зібрані відкриті, інші закриті."""
    from .data import CARD_NUMBER, CATALOG, rarity_rank
    foils = foils or {}
    foil_cards = sorted((c for c in CATALOG if foils.get(c.hero_id)), key=lambda c: (-rarity_rank(c.rarity), c.name))
    entries = [(c, True) for c in foil_cards] + [(c, False) for c in CATALOG]
    chunk = entries[page * ALBUM_PER_PAGE:(page + 1) * ALBUM_PER_PAGE]
    rows = max(1, -(-len(chunk) // ALBUM_COLS))
    width = ALBUM_COLS * _AL_W + (ALBUM_COLS + 1) * _AL_GAP
    height = rows * (_AL_H + _AL_CAP) + (rows + 1) * _AL_GAP
    canvas = Image.new("RGBA", (width, height), (24, 25, 28, 255))
    draw = ImageDraw.Draw(canvas)
    for i, (card, is_foil) in enumerate(chunk):
        x = _AL_GAP + (i % ALBUM_COLS) * (_AL_W + _AL_GAP)
        y = _AL_GAP + (i // ALBUM_COLS) * (_AL_H + _AL_CAP + _AL_GAP)
        count = foils.get(card.hero_id, 0) if is_foil else owned.get(card.hero_id, 0)
        have = count or (not is_foil and foils.get(card.hero_id, 0))
        canvas.alpha_composite(_album_foil(card) if is_foil else _album_face(card) if have else _album_back(card.rarity), (x, y))
        prefix = "FOIL " if is_foil else ""
        label = f"{prefix}#{CARD_NUMBER[card.hero_id]:03d} {card.name}" + (f" x{count}" if count > 1 else "")
        color = (255, 224, 120) if is_foil else (235, 235, 240) if have else (120, 120, 130)
        font = _font(12)
        while font.size > 8 and draw.textlength(label, font=font) > _AL_W:
            font = _font(font.size - 1)
        draw.text((x + _AL_W // 2, y + _AL_H + 14), label, font=font, fill=color, anchor="mm")
    buffer = io.BytesIO()
    canvas.convert("RGB").save(buffer, format="PNG", optimize=True)
    buffer.seek(0)
    return buffer


# ---------- Дошка лотів аукціону ----------
def render_lots_board(lots: list[dict]) -> io.BytesIO:
    """Сітка карток-лотів (до 8) із підписом `#номер Ім'я` і ціною під кожною."""
    from .data import CARDS
    cols = min(4, max(1, len(lots)))
    rows = -(-len(lots) // 4)
    cap = 46
    width = cols * _AL_W + (cols + 1) * _AL_GAP
    height = rows * (_AL_H + cap) + (rows + 1) * _AL_GAP
    canvas = Image.new("RGBA", (width, height), (24, 25, 28, 255))
    draw = ImageDraw.Draw(canvas)
    for i, lot in enumerate(lots):
        card = CARDS[lot["hero_id"]]
        x = _AL_GAP + (i % 4) * (_AL_W + _AL_GAP)
        y = _AL_GAP + (i // 4) * (_AL_H + cap + _AL_GAP)
        canvas.alpha_composite(_album_face(card), (x, y))
        font = _font(12)
        label = f"#{lot['id']} {card.name}"
        while font.size > 8 and draw.textlength(label, font=font) > _AL_W:
            font = _font(font.size - 1)
        draw.text((x + _AL_W // 2, y + _AL_H + 12), label, font=font, fill=(235, 235, 240), anchor="mm")
        price = lot["bid"] or lot["start_price"]
        text = f"{price:,}".replace(",", " ")
        draw.text((x + _AL_W // 2 + 8, y + _AL_H + 32), text, font=_font(15), fill=(255, 214, 102), anchor="mm")
        tw = draw.textlength(text, font=_font(15))
        coin_x = x + _AL_W // 2 + 8 - tw / 2 - 12
        draw.ellipse((coin_x - 6, y + _AL_H + 26, coin_x + 6, y + _AL_H + 38), fill=(255, 196, 64), outline=(160, 110, 20))
        draw.text((coin_x, y + _AL_H + 32), "$", font=_font(9), fill=(120, 80, 10), anchor="mm")
    buffer = io.BytesIO()
    canvas.convert("RGB").save(buffer, format="PNG", optimize=True)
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


def _card_back() -> Image.Image:
    """Нейтральна рубашка для GIF (однакова для всіх рідкостей, щоб не спойлерити)."""
    return render_back(None).resize((_GIF_CARD_W, _GIF_CARD_H), Image.Resampling.LANCZOS)


def _rounded(img: Image.Image) -> Image.Image:
    mask = Image.new("L", img.size, 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, img.width - 1, img.height - 1), radius=12, fill=255)
    out = img.copy()
    out.putalpha(mask)
    return out


def render_open_gif(cards: list[Card], foils: list[bool] | None = None) -> tuple[io.BytesIO, float]:
    """GIF відкриття паку: трясіння, відрив верхівки, картки виїжджають сорочкою догори і перевертаються.

    Повертає (буфер GIF, тривалість у секундах). Колір паку і спалаху задає найрідкісніша картка.
    """
    from .data import rarity_rank
    n = len(cards)
    width = max(n * (_GIF_CARD_W + _GIF_GAP) + _GIF_GAP, 360)
    best_color = NEUTRAL_COLOR  # колір пака і спалаху однаковий, рідкість видно лише після переворота
    faces = [_rounded(render_card(c, foil=bool(foils and foils[i])).resize((_GIF_CARD_W, _GIF_CARD_H), Image.Resampling.LANCZOS))
             for i, c in enumerate(cards)]
    backs = [_rounded(_card_back()) for _ in cards]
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
