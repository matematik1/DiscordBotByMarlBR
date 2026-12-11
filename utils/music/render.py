"""Картка «Сейчас играет» (Pillow): розмита обкладинка як фон, велика обкладинка зліва, назва, виконавець, джерело."""
import io
import os
from functools import lru_cache
from typing import Optional

import aiohttp
from PIL import Image, ImageDraw, ImageFilter, ImageFont, ImageOps

from utils.config import PROFILE_FONT_DIR
from .queue import Track, format_duration
from .sources import SOURCE_LABELS

W, H = 920, 300
COVER = 236
TEXT, DIM = (244, 244, 248), (176, 180, 195)
SOURCE_COLORS = {"youtube": (255, 52, 52), "soundcloud": (255, 110, 20), "spotify": (30, 215, 96), "yandex": (255, 204, 0)}
MAX_COVER_BYTES = 6 * 1024 * 1024

_FONTS = {"bold": ("DejaVuSans-Bold.ttf", "arialbd.ttf", "LiberationSans-Bold.ttf"),
          "regular": ("DejaVuSans.ttf", "arial.ttf", "LiberationSans-Regular.ttf")}


@lru_cache(maxsize=32)
def _font(size: int, bold: bool = False) -> ImageFont.ImageFont:
    kind = "bold" if bold else "regular"
    for name in (os.path.join(PROFILE_FONT_DIR, _FONTS[kind][0]), *_FONTS[kind][1:]):
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            continue
    return ImageFont.load_default(size)


def _clip(draw: ImageDraw.ImageDraw, text: str, font, max_w: int) -> str:
    if draw.textlength(text, font=font) <= max_w:
        return text
    while text and draw.textlength(text + "…", font=font) > max_w:
        text = text[:-1]
    return text + "…"


def _wrap(draw, text: str, font, max_w: int, lines: int) -> list:
    """Переносить текст на кілька рядків по словах; останній рядок скорочується через «…»."""
    words, out, cur = text.split(), [], ""
    for w in words:
        trial = f"{cur} {w}".strip()
        if draw.textlength(trial, font=font) <= max_w or not cur:
            cur = trial
        else:
            out.append(cur)
            cur = w
    out.append(cur)
    if len(out) > lines:
        out = out[:lines]
        out[-1] = _clip(draw, out[-1] + "…", font, max_w)
    return [_clip(draw, line, font, max_w) for line in out]


def _fallback_cover(color: tuple) -> Image.Image:
    """Обкладинка-заглушка: градієнт кольору джерела з нотою, коли картинки немає або вона не завантажилась."""
    img = Image.new("RGB", (COVER, COVER))
    d = ImageDraw.Draw(img)
    dark = tuple(int(c * 0.25) for c in color)
    for y in range(COVER):
        r = y / (COVER - 1)
        d.line([(0, y), (COVER, y)], fill=tuple(int(a * (1 - r) + b * r) for a, b in zip(color, dark)))
    # нота малюється фігурами: у вбудованому шрифті немає символу ♪
    cx, cy, w = COVER // 2, COVER // 2, (255, 255, 255)
    d.ellipse([cx - 52, cy + 20, cx - 12, cy + 50], fill=w)
    d.ellipse([cx + 22, cy + 8, cx + 62, cy + 38], fill=w)
    d.rectangle([cx - 20, cy - 54, cx - 12, cy + 36], fill=w)
    d.rectangle([cx + 54, cy - 66, cx + 62, cy + 24], fill=w)
    d.polygon([(cx - 20, cy - 54), (cx + 62, cy - 66), (cx + 62, cy - 40), (cx - 20, cy - 28)], fill=w)
    return img


def _rounded(img: Image.Image, radius: int) -> Image.Image:
    mask = Image.new("L", img.size, 0)
    ImageDraw.Draw(mask).rounded_rectangle([0, 0, *img.size], radius, fill=255)
    out = img.convert("RGBA")
    out.putalpha(mask)
    return out


def render_now_playing(track: Track, cover_bytes: Optional[bytes] = None, queue_len: int = 0, loop: str = "off") -> bytes:
    color = SOURCE_COLORS.get(track.stream_source or track.source, (88, 101, 242))
    cover = None
    if cover_bytes:
        try:
            cover = ImageOps.fit(Image.open(io.BytesIO(cover_bytes)).convert("RGB"), (COVER, COVER))
        except Exception:   # битий файл або незнайомий формат: просто малюємо заглушку
            cover = None
    if cover is None:
        cover = _fallback_cover(color)

    bg = ImageOps.fit(cover, (W, H)).filter(ImageFilter.GaussianBlur(28))
    bg = Image.blend(bg, Image.new("RGB", (W, H), (14, 14, 20)), 0.72).convert("RGBA")
    d = ImageDraw.Draw(bg)

    # тінь і обкладинка
    shadow = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    ImageDraw.Draw(shadow).rounded_rectangle([34, 40, 34 + COVER, 40 + COVER], 22, fill=(0, 0, 0, 150))
    bg = Image.alpha_composite(bg, shadow.filter(ImageFilter.GaussianBlur(14)))
    bg.alpha_composite(_rounded(cover, 22), (32, 32))
    d = ImageDraw.Draw(bg)

    x, max_w = 32 + COVER + 36, W - (32 + COVER + 36) - 36

    # бейдж джерела
    label = SOURCE_LABELS.get(track.stream_source or track.source, "Music").upper()
    f_badge = _font(15, True)
    bw = int(d.textlength(label, font=f_badge)) + 28
    d.rounded_rectangle([x, 36, x + bw, 64], 14, fill=color)
    d.text((x + bw / 2, 50), label, font=f_badge, fill=(15, 15, 15), anchor="mm")
    d.text((x + bw + 14, 50), "СЕЙЧАС ИГРАЕТ", font=_font(15, True), fill=DIM, anchor="lm")

    # назва (до двох рядків) і виконавець
    f_title = _font(34, True)
    y = 84
    for line in _wrap(d, track.title, f_title, max_w, 2):
        d.text((x, y), line, font=f_title, fill=TEXT)
        y += 44
    if track.artist:
        d.text((x, y + 4), _clip(d, track.artist, _font(24), max_w), font=_font(24), fill=DIM)

    # декоративний прогрес-бар із тривалістю (картка статична, живий час показує embed)
    by = H - 76
    track_bar = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    ImageDraw.Draw(track_bar).rounded_rectangle([x, by, x + max_w, by + 8], 4, fill=(255, 255, 255, 70))
    bg = Image.alpha_composite(bg, track_bar)
    d = ImageDraw.Draw(bg)
    d.rounded_rectangle([x, by, x + 34, by + 8], 4, fill=color)
    d.ellipse([x + 28, by - 4, x + 44, by + 12], fill=(255, 255, 255))
    d.text((x, by + 18), "0:00", font=_font(16), fill=DIM)
    d.text((x + max_w, by + 18), format_duration(track.duration), font=_font(16), fill=DIM, anchor="ra")

    # низ: хто замовив і скільки в черзі
    info = []
    if track.requester_name:
        info.append(f"Заказал: {track.requester_name}")
    if queue_len:
        info.append(f"В очереди: {queue_len}")
    if loop == "track":
        info.append("Повтор: трек")
    elif loop == "queue":
        info.append("Повтор: очередь")
    if info:
        d.text((x, H - 22), _clip(d, "   •   ".join(info), _font(16), max_w), font=_font(16), fill=DIM, anchor="lm")

    out = io.BytesIO()
    bg.convert("RGB").save(out, "PNG", optimize=True)
    return out.getvalue()


async def fetch_cover(session: aiohttp.ClientSession, url: Optional[str]) -> Optional[bytes]:
    """Завантажує обкладинку (https, до 6 МБ, 6 с). Будь-яка помилка дає None, і картка малює заглушку."""
    if not url or not url.startswith("https://"):
        return None
    try:
        async with session.get(url, timeout=aiohttp.ClientTimeout(total=6)) as resp:
            if resp.status != 200:
                return None
            data = await resp.content.read(MAX_COVER_BYTES + 1)
            return data if len(data) <= MAX_COVER_BYTES else None
    except Exception:
        return None
