"""Аватар у кольорах веселки (прапор ЛГБТ): горизонтальні смуги поверх фото, деталі аватара зберігаються."""
import io

from PIL import Image, ImageDraw, ImageEnhance, ImageFilter

PRIDE = [(228, 3, 3), (255, 140, 0), (255, 237, 0), (0, 128, 38), (36, 64, 142), (115, 41, 130)]
SIZE = 512


def rainbow_avatar(data: bytes | None) -> io.BytesIO:
    """PNG 512×512. data=None (аватар не завантажився): просто веселка із заглушкою."""
    if data:
        base = Image.open(io.BytesIO(data)).convert("RGB").resize((SIZE, SIZE), Image.LANCZOS)
    else:
        base = Image.new("RGB", (SIZE, SIZE), (70, 70, 80))
    stripes = Image.new("RGB", (SIZE, SIZE))
    d = ImageDraw.Draw(stripes)
    step = SIZE / len(PRIDE)
    for i, color in enumerate(PRIDE):
        d.rectangle([0, round(i * step), SIZE, round((i + 1) * step)], fill=color)
    stripes = stripes.filter(ImageFilter.GaussianBlur(3))        # м'які межі смуг
    # Половина аватара + половина веселки: смуги яскраві, а обличчя й деталі лишаються впізнаваними
    result = ImageEnhance.Brightness(Image.blend(base, stripes, 0.5)).enhance(1.12)
    buf = io.BytesIO()
    result.save(buf, "PNG")
    buf.seek(0)
    return buf
