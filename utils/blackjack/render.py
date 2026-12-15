"""Малювання блекджека (Pillow): сукно, карти, фішки, GIF-анімації роздачі та фіналу.

Усе малюється в пам'яті. Спрайти карт та фон кешуються, тому кадр анімації коштує лише вставки.
Функції синхронні й важкі: у боті їх викликають через asyncio.to_thread.
"""
import io
import math
import os
import random
from functools import lru_cache

from PIL import Image, ImageDraw, ImageFilter, ImageFont

from utils.config import PROFILE_FONT_DIR
from .logic import BLACKJACK, BUST, LOSE, PUSH, RESULT_TEXT, SURRENDER, WIN, Card, hand_value

W, H = 800, 500
CARD_W, CARD_H = 96, 134
SHADOW = 8                    # поле навколо спрайта під тінь
OFFSET = 46                   # зсув карт у руці
DEALER_TOP, PLAYER_TOP = 50, 312
DECK_POS = (W - 150, 40)

FELT_LIGHT, FELT_DARK = (34, 128, 82), (12, 62, 40)
GOLD = (236, 196, 96)
RED, BLACK = (198, 32, 44), (28, 28, 38)
SUIT_COLOR = {"S": BLACK, "C": BLACK, "H": RED, "D": RED}

BANNER = {  # підсумок -> (текст, колір стрічки)
    "win": ("ПОБЕДА", (34, 160, 86)),
    "lose": ("ДИЛЕР ПОБЕДИЛ", (190, 48, 52)),
    "push": ("НИЧЬЯ", (80, 110, 170)),
}
TAG_COLOR = {BLACKJACK: (240, 190, 40), WIN: (46, 170, 96), PUSH: (90, 120, 180),
             LOSE: (190, 56, 60), BUST: (190, 56, 60), SURRENDER: (130, 130, 140)}


# ---------------------------------------------------------------- шрифти
@lru_cache(maxsize=32)
def _font(size: int, bold: bool = True) -> ImageFont.ImageFont:
    names = ("DejaVuSans-Bold.ttf", "arialbd.ttf", "LiberationSans-Bold.ttf") if bold else (
        "DejaVuSans.ttf", "arial.ttf", "LiberationSans-Regular.ttf")
    for i, name in enumerate(names):
        try:
            return ImageFont.truetype(os.path.join(PROFILE_FONT_DIR, name) if i == 0 else name, size)
        except OSError:
            continue
    return ImageFont.load_default(size)


def _text_c(d: ImageDraw.ImageDraw, xy, text, font, fill, anchor="mm"):
    d.text(xy, text, font=font, fill=fill, anchor=anchor)


# ---------------------------------------------------------------- масті
def _suit_icon(suit: str, size: int, color) -> Image.Image:
    """Мастка size×size із прозорістю (малюється ×4 і зменшується для гладких країв)."""
    k = 4
    s = size * k
    img = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    c, h = s / 2, s / 2          # центр
    r = s * 0.46
    if suit == "D":
        d.polygon([(c, h - r), (c + r * 0.72, h), (c, h + r), (c - r * 0.72, h)], fill=color)
    elif suit in ("H", "S"):
        rr = r * 0.55
        # серце: кола зверху; піка: кола знизу
        cy = h - r * 0.32 if suit == "H" else h + r * 0.32
        d.ellipse([c - r * 0.5 - rr, cy - rr, c - r * 0.5 + rr, cy + rr], fill=color)
        d.ellipse([c + r * 0.5 - rr, cy - rr, c + r * 0.5 + rr, cy + rr], fill=color)
        if suit == "H":
            d.polygon([(c - r * 1.03, cy + rr * 0.15), (c + r * 1.03, cy + rr * 0.15), (c, h + r)], fill=color)
        else:
            d.polygon([(c - r * 1.03, cy - rr * 0.15), (c + r * 1.03, cy - rr * 0.15), (c, h - r)], fill=color)
            d.polygon([(c, h + r * 0.2), (c - r * 0.34, h + r), (c + r * 0.34, h + r)], fill=color)
    else:  # клуби
        rr = r * 0.44
        for dx, dy in ((0, -0.5), (-0.55, 0.28), (0.55, 0.28)):
            d.ellipse([c + dx * r - rr, h + dy * r - rr, c + dx * r + rr, h + dy * r + rr], fill=color)
        d.polygon([(c, h + r * 0.1), (c - r * 0.34, h + r), (c + r * 0.34, h + r)], fill=color)
    return img.resize((size, size), Image.LANCZOS)


PIPS = {  # ранг -> список (колонка 0/1/2, рядок 0..1)
    "2": [(1, 0), (1, 1)], "3": [(1, 0), (1, .5), (1, 1)],
    "4": [(0, 0), (2, 0), (0, 1), (2, 1)], "5": [(0, 0), (2, 0), (1, .5), (0, 1), (2, 1)],
    "6": [(0, 0), (2, 0), (0, .5), (2, .5), (0, 1), (2, 1)],
    "7": [(0, 0), (2, 0), (1, .25), (0, .5), (2, .5), (0, 1), (2, 1)],
    "8": [(0, 0), (2, 0), (1, .25), (0, .5), (2, .5), (1, .75), (0, 1), (2, 1)],
    "9": [(0, 0), (2, 0), (0, 1 / 3), (2, 1 / 3), (1, .5), (0, 2 / 3), (2, 2 / 3), (0, 1), (2, 1)],
    "10": [(0, 0), (2, 0), (1, 1 / 6), (0, 1 / 3), (2, 1 / 3), (0, 2 / 3), (2, 2 / 3), (1, 5 / 6), (0, 1), (2, 1)],
}


@lru_cache(maxsize=64)
def _card_face(rank: str, suit: str) -> Image.Image:
    k = 4
    w, h = CARD_W * k, CARD_H * k
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle([0, 0, w - 1, h - 1], radius=11 * k, fill=(252, 250, 244), outline=(170, 168, 160), width=k)
    col = SUIT_COLOR[suit]
    label = rank
    f = _font(int(21 * k * (0.86 if rank == "10" else 1)))
    # кути: ранг + мала масть, нижній кут повернутий на 180°
    corner = Image.new("RGBA", (26 * k, 44 * k), (0, 0, 0, 0))
    cd = ImageDraw.Draw(corner)
    cd.text((13 * k, 12 * k), label, font=f, fill=col, anchor="mm")
    corner.alpha_composite(_suit_icon(suit, 15 * k, col), (int(5.5 * k), 25 * k))
    img.alpha_composite(corner, (2 * k, 3 * k))
    img.alpha_composite(corner.rotate(180), (w - 28 * k, h - 47 * k))
    # центр
    x0, x1 = 30 * k, w - 30 * k
    y0, y1 = 24 * k, h - 24 * k
    if rank in PIPS:
        size = 20 * k
        icon, flip = _suit_icon(suit, size, col), _suit_icon(suit, size, col).rotate(180)
        for cx, ry in PIPS[rank]:
            px = x0 + (x1 - x0) * cx / 2
            py = y0 + (y1 - y0) * ry
            sprite = flip if ry > 0.5 else icon
            img.alpha_composite(sprite, (int(px - size / 2), int(py - size / 2)))
    elif rank == "A":
        big = _suit_icon(suit, 56 * k, col)
        img.alpha_composite(big, ((w - 56 * k) // 2, (h - 56 * k) // 2))
    else:  # J Q K: рамка, літера й масті
        d.rounded_rectangle([x0 - 4 * k, y0, x1 + 4 * k, y1], radius=4 * k, outline=col, width=2 * k)
        d.text((w / 2, h / 2 - 3 * k), rank, font=_font(46 * k), fill=col, anchor="mm")
        small = _suit_icon(suit, 18 * k, col)
        img.alpha_composite(small, ((w - 18 * k) // 2, y0 + 5 * k))
        img.alpha_composite(small.rotate(180), ((w - 18 * k) // 2, y1 - 23 * k))
    return img.resize((CARD_W, CARD_H), Image.LANCZOS)


@lru_cache(maxsize=1)
def _card_back() -> Image.Image:
    k = 4
    w, h = CARD_W * k, CARD_H * k
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle([0, 0, w - 1, h - 1], radius=11 * k, fill=(252, 250, 244), outline=(170, 168, 160), width=k)
    m = 7 * k
    inner = Image.new("RGBA", (w - 2 * m, h - 2 * m), (150, 24, 44, 255))
    idr = ImageDraw.Draw(inner)
    step = 14 * k
    for i in range(-h, w + h, step):                        # ромбічна сітка
        idr.line([(i, 0), (i + h, h)], fill=(196, 60, 76), width=2 * k)
        idr.line([(i, h), (i + h, 0)], fill=(196, 60, 76), width=2 * k)
    idr.rectangle([0, 0, inner.width - 1, inner.height - 1], outline=(236, 196, 96), width=2 * k)
    mask = Image.new("L", inner.size, 0)
    ImageDraw.Draw(mask).rounded_rectangle([0, 0, inner.width - 1, inner.height - 1], radius=6 * k, fill=255)
    img.paste(inner, (m, m), mask)
    cx, cy = w // 2, h // 2
    d.ellipse([cx - 17 * k, cy - 17 * k, cx + 17 * k, cy + 17 * k], fill=(150, 24, 44), outline=GOLD, width=2 * k)
    img.alpha_composite(_suit_icon("S", 20 * k, GOLD), (cx - 10 * k, cy - 10 * k))
    return img.resize((CARD_W, CARD_H), Image.LANCZOS)


@lru_cache(maxsize=1)
def _shadow_template() -> Image.Image:
    sh = Image.new("RGBA", (CARD_W + 2 * SHADOW, CARD_H + 2 * SHADOW), (0, 0, 0, 0))
    ImageDraw.Draw(sh).rounded_rectangle([SHADOW, SHADOW, SHADOW + CARD_W, SHADOW + CARD_H], radius=11,
                                         fill=(0, 0, 0, 120))
    return sh.filter(ImageFilter.GaussianBlur(3))


def sprite(card: Card | None) -> Image.Image:
    """Карта (або сорочка при None) з тінню; розмір на SHADOW більший з кожного боку."""
    base = _card_back() if card is None else _card_face(*card)
    out = Image.new("RGBA", _shadow_template().size, (0, 0, 0, 0))
    out.alpha_composite(_shadow_template(), (2, 4))
    out.alpha_composite(base, (SHADOW, SHADOW))
    return out


# ---------------------------------------------------------------- стіл
@lru_cache(maxsize=1)
def _table() -> Image.Image:
    img = Image.new("RGB", (W, H), (46, 26, 14))
    d = ImageDraw.Draw(img)
    for y in range(H):                                      # дерев'яна рама з легким градієнтом
        t = y / H
        d.line([(0, y), (W, y)], fill=(int(70 - 22 * t), int(42 - 14 * t), int(22 - 8 * t)))
    d.rounded_rectangle([6, 6, W - 7, H - 7], radius=48, outline=(120, 80, 44), width=3)
    felt_mask = Image.new("L", (W, H), 0)
    ImageDraw.Draw(felt_mask).rounded_rectangle([16, 16, W - 17, H - 17], radius=40, fill=255)
    rad = Image.radial_gradient("L").resize((W, H), Image.BICUBIC)     # 0 у центрі → 255 по краях
    felt = Image.composite(Image.new("RGB", (W, H), FELT_DARK), Image.new("RGB", (W, H), FELT_LIGHT), rad)
    img.paste(felt, (0, 0), felt_mask)
    d = ImageDraw.Draw(img, "RGBA")
    d.rounded_rectangle([30, 30, W - 31, H - 31], radius=30, outline=GOLD + (120,), width=2)
    d.arc([-60, 200, W + 60, 700], 215, 325, fill=GOLD + (110,), width=2)       # лінія столу дилера
    _text_c(d, (W // 2, 232), "BLACKJACK  ПЛАТИТ  3 К 2", _font(24), GOLD + (150,))
    _text_c(d, (W // 2, 258), "ДИЛЕР ОСТАНАВЛИВАЕТСЯ НА 17", _font(13, False), GOLD + (120,))
    return img


def _deck_stack(img: Image.Image) -> None:
    for i in range(4):
        img.alpha_composite(sprite(None), (DECK_POS[0] - SHADOW - i * 2, DECK_POS[1] - SHADOW - i * 2))


def _chip(d: ImageDraw.ImageDraw, cx: int, cy: int, bet: int, r: int = 13) -> None:
    color = (240, 240, 245) if bet < 200 else (200, 50, 54) if bet < 500 else (50, 100, 200) if bet < 1000 else (
        40, 150, 80) if bet < 2500 else (30, 30, 40)
    d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=color, outline=(255, 255, 255, 230), width=2)
    for a in range(0, 360, 60):
        x, y = cx + math.cos(math.radians(a)) * (r - 1), cy + math.sin(math.radians(a)) * (r - 1)
        d.ellipse([x - 2, y - 2, x + 2, y + 2], fill=(255, 255, 255, 235))
    d.ellipse([cx - r * 0.5, cy - r * 0.5, cx + r * 0.5, cy + r * 0.5], outline=(255, 255, 255, 160), width=1)


def _pill(img: Image.Image, cx: int, y: int, parts: list[tuple[str, tuple]], bet: int | None = None,
          outline=None) -> None:
    """Темна «таблетка» з рядком тексту; parts = [(текст, колір)]. bet: ліворуч фішка зі ставкою."""
    font = _font(17)
    d = ImageDraw.Draw(img, "RGBA")
    widths = [d.textlength(t, font=font) for t, _ in parts]
    chip_w = 34 if bet else 0
    total = sum(widths) + 14 * (len(parts) - 1) + 24 + chip_w
    x0 = cx - total / 2
    d.rounded_rectangle([x0, y, x0 + total, y + 30], radius=15, fill=(10, 24, 18, 190),
                        outline=outline or (255, 255, 255, 40), width=2 if outline else 1)
    x = x0 + 12
    if bet:
        _chip(d, int(x + 12), y + 15, bet, 11)
        x += chip_w
    for (t, color), w in zip(parts, widths):
        d.text((x, y + 15), t, font=font, fill=color, anchor="lm")
        x += w + 14


def _hand_xs(n_cards: int, center: int, max_w: int) -> tuple[list[int], int]:
    step = OFFSET if n_cards <= 1 else min(OFFSET, (max_w - CARD_W) // (n_cards - 1))
    total = CARD_W + step * max(0, n_cards - 1)
    left = center - total // 2
    return [left + i * step for i in range(n_cards)], total


def hand_center(n_hands: int, idx: int) -> int:
    return W // 2 if n_hands == 1 else (W // 4 + 20 if idx == 0 else 3 * W // 4 - 20)


def card_slot(owner: str, n_cards: int, card_idx: int, n_hands: int = 1, hand_idx: int = 0) -> tuple[int, int]:
    """Куди має «прилетіти» карта (лівий верхній кут картки без тіні)."""
    if owner == "dealer":
        xs, _ = _hand_xs(n_cards, W // 2, 520)
        return xs[card_idx], DEALER_TOP
    xs, _ = _hand_xs(n_cards, hand_center(n_hands, hand_idx), 600 if n_hands == 1 else 330)
    return xs[card_idx], PLAYER_TOP


def _paste(img: Image.Image, spr: Image.Image, x: int, y: int) -> None:
    img.alpha_composite(spr, (int(x) - SHADOW, int(y) - SHADOW))


def _flip_sprite(back_progress: float, face: Card) -> Image.Image:
    """Горизонтальний «поворот» карти: 0 = сорочка, 1 = лице."""
    if back_progress < 0.5:
        base, scale = sprite(None), 1 - back_progress * 2
    else:
        base, scale = sprite(face), (back_progress - 0.5) * 2
    w = max(2, int(base.width * scale))
    return base.resize((w, base.height), Image.LANCZOS)


def draw_scene(dealer: list[Card], hide_hole: bool, hands: list[dict], active: int | None = None,
               flying: list[tuple[Image.Image, tuple[float, float]]] | None = None,
               flip: float | None = None, tags: list[str | None] | None = None,
               show_deck: bool = True, facedown: bool = False) -> Image.Image:
    """Малює стіл. hands = [{"cards": [...], "bet": int}]. flip∈[0,1]: розворот закритої карти дилера.
    facedown=True: усі карти сорочкою, без очок (для універсальних GIF без конкретних комбінацій)."""
    img = _table().convert("RGBA")
    if show_deck:
        _deck_stack(img)
    n_h = len(hands)

    # дилер
    if dealer:
        xs, _ = _hand_xs(len(dealer), W // 2, 520)
        for i, card in enumerate(dealer):
            x = xs[i]
            if i == 1 and flip is not None:
                spr = _flip_sprite(flip, card)
                img.alpha_composite(spr, (int(x + (CARD_W + 2 * SHADOW - spr.width) / 2) - SHADOW, DEALER_TOP - SHADOW))
            else:
                _paste(img, sprite(None if (facedown or (i == 1 and hide_hole)) else card), x, DEALER_TOP)
        shown = dealer[:1] if hide_hole and flip is None else dealer
        total, _soft = hand_value(shown)
        label = str(total) if not (hide_hole and flip is None) else f"{total} + ?"
        parts = [("ДИЛЕР", (200, 220, 210))] + ([] if facedown else [(label, (255, 255, 255))])
        _pill(img, W // 2, DEALER_TOP + CARD_H + 10, parts)

    # руки гравця
    for i, hand in enumerate(hands):
        cards = hand["cards"]
        cx = hand_center(n_h, i)
        xs, total_w = _hand_xs(len(cards), cx, 600 if n_h == 1 else 330)
        if active == i and n_h > 1 and cards:
            d = ImageDraw.Draw(img, "RGBA")
            d.rounded_rectangle([xs[0] - 12, PLAYER_TOP - 12, xs[0] + total_w + 12, PLAYER_TOP + CARD_H + 12],
                                radius=16, outline=GOLD + (230,), width=3, fill=(255, 220, 120, 22))
        for x, card in zip(xs, cards):
            _paste(img, sprite(None if facedown else card), x, PLAYER_TOP)
        if cards:
            total, soft = hand_value(cards)
            val = f"{total - 10}/{total}" if soft and total < 21 else str(total)
            parts = [("ИГРОК" if n_h == 1 else f"РУКА {i + 1}", (200, 220, 210))] + (
                [] if facedown else [(val, (255, 255, 255))])
            _pill(img, cx, PLAYER_TOP + CARD_H + 10, parts, bet=hand["bet"])
        tag = tags[i] if tags and i < len(tags) else None
        if tag:
            f = _font(16)
            d = ImageDraw.Draw(img, "RGBA")
            tw = d.textlength(RESULT_TEXT[tag], font=f) + 28
            ty = PLAYER_TOP - 27
            d.rounded_rectangle([cx - tw / 2, ty, cx + tw / 2, ty + 26], radius=13, fill=TAG_COLOR[tag] + (235,),
                                outline=(255, 255, 255, 200), width=2)
            d.text((cx, ty + 13), RESULT_TEXT[tag], font=f, fill=(255, 255, 255), anchor="mm")

    for spr, (x, y) in flying or []:
        _paste(img, spr, x, y)
    return img


# ---------------------------------------------------------------- стани гри
def game_hands(game) -> list[dict]:
    return [{"cards": list(h.cards), "bet": h.bet} for h in game.hands]


def render_state(game) -> Image.Image:
    """Поточний стан гри (закрита карта дилера прихована, якщо гра триває)."""
    return draw_scene(game.dealer, game.hole_hidden, game_hands(game),
                      active=game.active if game.phase != "done" else None)


def render_result(game, dealer_count: int | None = None, tags: bool = False) -> Image.Image:
    """Стіл у кінці гри: усі карти відкриті. dealer_count: скільки карт дилера показати (хід дилера по одній),
    tags: підписи результату над руками гравця."""
    dealer = game.dealer if dealer_count is None else game.dealer[:dealer_count]
    return draw_scene(dealer, False, game_hands(game), active=None,
                      tags=[h.result for h in game.hands] if tags else None)


def to_png(img: Image.Image) -> io.BytesIO:
    buf = io.BytesIO()
    img.convert("RGB").save(buf, "PNG")
    buf.seek(0)
    return buf


# ---------------------------------------------------------------- GIF
def _ease(t: float) -> float:
    return 1 - (1 - t) ** 3


def _to_gif(frames: list[Image.Image], durations: list[int]) -> io.BytesIO:
    """Один глобальний палітровий набір для всіх кадрів: менше мерехтіння й менший файл."""
    rgb = [f.convert("RGB") for f in frames]
    picks = [rgb[0], rgb[len(rgb) // 6], rgb[len(rgb) // 3], rgb[len(rgb) // 2], rgb[-1]]
    sample = Image.new("RGB", (W, H * len(picks)))
    for i, p in enumerate(picks):
        sample.paste(p, (0, i * H))
    pal = sample.quantize(colors=250, method=Image.Quantize.MEDIANCUT, dither=Image.Dither.NONE)
    out = [f.quantize(palette=pal, dither=Image.Dither.NONE) for f in rgb]
    buf = io.BytesIO()
    out[0].save(buf, "GIF", save_all=True, append_images=out[1:], duration=durations, loop=0, optimize=False,
                disposal=1)
    buf.seek(0)
    return buf


def _fly(spr, start, end, t):
    e = _ease(t)
    return spr, (start[0] + (end[0] - start[0]) * e, start[1] + (end[1] - start[1]) * e)


def deal_animation(game) -> tuple[io.BytesIO, float]:
    """Стартова роздача: 4 карти по черзі летять із колоди (гравець, дилер, гравець, дилер-закрита)."""
    final_p, final_d = list(game.hands[0].cards), list(game.dealer)
    order = [("p", 0), ("d", 0), ("p", 1), ("d", 1)]
    frames, durs = [], []
    p_cards: list[Card] = []
    d_cards: list[Card] = []
    start = (DECK_POS[0], DECK_POS[1])
    frames.append(draw_scene([], False, [{"cards": [], "bet": game.hands[0].bet}]))
    durs.append(300)
    steps = 5
    for who, idx in order:
        n = idx + 1
        target = card_slot("player", n, idx) if who == "p" else card_slot("dealer", n, idx)
        face = None   # універсальна анімація: усі карти сорочкою, без значень
        for s in range(1, steps + 1):
            fl = [_fly(sprite(face), start, target, s / steps)]
            frames.append(draw_scene(d_cards, False, [{"cards": p_cards, "bet": game.hands[0].bet}], flying=fl,
                                     facedown=True))
            durs.append(45)
        (p_cards if who == "p" else d_cards).append(final_p[idx] if who == "p" else final_d[idx])
    # дилер: друга карта лежить сорочкою
    frames.append(draw_scene(d_cards, True, [{"cards": p_cards, "bet": game.hands[0].bet}], facedown=True))
    durs.append(500)
    return _to_gif(frames, durs), sum(durs) / 1000


def _confetti(n: int, seed: int) -> list[dict]:
    rnd = random.Random(seed)
    palette = [(255, 214, 80), (255, 120, 120), (120, 220, 255), (140, 255, 160), (255, 160, 255)]
    return [{"x": rnd.uniform(30, W - 30), "y0": rnd.uniform(-H, 0), "v": rnd.uniform(9, 17),
             "w": rnd.uniform(5, 10), "c": rnd.choice(palette), "coin": rnd.random() < 0.35,
             "ph": rnd.uniform(0, 6.28)} for _ in range(n)]


def _overlay(img: Image.Image, outcome: str, p: float, step: int, confetti: list[dict], text: str | None) -> Image.Image:
    """Тінь/колір, конфетті або монети та стрічка з написом. p∈[0,1] - поява стрічки."""
    layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    if outcome == "lose":
        d.rounded_rectangle([16, 16, W - 17, H - 17], radius=40, fill=(120, 0, 10, int(46 * p)))
    elif outcome == "push":
        d.rounded_rectangle([16, 16, W - 17, H - 17], radius=40, fill=(40, 70, 120, int(34 * p)))
    if outcome == "win":
        for c in confetti:
            y = c["y0"] + c["v"] * step
            if not -20 < y < H + 20:
                continue
            x = c["x"] + math.sin(step * 0.35 + c["ph"]) * 14
            if c["coin"]:
                r = c["w"] * 1.5 * abs(math.cos(step * 0.5 + c["ph"])) + 2
                d.ellipse([x - r, y - 8, x + r, y + 8], fill=(255, 208, 60, 255), outline=(176, 128, 20, 255), width=2)
            else:
                d.rectangle([x, y, x + c["w"], y + c["w"] * 1.6], fill=c["c"] + (255,))
    if p > 0:
        title, color = BANNER[outcome]
        e = _ease(min(1.0, p))
        bh = int(66 * e)
        cy = 254
        if bh > 4:
            d.rectangle([0, cy - bh // 2, W, cy + bh // 2], fill=color + (225,))
            d.rectangle([0, cy - bh // 2, W, cy - bh // 2 + 4], fill=(255, 255, 255, 200))
            d.rectangle([0, cy + bh // 2 - 4, W, cy + bh // 2], fill=(255, 255, 255, 200))
        if e > 0.7:
            size = int(38 * e)
            d.text((W // 2 + 2, cy - 9 + 2), title, font=_font(size), fill=(0, 0, 0, 140), anchor="mm")
            d.text((W // 2, cy - 9), title, font=_font(size), fill=(255, 255, 255, 255), anchor="mm")
            if text:
                d.text((W // 2, cy + 19), text, font=_font(16), fill=(255, 255, 255, 235), anchor="mm")
    return Image.alpha_composite(img, layer)


def _pieces() -> list[tuple[Image.Image, int, int]]:
    """Сорочка карти, порізана на шматки (кеш): (картинка, зсув x, зсув y)."""
    return _pieces_cached()


@lru_cache(maxsize=1)
def _pieces_cached() -> list[tuple[Image.Image, int, int]]:
    back, out = _card_back(), []
    cols, rows = 6, 8
    pw, ph = CARD_W // cols, CARD_H // rows
    for r in range(rows):
        for c in range(cols):
            out.append((back.crop((c * pw, r * ph, (c + 1) * pw, (r + 1) * ph)), c * pw, r * ph))
    return out


@lru_cache(maxsize=1)
def _big_pieces() -> list[tuple[Image.Image, int, int]]:
    """Великі уламки (3×4) на додачу до дрібних: сорочка карти у два масштаби дає «густіший» вибух."""
    back, out = _card_back(), []
    for r in range(4):
        for c in range(3):
            out.append((back.crop((c * 32, r * 33, (c + 1) * 32, (r + 1) * 33)), c * 32, r * 33))
    return out


def _glow(d: ImageDraw.ImageDraw, cx: float, cy: float, r: float, color: tuple, alpha: int, layers: int = 5) -> None:
    """М'яке світіння з кількох концентричних кіл."""
    for i in range(layers):
        k = 1 - i / layers
        rr = r * k
        d.ellipse([cx - rr, cy - rr, cx + rr, cy + rr], fill=color + (int(alpha * (1 - k * 0.55) / layers * 2.2),))


def _scorch(slots: list[tuple[int, int]], k: float = 1.0) -> Image.Image:
    """Обпалена пляма на сукні в місці вибуху (лишається після нього)."""
    layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    for sx, sy in slots:
        cx, cy = sx + CARD_W / 2, sy + CARD_H / 2
        for r, al in ((95, 70), (70, 90), (45, 110)):
            d.ellipse([cx - r * k, cy - r * k * 0.8, cx + r * k, cy + r * k * 0.8], fill=(10, 6, 4, int(al * k)))
    return layer.filter(ImageFilter.GaussianBlur(9))


def _explosion(slots: list[tuple[int, int]], t: float, seed: int = 11) -> Image.Image:
    """Величезний вибух карт у позиціях slots; t∈[0,1].

    Для кожної карти (з невеликою затримкою, щоб вибухи йшли серією): сліпучий спалах, вогняна куля, промені,
    три ударні хвилі, дим, велика хмара уламків, іскри з хвостами та вуглинки, що падають.
    """
    layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    layer.alpha_composite(_scorch(slots, min(1.0, t * 2.2)))
    for n, (sx, sy) in enumerate(slots):
        tl = max(0.0, min(1.0, t * 1.3 - n * 0.07))      # місцевий час цього вибуху
        if tl <= 0:
            continue
        rnd = random.Random(seed + n)
        cx, cy = sx + CARD_W / 2, sy + CARD_H / 2
        fade = max(0.0, 1 - max(0.0, tl - 0.55) / 0.45)
        # дим
        for _ in range(9):
            a, dist = rnd.uniform(0, 6.28), rnd.uniform(10, 90) * tl
            r = 30 + 95 * tl * rnd.uniform(0.6, 1.2)
            x, y = cx + math.cos(a) * dist, cy + math.sin(a) * dist - 45 * tl
            d.ellipse([x - r, y - r, x + r, y + r], fill=(55, 48, 48, int(110 * max(0.0, 1 - tl) * min(1.0, tl * 5))))
        # промені
        if tl < 0.6:
            k = tl / 0.6
            for i in range(16):
                a = i * 6.2832 / 16 + tl * 1.4
                half = 0.09
                ln = (120 + 330 * k) * (1.0 if i % 2 else 0.6)
                d.polygon([(cx, cy), (cx + math.cos(a - half) * ln, cy + math.sin(a - half) * ln),
                           (cx + math.cos(a + half) * ln, cy + math.sin(a + half) * ln)],
                          fill=(255, 225, 130, int(150 * (1 - k))))
        # вогняна куля та сліпучий спалах
        if tl < 0.5:
            k = tl / 0.5
            _glow(d, cx, cy, 60 + 210 * k, (255, 110, 20), int(230 * (1 - k)))
            _glow(d, cx, cy, 40 + 140 * k, (255, 200, 70), int(255 * (1 - k)))
            _glow(d, cx, cy, 20 + 80 * k, (255, 255, 240), int(255 * (1 - k * k)))
        # ударні хвилі (три кільця з різною швидкістю)
        for j, (speed, width, col) in enumerate(((1.0, 12, (255, 240, 190)), (0.75, 8, (255, 170, 70)),
                                                  (0.55, 5, (255, 255, 255)))):
            k = tl / 0.8
            if k < 1:
                r = 20 + 360 * speed * _ease(k)
                d.ellipse([cx - r, cy - r, cx + r, cy + r], outline=col + (int(240 * (1 - k)),),
                          width=max(1, int(width * (1 - k))))
        # уламки: дрібні й великі, летять до країв екрана
        for pieces, spd in ((_pieces(), (18, 42)), (_big_pieces(), (10, 26))):
            for piece, ox, oy in pieces:
                px, py = sx + ox + piece.width / 2, sy + oy + piece.height / 2
                dx, dy = px - cx, py - cy
                norm = math.hypot(dx, dy) or 1.0
                speed = rnd.uniform(*spd)
                vx, vy = dx / norm * speed + rnd.uniform(-4, 4), dy / norm * speed - rnd.uniform(6, 20)
                tt = tl * 12
                x, y = px + vx * tt, py + vy * tt + 0.5 * 2.0 * tt * tt
                rot = rnd.uniform(-1, 1) * 1100 * tl
                spr = piece.rotate(rot, expand=True, resample=Image.BICUBIC)
                if fade < 1:
                    spr.putalpha(spr.getchannel("A").point(lambda a, f=fade: int(a * f)))
                if fade > 0:
                    layer.alpha_composite(spr, (int(x - spr.width / 2), int(y - spr.height / 2)))
        # іскри з хвостами (три кольори, летять далеко)
        for _ in range(60):
            a, v = rnd.uniform(0, 6.28), rnd.uniform(140, 520)
            g = 90 * tl * tl
            x1, y1 = cx + math.cos(a) * v * tl, cy + math.sin(a) * v * tl + g
            t0 = max(0.0, tl - 0.1)
            x0, y0 = cx + math.cos(a) * v * t0, cy + math.sin(a) * v * t0 + 90 * t0 * t0
            col = rnd.choice([(255, 240, 150), (255, 160, 50), (255, 255, 255), (255, 90, 30)])
            d.line([(x0, y0), (x1, y1)], fill=col + (int(255 * (1 - tl)),), width=max(1, int(5 * (1 - tl))))
        # вуглинки, що повільно падають
        for _ in range(30):
            a, v = rnd.uniform(0, 6.28), rnd.uniform(30, 190)
            x = cx + math.cos(a) * v * tl + math.sin(tl * 9 + a) * 6
            y = cy + math.sin(a) * v * tl * 0.8 + 140 * tl * tl
            r = 3.5 * (1 - tl) + 1
            d.ellipse([x - r, y - r, x + r, y + r], fill=(255, 190 + int(rnd.uniform(0, 60)), 70, int(255 * (1 - tl))))
    return layer


def finish_animation(game, banner_text: str | None = None, hold_ms: int = 3500) -> tuple[io.BytesIO, float]:
    """Універсальний фінал без жодних значень на картах (однакова картинка для будь-яких комбінацій).

    Перемога: карти дилера вибухають. Поразка: вибухають карти гравця. Нічия: стрічка без вибуху.
    banner_text - необов'язковий підпис під заголовком (у боті не передається: суми не показуємо).
    """
    n_h = len(game.hands)
    hands = [{"cards": list(h.cards), "bet": h.bet} for h in game.hands]
    dealer = list(game.dealer)
    outcome = game.outcome
    d_slots = [card_slot("dealer", len(dealer), i) for i in range(len(dealer))]
    p_slots = [card_slot("player", len(h["cards"]), i, n_h, hi) for hi, h in enumerate(hands)
               for i in range(len(h["cards"]))]
    frames, durs = [], []

    def scene(dl, hs):
        return draw_scene(dl, False, hs, active=None, facedown=True)

    full = scene(dealer, hands)
    frames.append(full)
    durs.append(600)
    confetti = _confetti(46, seed=7)
    rnd_shake = random.Random(5)
    steps = 22
    for s in range(steps):                                    # вибух (лише при перемозі/поразці)
        t = (s + 1) / steps
        if outcome == "win":
            base, slots = scene([], hands), d_slots
        elif outcome == "lose":
            base, slots = scene(dealer, [{"cards": [], "bet": h["bet"]} for h in hands]), p_slots
        else:
            base, slots = full, []
        if slots:
            base = Image.alpha_composite(base, _explosion(slots, t))
        frame = _overlay(base, outcome, min(1.0, max(0.0, (s - 4) / 5)), s, confetti, banner_text)
        if slots:
            if s < 2:                                         # білий спалах на весь екран
                flash = Image.new("RGBA", frame.size, (255, 250, 230, 190 if s == 0 else 90))
                frame = Image.alpha_composite(frame, flash)
            if s < 10:                                        # сильний струс і «удар» масштабом
                amp = 22 * (1 - s / 10)
                dx, dy = rnd_shake.uniform(-amp, amp), rnd_shake.uniform(-amp, amp)
                z = 1 + 0.07 * max(0.0, 1 - s / 6)
                frame = frame.transform(frame.size, Image.AFFINE,
                                        (1 / z, 0, W / 2 - W / 2 / z - dx, 0, 1 / z, H / 2 - H / 2 / z - dy))
        frames.append(frame)
        durs.append(50)
    # завершальні кадри: стрічка тримається, конфетті падає / тінь
    if outcome == "win":
        base = scene([], hands)
    elif outcome == "lose":
        base = scene(dealer, [{"cards": [], "bet": h["bet"]} for h in hands])
    else:
        base = full
    if outcome != "push":
        base = Image.alpha_composite(base, _scorch(d_slots if outcome == "win" else p_slots))
    for s in range(steps, steps + (8 if outcome == "win" else 2)):
        frames.append(_overlay(base, outcome, 1.0, s, confetti, banner_text))
        durs.append(70)
    durs[-1] = hold_ms
    return _to_gif(frames, durs), sum(durs) / 1000
