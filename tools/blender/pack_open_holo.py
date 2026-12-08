"""
Анімації відкриття паку для ГОЛО-карток (кожна рідкість має свою).

Використовує сцену й рендер із pack_open.py (той самий pack.blend), але:
  * картки й пак мають веселкову голографічну фольгу, рамку кольору рідкості,
    напис рідкості (COMMON ... LEGENDARY), зірки та значок HOLO;
  * проміння, ореол і спалах веселкові;
  * для кожної рідкості свої ефекти: ударні хвилі, іскри, кількість променів, тряска.

Запуск (з кореня репозиторію), потрібні `pip install bpy numpy pillow` і ffmpeg:
    python tools/blender/pack_open_holo.py --rarity all
    python tools/blender/pack_open_holo.py --rarity legendary --frame 70   # один кадр для перегляду
Результат: assets/pack_open_holo/<рідкість>.gif
"""
import colorsys
import math
import os
import random
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bpy
import numpy as np
from PIL import Image, ImageDraw, ImageFont

import pack_open as po
from pack_open import (grid, new_image, paste, rounded_mask, disc, srgb, smooth, ease_out_cubic, lin,
                       key_a, sprite, make_coin, make_logo)

po.FRAMES = 72
po.T_TEAR = 34
po.T_END_SHAKE = 34

# label — напис на картці, stars — кількість зірок, rings — ударні хвилі, sparks — іскри,
# rays_n — кількість променів, shake — множник тряски, sweep — швидкість веселкової смуги
HOLO = {
    "common":    dict(color=(160, 175, 190), k=0.75, coins=8,  rays=0.45, label="COMMON", hue=(0.52,0.62,0.25),    stars=1, rings=0, sparks=0,  rays_n=10, shake=1.0, sweep=0.5),
    "rare":      dict(color=(70, 140, 255),  k=0.95, coins=11, rays=0.65, label="RARE", hue=(0.50,0.62,0.8),      stars=2, rings=1, sparks=10, rays_n=12, shake=1.2, sweep=0.8),
    "epic":      dict(color=(170, 80, 255),  k=1.15, coins=15, rays=0.85, label="EPIC", hue=(0.70,0.88,0.8),      stars=3, rings=2, sparks=18, rays_n=16, shake=1.4, sweep=1.1),
    "mythic":    dict(color=(255, 60, 100),  k=1.65, coins=30, rays=1.25, label="MYTHIC", hue=(0.92,1.08,0.9),    stars=4, rings=3, sparks=26, rays_n=20, shake=2.0, sweep=1.6),
    "legendary": dict(color=(255, 190, 40),  k=1.40, coins=24, rays=1.10, label="LEGENDARY", hue=(0.0,1.0,0.8), stars=5, rings=3, sparks=36, rays_n=24, shake=1.6, sweep=1.3),
}
po.RARITIES.update(HOLO)

# Варіант рендеру: holo | premium | premium_holo (задається --variant)
VARIANT = "holo"
OUT_DIRS = {"holo": "pack_open_holo", "premium": "pack_open_premium", "premium_holo": "pack_open_premium_holo"}
GOLD_HUE = (0.09, 0.15, 0.7)


def is_premium():
    return VARIANT.startswith("premium")


def is_holo():
    return VARIANT.endswith("holo")


FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"


def font(size):
    try:
        return ImageFont.truetype(FONT, size)
    except OSError:
        return ImageFont.load_default()


def pil_arr(img):
    """PIL RGBA -> масив Blender (рядки знизу догори)."""
    return np.asarray(img.convert("RGBA"), np.float32)[::-1] / 255.0


def rainbow(x, sat=0.85, val=1.0):
    """x: масив 0..1 -> RGB веселка."""
    h = (x % 1.0) * 6.0
    i = np.floor(h).astype(int) % 6
    f = h - np.floor(h)
    p, q, t = val * (1 - sat), val * (1 - sat * f), val * (1 - sat * (1 - f))
    r = np.choose(i, [val, q, p, p, t, val])
    g = np.choose(i, [t, val, val, q, p, p])
    b = np.choose(i, [p, p, t, val, val, q])
    return np.stack([r, g, b], -1).astype(np.float32)


def star_poly(cx, cy, r, n=5, inner=0.45):
    pts = []
    for i in range(n * 2):
        a = -math.pi / 2 + i * math.pi / n
        rr = r if i % 2 == 0 else r * inner
        pts.append((cx + rr * math.cos(a), cy + rr * math.sin(a)))
    return pts


def holo_foil(W, H, seed, strength=0.4):
    """Веселкова діагональна фольга + дрібні блискітки: масив (h, w, 3) і маска блискіток."""
    xx, yy = grid(W, H)
    rng = np.random.default_rng(seed)
    warp = 0.06 * np.sin(xx * 0.03) + 0.05 * np.sin(yy * 0.025)
    band = rainbow(((xx + yy * 0.8) / (W * 1.1)) + warp)
    sp = (rng.random((H, W)) > 0.9985).astype(np.float32)
    return band * strength, sp


def make_card_texture(rar, W=512, H=650):
    """Голо-картка: рамка й банер кольору рідкості, напис, зірки, значок HOLO, веселкова фольга."""
    col = np.array(srgb(rar["color"]), np.float32)
    xx, yy = grid(W, H)
    base = np.zeros((H, W, 4), np.float32)
    t = (yy / H)[..., None]
    base[..., :3] = np.array(srgb((14, 18, 36)), np.float32) * (0.6 + 0.8 * t)
    r = np.hypot((xx - W / 2) / W, (yy - H * 0.52) / H)
    base[..., :3] += (np.exp(-(r * 3.2) ** 2)[..., None]) * col * 0.5
    if is_holo():
        foil, sp = holo_foil(W, H, 3, 0.42)
        base[..., :3] += foil
        base[..., :3] += sp[..., None] * 0.9
    if is_premium():   # преміум: чорно-золота основа з ромбовою сіткою
        lat = (np.abs(((xx + yy) % 46) - 23) < 1.3) | (np.abs(((xx - yy) % 46) - 23) < 1.3)
        base[..., :3] = base[..., :3] * 0.55 + lat[..., None] * np.array(srgb((120, 90, 25)), np.float32) * 0.5
    base[..., 3] = 1
    # товста подвійна рамка кольору рідкості
    outer, mid = rounded_mask(W, H, 34), rounded_mask(W, H, 26, 20)
    inner = rounded_mask(W, H, 20, 28)
    border, line = outer - mid, mid - inner
    gold = np.array(srgb((250, 235, 170)), np.float32)
    if is_premium():   # золота зовнішня рамка, рідкість лишається у внутрішній лінії та банері
        outer_gold = np.array(srgb((10, 8, 14)), np.float32)   # чорна обводка картки (як чорний пак)
        for c in range(3):
            base[..., c] = base[..., c] * (1 - border) + outer_gold[c] * border
        col_line = col
        gold = col_line * 0.6 + 0.4
    else:
        for c in range(3):
            base[..., c] = base[..., c] * (1 - border) + col[c] * border
        base[..., c] = base[..., c] * (1 - line * 0.95) + gold[c] * line * 0.95
    # медальйон з логотипом
    D = 300
    cy = int(H * 0.50)
    em = np.zeros((D, D, 4), np.float32)
    em[..., :3] = np.array(srgb((10, 8, 18)), np.float32)
    em[..., 3] = disc(D, D / 2 - 8) * 0.9
    paste(base, em, W // 2 - D // 2, cy - D // 2)
    rg = np.zeros((D, D, 4), np.float32)
    rg[..., :3] = col
    rg[..., 3] = disc(D, D / 2) - disc(D, D / 2 - 9)
    paste(base, rg, W // 2 - D // 2, cy - D // 2)
    paste(base, make_logo(210), W // 2 - 105, cy - 105)
    # банер із написом (PIL) + зірки + значок HOLO
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    c8 = tuple(int(v) for v in rar["color"])
    d.rounded_rectangle((44, 46, W - 44, 118), 18, fill=(*[int(v * 0.55) for v in c8], 235), outline=(255, 245, 200, 255), width=4)
    f = font(46)
    tw = d.textlength(rar["label"], font=f)
    d.text(((W - tw) / 2, 52), rar["label"], font=f, fill=(255, 255, 255, 255), stroke_width=2, stroke_fill=(0, 0, 0, 200))
    n = rar["stars"]
    for i in range(n):
        cx = W / 2 + (i - (n - 1) / 2) * 62
        d.polygon(star_poly(cx, H - 150, 27), fill=(255, 225, 90, 255), outline=(120, 70, 0, 255))
    if is_holo():
        d.rounded_rectangle((W / 2 - 62, H - 112, W / 2 + 62, H - 66), 12, fill=(255, 255, 255, 235))
        f2 = font(34)
        tw = d.textlength("HOLO", font=f2)
        d.text((W / 2 - tw / 2, H - 109), "HOLO", font=f2, fill=(90, 30, 160, 255))
    if is_premium():   # ромби-«діаманти» по кутах
        for cx, cy2 in ((70, 160), (W - 70, 160), (70, H - 70), (W - 70, H - 70)):
            d.polygon([(cx, cy2 - 22), (cx + 16, cy2), (cx, cy2 + 22), (cx - 16, cy2)], fill=(150, 235, 255, 255), outline=(255, 255, 255, 255))
    ov = pil_arr(img)
    paste(base, ov, 0, 0)
    return new_image("CardFace", base)


def make_pack_texture(rar, W=770, H=1224):
    """Голо-пак: оригінальний пак + веселкова фольга + табличка рідкості (без монет не обходимося, лишаємо оригінал)."""
    neutral = dict(rar, color=(235, 190, 80))   # пак не видає рідкість кольором
    orig = po._orig_pack_texture(neutral, W, H)
    arr = np.empty(W * H * 4, np.float32)
    orig.pixels.foreach_get(arr)
    arr = arr.reshape(H, W, 4)
    if is_premium():
        # перефарбувати червону фольгу в чорно-золоту: «червоність» -> темна основа з ромбовою сіткою
        xx, yy = grid(W, H)
        red = np.clip((arr[..., 0] - np.maximum(arr[..., 1], arr[..., 2])) * 3.0, 0, 1)[..., None]
        lat = ((np.abs(((xx + yy) % 60) - 30) < 1.6) | (np.abs(((xx - yy) % 60) - 30) < 1.6))[..., None]
        dark = np.array(srgb((16, 12, 22)), np.float32) * (0.7 + 0.6 * (yy / H))[..., None]
        dark = dark + lat * np.array(srgb((150, 110, 30)), np.float32) * 0.5
        arr[..., :3] = arr[..., :3] * (1 - red) + dark * red
    if is_holo() and is_premium():
        foil, sp = holo_foil(W, H, 11, 0.5 if not is_premium() else 0.07)
        lum = arr[..., :3].mean(-1, keepdims=True)
        arr[..., :3] = arr[..., :3] * (0.85 if not is_premium() else 1.0) + foil * (0.6 + lum)
        arr[..., :3] += sp[..., None]
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    if is_premium():
        # напис PREMIUM і діамант (рідкість НЕ показуємо: вона відкривається лише на картках)
        y0 = int(H * 0.17)
        d.rounded_rectangle((110, y0, W - 110, y0 + 100), 26, fill=(14, 10, 22, 245), outline=(240, 190, 70, 255), width=7)
        f = font(64)
        tw = d.textlength("PREMIUM", font=f)
        d.text(((W - tw) / 2, y0 + 12), "PREMIUM", font=f, fill=(250, 215, 110, 255), stroke_width=2, stroke_fill=(60, 35, 0, 255))
        for cx, cy2 in ((W // 2 - 250, int(H * 0.30)), (W // 2 + 250, int(H * 0.30))):
            d.polygon([(cx, cy2 - 40), (cx + 28, cy2), (cx, cy2 + 40), (cx - 28, cy2)], fill=(150, 235, 255, 255), outline=(255, 255, 255, 255))
    paste(arr, pil_arr(img), 0, 0)
    if is_premium():   # логотип по центру (як у звичайного паку), поверх перефарбування
        paste(arr, make_logo(400), W // 2 - 200, int(H * 0.52) - 200)
    arr[..., 3] = 1
    po.bpy.data.images.remove(orig)
    return new_image("PackFace", arr)


def hue_band(x, hue):
    """Веселка в межах діапазону відтінків рідкості (трикутна хвиля, щоб кольори зациклювались)."""
    if is_premium() and not is_holo():
        # звичайний преміум: ефекти одного кольору рідкості (не золото)
        h0 = colorsys.rgb_to_hsv(*[c / 255 for c in po._CUR["color"]])[0]
        hue = (h0 - 0.015, h0 + 0.015, 0.85)
    a, b, sat = hue
    tri = np.abs(((x % 1.0) * 2) - 1)
    if abs(b - a) >= 1.0:
        return rainbow(x, sat)
    return rainbow(a + (b - a) * tri, sat)


def make_rainbow_sprite(kind, size=512, n=14):
    """RGBA-спрайти: промені / ореол / ударна хвиля з веселковим кольором (колір у RGB, маска в альфі)."""
    xx, yy = grid(size, size)
    dx, dy = xx - size / 2, yy - size / 2
    r = np.hypot(dx, dy) / (size / 2)
    th = np.arctan2(dy, dx)
    arr = np.ones((size, size, 4), np.float32)
    if kind == "rays":
        m = ((0.5 + 0.5 * np.cos(th * n)) ** 3) * (0.6 + 0.4 * (0.5 + 0.5 * np.cos(th * 3 + 1)))
        m *= np.clip(1 - r, 0, 1) ** 1.3 * np.clip(r * 6, 0, 1)
        arr[..., :3] = hue_band(th / (2 * math.pi) * 2 + r * 0.6, po._CUR['hue'])
    elif kind == "ring":
        m = np.exp(-((r - 0.8) / 0.07) ** 2)
        arr[..., :3] = hue_band(th / (2 * math.pi) * 3, po._CUR['hue'])
    else:  # glow
        m = np.clip(1 - r, 0, 1) ** 2.2
        arr[..., :3] = hue_band(r * 1.5 + 0.1, po._CUR['hue'])
    arr[..., 3] = np.clip(m, 0, 1)
    return new_image("Sp_" + kind, arr)


def rainbow_sprite_mat(name, image):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    try:
        m.surface_render_method = "BLENDED"
    except Exception:
        pass
    nt = m.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    tex = nt.nodes.new("ShaderNodeTexImage")
    tex.image = image
    op = nt.nodes.new("ShaderNodeObjectInfo")
    mul = nt.nodes.new("ShaderNodeMath")
    mul.operation = "MULTIPLY"
    nt.links.new(tex.outputs["Alpha"], mul.inputs[0])
    nt.links.new(op.outputs["Alpha"], mul.inputs[1])
    cl = nt.nodes.new("ShaderNodeClamp")
    nt.links.new(mul.outputs[0], cl.inputs["Value"])
    em = nt.nodes.new("ShaderNodeEmission")
    em.inputs["Strength"].default_value = 3.2
    nt.links.new(tex.outputs["Color"], em.inputs["Color"])
    tr = nt.nodes.new("ShaderNodeBsdfTransparent")
    mx = nt.nodes.new("ShaderNodeMixShader")
    nt.links.new(cl.outputs[0], mx.inputs["Fac"])
    nt.links.new(tr.outputs[0], mx.inputs[1])
    nt.links.new(em.outputs[0], mx.inputs[2])
    nt.links.new(mx.outputs[0], out.inputs["Surface"])
    return m


def mat_sprite_rainbow(name, image, color, additive_white=0.0):
    """Підміна mat_sprite: веселковий спрайт з RGB-зображення (колір рідкості лишається у ядрі спалаху)."""
    base = po._orig_mat_sprite(name, image, color, additive_white)
    if name in ("Rays", "Aura") and (is_holo() or is_premium()):
        kind = "rays" if name == "Rays" else "glow"
        return rainbow_sprite_mat(name, make_rainbow_sprite(kind, n=po._CUR["rays_n"]))
    return base


def mat_textured_wrap(name, image, emit_col, **kw):
    """Пак світиться нейтральним золотом (не кольором рідкості), преміум-пак темніший."""
    if name == "PackFoil":
        emit_col = (235, 190, 80)
        if is_premium():
            kw["emit_scale"] = 0.45
    return mat_card_holo(name, image, emit_col, **kw) if is_holo() else po._orig_mat_textured(name, image, emit_col, **kw)


def mat_card_holo(name, image, emit_col, **kw):
    """Матеріал голо-картки: той самий, що в pack_open, але з веселковою смугою, що біжить по картці."""
    m = po._orig_mat_textured(name, image, emit_col, **kw)
    if name != "CardFace":
        return m
    nt = m.node_tree
    bsdf = next(n for n in nt.nodes if n.type == "BSDF_PRINCIPLED")
    uv = nt.nodes.new("ShaderNodeTexCoord")
    mp = nt.nodes.new("ShaderNodeMapping")
    mp.name = "HoloMap"
    bd = nt.nodes.new("ShaderNodeTexImage")
    bd.image = make_band_image()
    bd.extension = "REPEAT"
    nt.links.new(uv.outputs["UV"], mp.inputs["Vector"])
    nt.links.new(mp.outputs["Vector"], bd.inputs["Vector"])
    mix = nt.nodes.new("ShaderNodeMix")
    mix.data_type = "RGBA"
    mix.inputs["Factor"].default_value = 0.55
    tex = next(n for n in nt.nodes if n.type == "TEX_IMAGE" and n.image and n.image.name.startswith("CardFace"))
    nt.links.new(tex.outputs["Color"], mix.inputs["A"])
    nt.links.new(bd.outputs["Color"], mix.inputs["B"])
    nt.links.new(mix.outputs["Result"], bsdf.inputs["Emission Color"])
    return m


def make_band_image(size=512):
    xx, yy = grid(size, size)
    arr = np.ones((size, size, 4), np.float32)
    arr[..., :3] = rainbow(((xx + yy) / size) % 1.0, 0.7)
    return new_image("HoloBand", arr)


def extras(S, rar, name):
    """Ефекти за рідкістю: веселкова смуга по картках, ударні хвилі, іскри."""
    F, T = po.FRAMES, po.T_TEAR
    rng = random.Random(len(name))
    # смуга: зсув текстури по кадрах
    for c in S["cards"]:
        mat = c.data.materials[0]
        mp = mat.node_tree.nodes.get("HoloMap")
        if mp:
            for f in range(1, F + 1):
                mp.inputs["Location"].default_value = (f * rar["sweep"] * 0.02, f * rar["sweep"] * 0.013, 0)
                mp.inputs["Location"].keyframe_insert("default_value", frame=f)
    # ударні хвилі
    if rar["rings"]:
        ring_img = make_rainbow_sprite("ring")
        rmat = rainbow_sprite_mat("Ring", ring_img)
        for i in range(rar["rings"]):
            o = sprite(f"Ring{i}", rmat, (0, 0, -2), (1, 1))
            t0 = T + i * 8
            for f in range(1, F + 1):
                p = (f - t0) / 22.0
                if p < 0:
                    key_a(o, f, 0.0)
                    s = 1
                else:
                    key_a(o, f, max(0.0, 1 - p) * 0.9)
                    s = 2 + 15 * ease_out_cubic(min(p, 1.4))
                o.scale = (s, s * 0.8, 1)
                o.keyframe_insert("scale", frame=f)
    # іскри-зірочки
    if rar["sparks"]:
        gl = rainbow_sprite_mat("Spark", make_rainbow_sprite("glow", 128))
        for i in range(rar["sparks"]):
            o = sprite(f"Spark{i}", gl, (0, 0, 5), (0.3, 0.3))
            px, py = rng.uniform(-9, 9), rng.uniform(-5.5, 5.5)
            t0 = T + 6 + rng.randint(0, 28)
            sz = rng.uniform(0.25, 0.6)
            for f in range(1, F + 1):
                p = (f - t0) / 16.0
                o.location = (px, py, 5)
                if 0 <= p <= 1:
                    key_a(o, f, math.sin(p * math.pi))
                    s = sz * (0.5 + math.sin(p * math.pi))
                else:
                    key_a(o, f, 0.0)
                    s = 0.01
                o.scale = (s, s, 1)
                o.keyframe_insert("location", frame=f)
                o.keyframe_insert("scale", frame=f)


def main():
    # зберігаємо оригінали та підміняємо функції голо-версіями
    po._orig_pack_texture = po.make_pack_texture
    po._orig_mat_sprite = po.mat_sprite
    po._orig_mat_textured = po.mat_textured
    po.make_pack_texture = make_pack_texture
    po.make_card_texture = make_card_texture
    po.mat_sprite = mat_sprite_rainbow
    po.mat_textured = mat_textured_wrap
    global VARIANT
    if "--variant" in sys.argv:
        VARIANT = sys.argv[sys.argv.index("--variant") + 1]
        sys.argv = [a for i, a in enumerate(sys.argv) if not (a == "--variant" or (i and sys.argv[i - 1] == "--variant"))]
    VARIANT = os.environ.get("HOLO_VARIANT", VARIANT)
    po.mat_textured = mat_textured_wrap
    if is_premium():
        po.FRAMES, po.T_TEAR, po.T_END_SHAKE = 60, 28, 28
    o = po.parse_args()
    o["out"] = o["out"] if "--out" in sys.argv else os.path.join(po.HERE, "..", "..", "assets", OUT_DIRS[VARIANT])
    names = ([r for r in HOLO if not (is_premium() and r == "common")] if o["rarity"] == "all" else o["rarity"].split(","))
    for name in names:
        rar = dict(po.RARITIES[name])
        if is_premium():
            rar.update(coins=int(rar['coins'] * 1.5), rings=rar['rings'] + 1, sparks=rar['sparks'] + 12, k=rar['k'] * 1.1)
        po._CUR = rar
        print(f"=== holo {name} ===")
        S = po.build_scene(name, rar, o["work"])
        # довша/сильніша тряска залежно від рідкості
        po.animate(S, rar)
        extras(S, rar, name)
        fdir = os.path.join(o["work"], VARIANT + "_" + name)
        if o["blend"]:
            bpy.ops.wm.save_as_mainfile(filepath=o["blend"])
        if o["frame"]:
            S["sc"].frame_set(int(o["frame"]))
            os.makedirs(fdir, exist_ok=True)
            S["sc"].render.filepath = os.path.join(fdir, f"debug_{o['frame']}.png")
            bpy.ops.render.render(write_still=True)
            continue
        if o["chunk"]:
            po.render_frames(S, fdir, o["fast"], o["chunk"])
            continue
        for a in range(1, po.FRAMES + 1, 16):
            b = min(a + 15, po.FRAMES)
            for attempt in range(4):
                if all(os.path.exists(os.path.join(fdir, f"f_{i:04d}.png")) for i in range(a, b + 1)):
                    break
                subprocess.run([sys.executable, os.path.abspath(__file__), "--rarity", name, "--work", o["work"],
                                "--chunk", f"{a},{b}", "--out", o["out"], "--variant", VARIANT] + (["--fast"] if o["fast"] else []))
        os.makedirs(o["out"], exist_ok=True)
        po.make_gif(fdir, os.path.join(o["out"], f"{name}.gif"))


if __name__ == "__main__":
    main()
