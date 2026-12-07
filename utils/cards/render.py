"""Малювання зображень карток (Pillow): одна картка та смуга з кількох карток для паку."""
import io
from functools import lru_cache

from PIL import Image, ImageDraw, ImageFont

from .data import RARITY_COLOR, RARITY_EN, Card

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


def render_card(card: Card, count: int = 0) -> Image.Image:
    """Картка героя: рамка і фон за кольором рідкості, арт, назва та зірки."""
    color = RARITY_COLOR[card.rarity]
    stars = ("common", "rare", "epic", "legendary").index(card.rarity) + 1

    img = Image.new("RGBA", (CARD_W, CARD_H), color + (255,))
    draw = ImageDraw.Draw(img)
    # Градієнт фону: від темного зверху до кольору рідкості знизу
    for y in range(CARD_H):
        draw.line([(0, y), (CARD_W, y)], fill=_mix((18, 20, 28), color, y / CARD_H * 0.55) + (255,))
    # Подвійна рамка
    draw.rounded_rectangle((4, 4, CARD_W - 5, CARD_H - 5), radius=18, outline=color, width=4)
    draw.rounded_rectangle((12, 12, CARD_W - 13, CARD_H - 13), radius=12, outline=_mix(color, (0, 0, 0), 0.5), width=2)

    # Рідкість зверху
    _text_centered(draw, 32, RARITY_EN[card.rarity], _font(20), color)

    # Арт героя на підкладці
    art_x, art_y = (CARD_W - _ART_SIZE) // 2, 54
    draw.rounded_rectangle((art_x - 4, art_y - 4, art_x + _ART_SIZE + 4, art_y + _ART_SIZE + 4),
                           radius=10, fill=(10, 12, 18, 255), outline=color, width=2)
    art = _load_art(card.art_path)
    img.paste(art, (art_x, art_y), art)

    # Назва, атрибут і зірки
    _text_centered(draw, 336, card.name, _font(28), (255, 255, 255))
    _text_centered(draw, 366, card.attribute.upper(), _font(16), _mix(color, (255, 255, 255), 0.4))
    _text_centered(draw, 394, "★" * stars + "☆" * (4 - stars), _font(20), color)
    if count > 1:
        draw.rounded_rectangle((CARD_W - 62, 18, CARD_W - 20, 46), radius=8, fill=(0, 0, 0, 200))
        draw.text((CARD_W - 41, 32), f"x{count}", font=_font(18), fill=(255, 255, 255), anchor="mm")

    # Скруглені краї картки
    mask = Image.new("L", (CARD_W, CARD_H), 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, CARD_W - 1, CARD_H - 1), radius=20, fill=255)
    img.putalpha(mask)
    return img


def card_png(card: Card, count: int = 0) -> io.BytesIO:
    buffer = io.BytesIO()
    render_card(card, count).save(buffer, format="PNG")
    buffer.seek(0)
    return buffer


def pack_png(cards: list[Card]) -> io.BytesIO:
    """Усі картки паку в один рядок на прозорому фоні."""
    width = CARD_W * len(cards) + GAP * (len(cards) - 1)
    strip = Image.new("RGBA", (width, CARD_H), (0, 0, 0, 0))
    for i, card in enumerate(cards):
        strip.paste(render_card(card), (i * (CARD_W + GAP), 0))
    buffer = io.BytesIO()
    strip.save(buffer, format="PNG")
    buffer.seek(0)
    return buffer
