"""
Генератор анімації відкриття паку карток (Blender 4.2+ / 5.x, рушій Eevee).

Що робить скрипт:
  1. відкриває src/pack.blend (основа пака, відривна верхня частина, три картки);
  2. робить UV-розгортку (планарну зверху, одну спільну для основи та верхівки,
     щоб логотип «переходив» через лінію відриву);
  3. малює текстури (пак, картки, монети, спалахи) через numpy та накладає
     src/dota.png і src/rewards_coins.png;
  4. будує матеріали, світло, камеру та анімацію;
  5. рендерить кадри PNG і збирає GIF через ffmpeg (палітра, до 8 МБ).

Запуск (з кореня репозиторію):
    blender -b -P tools/blender/pack_open.py -- --rarity all
або з pip-модулем bpy:
    python tools/blender/pack_open.py --rarity legendary --fast

Параметри:
    --rarity  common|rare|epic|legendary|mythic|default|all  (можна кілька через кому)
    --out     тека для готових GIF (за замовчуванням assets/pack_open)
    --work    тека для кадрів і текстур (за замовчуванням /tmp/pack_open_work)
    --fast    швидкий чернетковий рендер (менше семплів, кожен 2-й кадр лише для перегляду)
    --frame N відрендерити лише один кадр N у PNG (для налагодження)
    --blend   зберегти налаштовану сцену в .blend (для ручного доопрацювання)
"""
import math
import os
import random
import subprocess
import sys

import bpy
import numpy as np
from mathutils import Matrix, Vector

# ------------------------------------------------------------------ налаштування
HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(HERE, "src")
FPS = 24
FRAMES = 120            # 5 секунд
RES_X, RES_Y = 600, 400  # ширина 600 px — ліміт бота
ORTHO = 22.0            # ширина кадру у «метрах» сцени

# Кольори рідкостей збігаються з utils/cards/data.py (RARITY_COLOR).
# k — сила спалаху/світіння, coins — скільки монет вилітає, rays — яскравість променів.
RARITIES = {
    "common":    dict(color=(160, 170, 180), k=0.60, coins=8,  rays=0.35),
    "rare":      dict(color=(70, 140, 255),  k=0.85, coins=11, rays=0.55),
    "epic":      dict(color=(170, 80, 255),  k=1.05, coins=15, rays=0.75),
    "legendary": dict(color=(255, 190, 40),  k=1.30, coins=22, rays=1.00),
    "mythic":    dict(color=(255, 60, 100),  k=1.65, coins=30, rays=1.25),
    "default":   dict(color=(255, 200, 80),  k=1.00, coins=14, rays=0.70),
}

# Ключові кадри сцени
T_APPEAR = 12   # пак «влітає»
T_TEAR = 52     # момент відриву верхівки і спалаху
T_END_SHAKE = T_TEAR


# ------------------------------------------------------------------ допоміжні функції
def smooth(x):
    x = min(max(x, 0.0), 1.0)
    return x * x * (3 - 2 * x)


def ease_out_back(x, s=1.9):
    x = min(max(x, 0.0), 1.0) - 1
    return 1 + (s + 1) * x ** 3 + s * x ** 2


def ease_out_cubic(x):
    x = min(max(x, 0.0), 1.0)
    return 1 - (1 - x) ** 3


def lin(a, b, t):
    return a + (b - a) * t


def srgb(c):
    return tuple(v / 255.0 for v in c)


# ------------------------------------------------------------------ текстури (numpy)
def new_image(name, arr, colorspace="sRGB"):
    """Створити Blender-зображення з масиву (h, w, 4), рядки знизу догори."""
    h, w = arr.shape[:2]
    img = bpy.data.images.new(name, w, h, alpha=True)
    img.colorspace_settings.name = colorspace  # спершу простір кольору, потім пікселі
    img.pixels.foreach_set(np.ascontiguousarray(np.clip(arr, 0, 1), dtype=np.float32).ravel())
    img.update()
    img.pack()
    return img


def load_rgba(path, size=None):
    """Прочитати PNG як масив (h, w, 4), рядки знизу догори (як у Blender)."""
    img = bpy.data.images.load(path)
    if size:
        img.scale(*size)
    w, h = img.size
    arr = np.empty(w * h * 4, dtype=np.float32)
    img.pixels.foreach_get(arr)
    bpy.data.images.remove(img)
    return arr.reshape(h, w, 4)


def paste(dst, src, x, y):
    """Накласти src (з альфою) на dst з лівим нижнім кутом у (x, y)."""
    h, w = src.shape[:2]
    H, W = dst.shape[:2]
    x0, y0 = max(x, 0), max(y, 0)
    x1, y1 = min(x + w, W), min(y + h, H)
    if x1 <= x0 or y1 <= y0:
        return
    s = src[y0 - y:y1 - y, x0 - x:x1 - x]
    d = dst[y0:y1, x0:x1]
    a = s[..., 3:4]
    d[..., :3] = s[..., :3] * a + d[..., :3] * (1 - a)
    d[..., 3:4] = a + d[..., 3:4] * (1 - a)


def grid(w, h):
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    return xx, yy


def rounded_mask(w, h, r, inset=0):
    """Маска прямокутника із закругленими кутами (1 всередині)."""
    xx, yy = grid(w, h)
    cx = np.clip(xx, inset + r, w - 1 - inset - r)
    cy = np.clip(yy, inset + r, h - 1 - inset - r)
    d = np.hypot(xx - cx, yy - cy)
    return np.clip(r + 0.5 - d, 0, 1)


def disc(size, radius, soft=1.5):
    xx, yy = grid(size, size)
    d = np.hypot(xx - size / 2, yy - size / 2)
    return np.clip((radius - d) / soft + 0.5, 0, 1)


def make_coin():
    """Вирізати монету з rewards_coins.png (без п'єдесталу й тіні)."""
    full = load_rgba(os.path.join(SRC, "rewards_coins.png"))
    # у файлі PNG рядки зверху вниз, а в масиві знизу вгору: монета y∈[80,302] зверху
    H = full.shape[0]
    crop = full[H - 302:H - 80, 130:352].copy()
    h, w = crop.shape[:2]
    xx, yy = grid(w, h)
    # коло навколо центру монети: прибирає тінь і сяйво
    m = np.clip((111 - np.hypot(xx - w / 2, yy - h / 2)) / 1.5 + 0.5, 0, 1)
    crop[..., 3] *= m
    return crop


def make_logo(size):
    return load_rgba(os.path.join(SRC, "dota.png"), (size, size))


def crimp(arr, y0, y1, gold):
    """Рифлена «обжимна» смужка пака (як у фольгованих пакетів)."""
    H, W = arr.shape[:2]
    xx, yy = grid(W, y1 - y0)
    ridges = 0.5 + 0.5 * np.sin(xx * 0.55)
    band = np.zeros((y1 - y0, W, 4), np.float32)
    base = np.array(gold, np.float32)
    shade = (0.55 + 0.45 * ridges)[..., None]
    band[..., :3] = base * shade
    band[..., 3] = 1
    # дрібна «зубчаста» крайка зверху
    paste(arr, band, 0, y0)


def make_pack_texture(rar, W=770, H=1224):
    """Лицьова текстура пака: червоно-золота фольга, лого Dota, монети."""
    xx, yy = grid(W, H)
    t = yy / H                      # 0 — низ, 1 — верх
    # градієнт від темного багряного до яскравого червоного
    base = np.zeros((H, W, 4), np.float32)
    top = np.array(srgb((205, 30, 38)), np.float32)
    bot = np.array(srgb((92, 8, 18)), np.float32)
    base[..., :3] = bot + (top - bot) * (0.25 + 0.75 * t)[..., None]
    # світла «пляма» у центрі
    r = np.hypot((xx - W / 2) / W, (yy - H * 0.55) / H)
    base[..., :3] *= (1.0 + 0.55 * np.exp(-(r * 3.2) ** 2))[..., None]
    # діагональні блискучі смуги (голограма)
    stripes = 0.5 + 0.5 * np.sin((xx + yy) * 0.045)
    base[..., :3] += (0.045 * stripes)[..., None]
    # дрібний шум фольги
    rng = np.random.default_rng(7)
    base[..., :3] += rng.normal(0, 0.012, (H, W, 1)).astype(np.float32)
    base[..., 3] = 1
    gold = srgb((235, 180, 60))
    gold_dark = srgb((150, 100, 25))

    # рифлені смужки: верх (відривна частина) і низ
    top_h = int(H * 0.105)
    crimp(base, H - top_h, H, gold_dark)
    crimp(base, 0, int(H * 0.05), gold_dark)

    # лінія відриву (y=4.43 у сцені → ~13% зверху)
    ty = int(H * (1 - (6 - 4.43) / 11.98 * 1.0)) - 0
    tear_y = int(H * (4.43 - (-6.0)) / 11.98)
    base[tear_y - 3:tear_y + 3, :, :3] = gold
    # золота рамка
    inset = 26
    fr = np.zeros((H, W), np.float32)
    outer = rounded_mask(W, H, 30, inset)
    inner = rounded_mask(W, H, 24, inset + 7)
    fr = outer - inner
    for c in range(3):
        base[..., c] = base[..., c] * (1 - fr) + gold[c] * fr
    inner2 = rounded_mask(W, H, 20, inset + 16) - rounded_mask(W, H, 18, inset + 19)
    for c in range(3):
        base[..., c] = base[..., c] * (1 - inner2 * 0.8) + gold_dark[c] * inner2 * 0.8

    # емблема: темний диск, золоте кільце, логотип Dota
    cy = int(H * 0.52)
    D = 560
    ring = disc(D, D / 2) - disc(D, D / 2 - 14)
    plate = disc(D, D / 2 - 14)
    em = np.zeros((D, D, 4), np.float32)
    em[..., :3] = np.array(srgb((18, 10, 20)), np.float32)
    # підсвітка диска кольором рідкості, щоб пак «відчував» рідкість
    xxd, yyd = grid(D, D)
    rd = np.hypot(xxd - D / 2, yyd - D / 2) / (D / 2)
    glow = np.clip(1 - rd, 0, 1) ** 1.6
    em[..., :3] += glow[..., None] * np.array(srgb(rar["color"]), np.float32) * 0.28
    em[..., 3] = plate
    ringimg = np.zeros((D, D, 4), np.float32)
    ringimg[..., :3] = gold
    ringimg[..., 3] = ring
    paste(base, em, W // 2 - D // 2, cy - D // 2)
    paste(base, ringimg, W // 2 - D // 2, cy - D // 2)
    logo = make_logo(400)
    paste(base, logo, W // 2 - 200, cy - 200)

    # монети: ряд з трьох унизу + дві малі вгорі під рифленням
    coin = make_coin()
    def put_coin(cx, cyy, size):
        c = coin.copy()
        ch, cw = c.shape[:2]
        # зменшити через Blender-зображення
        tmp = bpy.data.images.new("tmp", cw, ch, alpha=True)
        tmp.pixels.foreach_set(c.ravel())
        tmp.scale(size, int(size * ch / cw))
        w2, h2 = tmp.size
        a = np.empty(w2 * h2 * 4, np.float32)
        tmp.pixels.foreach_get(a)
        bpy.data.images.remove(tmp)
        paste(base, a.reshape(h2, w2, 4), cx - w2 // 2, cyy - h2 // 2)
    put_coin(W // 2, int(H * 0.19), 150)
    put_coin(W // 2 - 175, int(H * 0.17), 96)
    put_coin(W // 2 + 175, int(H * 0.17), 96)
    put_coin(W // 2 - 255, int(H * 0.80), 70)
    put_coin(W // 2 + 255, int(H * 0.80), 70)
    # зірки навколо емблеми
    for sx, sy, s in ((120, 0.70, 9), (650, 0.70, 9), (110, 0.36, 7), (660, 0.36, 7)):
        px = np.zeros((s * 4, s * 4, 4), np.float32)
        xs, ys = grid(s * 4, s * 4)
        d = np.abs(xs - s * 2) / s + np.abs(ys - s * 2) / s
        k = np.clip(1.4 - d, 0, 1)
        px[..., :3] = gold
        px[..., 3] = k
        paste(base, px, sx - s * 2, int(H * sy) - s * 2)
    return new_image("PackFace", base)


def make_card_texture(rar, W=512, H=650):
    """Лицьовий бік картки: темна основа, рамка кольору рідкості, лого та монета."""
    xx, yy = grid(W, H)
    col = np.array(srgb(rar["color"]), np.float32)
    base = np.zeros((H, W, 4), np.float32)
    t = (yy / H)[..., None]
    base[..., :3] = np.array(srgb((14, 18, 36)), np.float32) * (0.6 + 0.8 * t)
    r = np.hypot((xx - W / 2) / W, (yy - H * 0.52) / H)
    base[..., :3] += (np.exp(-(r * 3.4) ** 2)[..., None]) * col * 0.38
    base[..., :3] += (0.04 * (0.5 + 0.5 * np.sin((xx - yy) * 0.06)))[..., None] * col
    base[..., 3] = 1
    # рамка
    outer = rounded_mask(W, H, 34)
    mid = rounded_mask(W, H, 28, 16)
    inner = rounded_mask(W, H, 22, 24)
    border = outer - mid
    gold = np.array(srgb((235, 190, 80)), np.float32)
    line = mid - inner
    for c in range(3):
        base[..., c] = base[..., c] * (1 - border) + col[c] * border
        base[..., c] = base[..., c] * (1 - line * 0.9) + gold[c] * line * 0.9
    # прозорі кути не потрібні (картка прямокутна), тому лишаємо альфу 1
    # центральний медальйон
    D = 330
    ring = disc(D, D / 2) - disc(D, D / 2 - 8)
    plate = disc(D, D / 2 - 8)
    em = np.zeros((D, D, 4), np.float32)
    em[..., :3] = np.array(srgb((10, 8, 18)), np.float32)
    em[..., 3] = plate * 0.92
    paste(base, em, W // 2 - D // 2, int(H * 0.55) - D // 2)
    rg = np.zeros((D, D, 4), np.float32)
    rg[..., :3] = col
    rg[..., 3] = ring
    paste(base, rg, W // 2 - D // 2, int(H * 0.55) - D // 2)
    paste(base, make_logo(230), W // 2 - 115, int(H * 0.55) - 115)
    # монета внизу
    coin = make_coin()
    tmp = bpy.data.images.new("tmp", coin.shape[1], coin.shape[0], alpha=True)
    tmp.pixels.foreach_set(coin.ravel())
    tmp.scale(100, 100)
    a = np.empty(100 * 100 * 4, np.float32)
    tmp.pixels.foreach_get(a)
    bpy.data.images.remove(tmp)
    paste(base, a.reshape(100, 100, 4), W // 2 - 50, int(H * 0.11))
    # смуга-банер зверху кольору рідкості
    ban = np.zeros((70, W - 100, 4), np.float32)
    ban[..., :3] = col * 0.9
    ban[..., 3] = 0.85
    ban[..., :3] *= (0.75 + 0.25 * np.linspace(0, 1, 70)[:, None, None])
    paste(base, ban, 50, H - 130)
    return new_image("CardFace", base)


def make_glow_texture(size=256):
    xx, yy = grid(size, size)
    r = np.hypot(xx - size / 2, yy - size / 2) / (size / 2)
    a = np.clip(1 - r, 0, 1) ** 2.2
    arr = np.ones((size, size, 4), np.float32)
    arr[..., :3] = a[..., None]
    arr[..., 3] = 1
    return new_image("Glow", arr, "Non-Color")


def make_rays_texture(size=512, n=14):
    xx, yy = grid(size, size)
    dx, dy = xx - size / 2, yy - size / 2
    r = np.hypot(dx, dy) / (size / 2)
    th = np.arctan2(dy, dx)
    rays = (0.5 + 0.5 * np.cos(th * n)) ** 3
    rays *= (0.6 + 0.4 * (0.5 + 0.5 * np.cos(th * 3 + 1)))
    a = rays * np.clip(1 - r, 0, 1) ** 1.3 * np.clip(r * 6, 0, 1)
    arr = np.ones((size, size, 4), np.float32)
    arr[..., :3] = a[..., None]
    return new_image("Rays", arr, "Non-Color")


# ------------------------------------------------------------------ матеріали
def mat_textured(name, image, emit_col, metallic=0.55, rough=0.32, emit_scale=1.0):
    """Матеріал з текстурою. Сила самосвітіння = альфа кольору об'єкта × emit_scale
    (анімується ключами obj.color[3]; так Eevee не перекомпілює шейдер щоразу)."""
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    tex = nt.nodes.new("ShaderNodeTexImage")
    tex.image = image
    tex.interpolation = "Linear"
    tex.extension = "EXTEND"
    mix = nt.nodes.new("ShaderNodeMix")
    mix.data_type = "RGBA"
    mix.inputs["Factor"].default_value = 0.2
    mix.inputs["B"].default_value = (*srgb(emit_col), 1)
    nt.links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
    nt.links.new(tex.outputs["Color"], mix.inputs["A"])
    nt.links.new(mix.outputs["Result"], bsdf.inputs["Emission Color"])
    bsdf.inputs["Metallic"].default_value = metallic
    bsdf.inputs["Roughness"].default_value = rough
    info = nt.nodes.new("ShaderNodeObjectInfo")
    sc_ = nt.nodes.new("ShaderNodeMath")
    sc_.operation = "MULTIPLY"
    sc_.inputs[1].default_value = emit_scale
    nt.links.new(info.outputs["Alpha"], sc_.inputs[0])
    nt.links.new(sc_.outputs[0], bsdf.inputs["Emission Strength"])
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    return m


def mat_flat(name, color, metallic=0.9, rough=0.3):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    b = m.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (*srgb(color), 1)
    b.inputs["Metallic"].default_value = metallic
    b.inputs["Roughness"].default_value = rough
    return m


def mat_sprite(name, image, color, additive_white=0.0):
    """Світловий спрайт (спалах/промені/ореол). Прозорість = альфа кольору об'єкта."""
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
    mul = nt.nodes.new("ShaderNodeMath")
    mul.operation = "MULTIPLY"
    op = nt.nodes.new("ShaderNodeObjectInfo")
    nt.links.new(tex.outputs["Color"], mul.inputs[0])
    nt.links.new(op.outputs["Alpha"], mul.inputs[1])
    clamp = nt.nodes.new("ShaderNodeClamp")
    nt.links.new(mul.outputs[0], clamp.inputs["Value"])
    em = nt.nodes.new("ShaderNodeEmission")
    c = np.array(srgb(color)) * (1 - additive_white) + additive_white
    em.inputs["Color"].default_value = (*c, 1)
    em.inputs["Strength"].default_value = 3.0
    tr = nt.nodes.new("ShaderNodeBsdfTransparent")
    mx = nt.nodes.new("ShaderNodeMixShader")
    nt.links.new(clamp.outputs[0], mx.inputs["Fac"])
    nt.links.new(tr.outputs[0], mx.inputs[1])
    nt.links.new(em.outputs[0], mx.inputs[2])
    nt.links.new(mx.outputs[0], out.inputs["Surface"])
    return m


def sprite(name, mat, loc, size=(1, 1), parent=None):
    bpy.ops.mesh.primitive_plane_add(size=2, location=loc)
    o = bpy.context.active_object
    o.name = name
    o.scale = (size[0], size[1], 1)
    o.data.materials.append(mat)
    o.visible_shadow = False
    if parent:
        o.parent = parent
    return o


# ------------------------------------------------------------------ геометрія
def center_origin(obj):
    bpy.ops.object.select_all(action="DESELECT")
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj
    bpy.ops.object.origin_set(type="ORIGIN_GEOMETRY", center="BOUNDS")


def world_bounds(objs):
    pts = [o.matrix_world @ v.co for o in objs for v in o.data.vertices]
    mn = Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts)))
    mx = Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts)))
    return mn, mx


def unwrap_planar(obj, mn, mx, slots):
    """UV-розгортка: проєкція зверху (вісь Z) на прямокутник [mn, mx].
    Верхня грань → слот 0 (текстура), бокові → 1 (золото), нижня → 2."""
    me = obj.data
    uv = me.uv_layers.get("UVMap") or me.uv_layers.new(name="UVMap")
    mw = obj.matrix_world
    nrm = mw.to_3x3()
    for poly in me.polygons:
        n = (nrm @ poly.normal).normalized()
        poly.material_index = 0 if n.z > 0.5 else (2 if n.z < -0.5 else 1)
        for li in poly.loop_indices:
            p = mw @ me.vertices[me.loops[li].vertex_index].co
            uv.data[li].uv = ((p.x - mn.x) / (mx.x - mn.x), (p.y - mn.y) / (mx.y - mn.y))
    me.materials.clear()
    for m in slots:
        me.materials.append(m)
    try:
        bpy.context.view_layer.objects.active = obj
        obj.select_set(True)
        bpy.ops.object.shade_smooth_by_angle(angle=math.radians(35))
    except Exception:
        pass


def unwrap_coin(obj, slots):
    """Монета-циліндр: верхня/нижня кришка — текстура монети, бік — золото."""
    me = obj.data
    me.materials.clear()
    for m in slots:
        me.materials.append(m)
    uv = me.uv_layers.get("UVMap") or me.uv_layers.new(name="UVMap")
    for poly in me.polygons:
        face = abs(poly.normal.z) > 0.9
        poly.material_index = 0 if face else 1
        for li in poly.loop_indices:
            co = me.vertices[me.loops[li].vertex_index].co
            uv.data[li].uv = (0.5 + co.x / 1.4, 0.5 + (co.y if poly.normal.z > 0 else co.y) / 1.4)


# ------------------------------------------------------------------ сцена
def build_scene(name, rar, work):
    bpy.ops.wm.open_mainfile(filepath=os.path.join(SRC, "pack.blend"))
    sc = bpy.context.scene
    # лишаємо тільки меші; прибираємо старі матеріали
    for m in list(bpy.data.materials):
        bpy.data.materials.remove(m)

    base = bpy.data.objects["Cube"]
    tear = bpy.data.objects["Cube.001"]
    cards = [bpy.data.objects["Cube.004"], bpy.data.objects["Cube.003"], bpy.data.objects["Cube.002"]]
    for o in [base, tear] + cards:
        o.animation_data_clear()
        o.parent = None
    for o in [base] + cards:
        center_origin(o)

    bpy.context.view_layer.update()   # оновити matrix_world після зміни початків координат
    mn, mx = world_bounds([base, tear])

    # --- текстури й матеріали
    pack_img = make_pack_texture(rar)
    card_img = make_card_texture(rar)
    coin_arr = make_coin()
    coin_img = new_image("CoinFace", coin_arr)
    glow_img = make_glow_texture()
    rays_img = make_rays_texture()

    gold = mat_flat("Gold", (225, 170, 55))
    dark_red = mat_flat("DarkRed", (90, 8, 18), metallic=0.5, rough=0.4)
    pack_mat = mat_textured("PackFoil", pack_img, rar["color"], metallic=0.3, rough=0.35)
    card_mat = mat_textured("CardFace", card_img, rar["color"], metallic=0.0, rough=0.5)
    card_edge = mat_flat("CardEdge", (230, 190, 90), metallic=0.8, rough=0.3)
    card_back = mat_flat("CardBack", (14, 18, 36), metallic=0.3, rough=0.5)
    coin_mat = mat_textured("CoinMat", coin_img, (255, 200, 80), metallic=0.4, rough=0.35)

    unwrap_planar(base, mn, mx, [pack_mat, gold, dark_red])
    unwrap_planar(tear, mn, mx, [pack_mat, gold, dark_red])
    cmn, cmx = None, None
    for c in cards:
        b0, b1 = world_bounds([c])  # без повороту й зі спільною шкалою
        unwrap_planar(c, b0, b1, [card_mat, card_edge, card_back])

    # --- ріг: все, що «живе» разом з паком, під одним порожнім об'єктом
    bpy.ops.object.empty_add(location=(0, 0, 0))
    rig = bpy.context.active_object
    rig.name = "PackRig"
    for o in [base, tear] + cards:
        wm = o.matrix_world.copy()
        o.parent = rig
        o.matrix_world = wm

    # --- спрайти світла
    col = rar["color"]
    flash_mat = mat_sprite("Flash", glow_img, col, additive_white=0.55)
    aura_mat = mat_sprite("Aura", glow_img, col)
    rays_mat = mat_sprite("Rays", rays_img, col, additive_white=0.25)
    slit_mat = mat_sprite("Slit", glow_img, col, additive_white=0.6)
    flash = sprite("Flash", flash_mat, (0, 0, 8), (1, 1))
    aura = sprite("Aura", aura_mat, (0, 0, -3), (9, 7))
    rays = sprite("Rays", rays_mat, (0, 0, -2.5), (16, 16))
    slit = sprite("Slit", slit_mat, (0, 4.43, 0.5), (4.6, 0.7), parent=rig)

    # --- світло
    bpy.ops.object.light_add(type="SUN", location=(-6, 8, 20))
    sun = bpy.context.active_object
    sun.rotation_euler = (math.radians(25), math.radians(-20), 0)
    sun.data.energy = 2.3
    bpy.ops.object.light_add(type="AREA", location=(5, -6, 14))
    fill = bpy.context.active_object
    fill.data.energy = 900
    fill.data.size = 12
    fill.data.color = (1.0, 0.92, 0.85)
    bpy.ops.object.light_add(type="POINT", location=(0, 0, 4))
    burst = bpy.context.active_object
    burst.data.color = srgb(col)
    burst.data.energy = 0
    burst.data.shadow_soft_size = 3

    # --- камера (ортографічна, дивиться вниз на пак)
    bpy.ops.object.camera_add(location=(0, 0, 30))
    cam = bpy.context.active_object
    cam.data.type = "ORTHO"
    cam.data.ortho_scale = ORTHO
    sc.camera = cam

    # --- світ: суцільний темний фон для камери, м'яке освітлення для відблисків
    w = bpy.data.worlds.new("W")
    sc.world = w
    w.use_nodes = True
    nt = w.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputWorld")
    lp = nt.nodes.new("ShaderNodeLightPath")
    bg_cam = nt.nodes.new("ShaderNodeBackground")
    bg_cam.inputs["Color"].default_value = (0.0035, 0.0035, 0.007, 1)  # ~ #0b0b12 в sRGB
    bg_env = nt.nodes.new("ShaderNodeBackground")
    bg_env.inputs["Color"].default_value = (0.35, 0.38, 0.5, 1)
    bg_env.inputs["Strength"].default_value = 0.35
    mix = nt.nodes.new("ShaderNodeMixShader")
    nt.links.new(lp.outputs["Is Camera Ray"], mix.inputs["Fac"])
    nt.links.new(bg_env.outputs[0], mix.inputs[1])
    nt.links.new(bg_cam.outputs[0], mix.inputs[2])
    nt.links.new(mix.outputs[0], out.inputs["Surface"])

    # --- рендер
    r = sc.render
    r.engine = "BLENDER_EEVEE"
    r.resolution_x, r.resolution_y, r.resolution_percentage = RES_X, RES_Y, 100
    r.fps = FPS
    r.film_transparent = False
    r.image_settings.file_format = "PNG"
    r.image_settings.color_mode = "RGB"
    sc.view_settings.view_transform = "Standard"
    sc.view_settings.look = "None"
    sc.frame_start, sc.frame_end = 1, FRAMES
    try:
        sc.eevee.use_raytracing = False
    except Exception:
        pass
    sc.eevee.taa_render_samples = 12

    return dict(sc=sc, rig=rig, base=base, tear=tear, cards=cards, flash=flash, aura=aura,
                rays=rays, slit=slit, sun=sun, burst=burst, coin_mat=coin_mat, gold=gold, base_loc=base.location.copy(),
                tear_loc=tear.location.copy(), card_locs=[c.location.copy() for c in cards])


def key(obj, path, frame, value):
    setattr(obj, path, value)
    obj.keyframe_insert(path, frame=frame)


def key_a(objs, frame, value):
    """Ключ «альфи» кольору об'єкта (керує яскравістю/прозорістю матеріалу)."""
    for o in (objs if isinstance(objs, (list, tuple)) else [objs]):
        o.color = (1, 1, 1, float(min(max(value, 0.0), 1.0)))
        o.keyframe_insert("color", index=3, frame=frame)


# ------------------------------------------------------------------ анімація
def animate(S, rar):
    sc, rig = S["sc"], S["rig"]
    base, tear, cards = S["base"], S["tear"], S["cards"]
    k = rar["k"]
    rng = random.Random(42)
    # лінійна інтерполяція ключів (кожен кадр семплується вручну)
    bpy.context.preferences.edit.keyframe_new_interpolation_type = "LINEAR"

    def pack_pose(f):
        """Поза всього пака (rig) на кадрі f: поява → тряска → вирівнювання."""
        if f <= T_APPEAR:
            p = (f - 1) / (T_APPEAR - 1)
            s = ease_out_back(p)
            rz = lin(-0.6, 0.0, ease_out_cubic(p))
            return (0, 0, 0), (0, 0, rz), max(s, 0.001)
        if f <= T_TEAR:
            p = (f - T_APPEAR) / (T_TEAR - T_APPEAR)
            amp = 0.015 + 0.16 * p ** 2.2
            rz = amp * math.sin(f * 2.1)
            lx = 0.35 * p ** 2 * math.sin(f * 2.9 + 1.0)
            ly = 0.25 * p ** 2 * math.sin(f * 3.7)
            s = 1 + 0.045 * p * math.sin(f * 1.1)
            rx = 0.10 * math.sin(f * 0.25) * (1 - p) + 0.05 * math.sin(f * 2.3) * p
            ry = 0.12 * math.sin(f * 0.18)
            return (lx, ly, 0), (rx, ry, rz), s
        # після відриву: пак плавно вирівнюється
        q = smooth((f - T_TEAR) / 8)
        rz = 0.0
        return (0, 0, 0), (0, 0, rz), 1.0 + 0.10 * math.sin(min(max((f - T_TEAR) / 10, 0), 1) * math.pi)

    # ---- основа пака та верхівка
    for f in range(1, FRAMES + 1):
        loc, rot, s = pack_pose(f)
        rig.location = loc
        rig.rotation_euler = rot
        rig.scale = (s, s, s)
        for pth in ("location", "rotation_euler", "scale"):
            rig.keyframe_insert(pth, frame=f)

        # верхівка відлітає
        tl = S["tear_loc"]
        if f <= T_TEAR:
            tear.location = tl
            tear.rotation_euler = (0, 0, 0)
            tear.scale = (1, 1, 1)
        else:
            q = (f - T_TEAR) / 22.0
            e = ease_out_cubic(q)
            tear.location = (tl.x + 4.5 * e, tl.y + 15 * e + 4 * q * q, tl.z + 4 * e)
            tear.rotation_euler = (1.6 * e, 0.8 * e, 1.1 * e)
            tear.scale = (1 + 0.2 * e,) * 3
        for pth in ("location", "rotation_euler", "scale"):
            tear.keyframe_insert(pth, frame=f)

        # основа падає вниз
        bl = S["base_loc"]
        if f <= T_TEAR + 4:
            base.location = bl
            base.rotation_euler = (0, 0, 0)
        else:
            q = (f - T_TEAR - 4) / 30.0
            e = smooth(q) * q
            base.location = (bl.x - 3 * e, bl.y - 26 * e, bl.z - 1 * e)
            base.rotation_euler = (0, 0, 0.5 * e)
        for pth in ("location", "rotation_euler"):
            base.keyframe_insert(pth, frame=f)

    # ---- картки: виїжджають, віялом розходяться, крутяться до камери
    fan_x = (-7.0, 0.0, 7.0)
    fan_rot = (0.13, 0.0, -0.13)
    for j, c in enumerate(cards):
        cl = S["card_locs"][j]
        for f in range(1, FRAMES + 1):
            loc = Vector(cl)
            rot = [0.0, 0.0, 0.0]
            sc_f = 1.0
            t0 = T_TEAR + 4 + j * 2
            if f > t0:
                a = ease_out_cubic((f - t0) / 14.0)     # виїзд з пака
                loc.y += 2.6 * a
                b = (f - (t0 + 8)) / 30.0                # розліт віялом
                eb = ease_out_back(b, 1.2) if b > 0 else 0.0
                bb = max(0.0, min(1.0, b))
                loc.x = lin(cl.x, fan_x[j], eb)
                loc.y = lin(loc.y, 0.3 - 0.35 * abs(j - 1), smooth(bb)) if b > 0 else loc.y
                loc.z = cl.z + 1.5 * smooth(bb)
                rot[2] = fan_rot[j] * smooth(bb)
                rot[1] = (1 - ease_out_cubic(bb)) * math.tau * (1 if j != 1 else -1)
                sc_f = 1 + 0.06 * smooth(bb)
                # легке «дихання» в кінці
                if b >= 1:
                    tt = f / FPS
                    loc.y += 0.14 * math.sin(tt * 2.2 + j)
                    rot[1] += 0.05 * math.sin(tt * 1.6 + j * 1.3)
                    rot[0] += 0.03 * math.sin(tt * 1.9 + j)
            c.location = loc
            c.rotation_euler = rot
            c.scale = (sc_f,) * 3 if False else (c.scale.x if False else c.scale.x, c.scale.y, c.scale.z)
            for pth in ("location", "rotation_euler"):
                c.keyframe_insert(pth, frame=f)

    # ---- спалах, промені, ореол, щілина-світіння
    for f in range(1, FRAMES + 1):
        # щілина: наростає під час тряски
        p = max(0.0, (f - 20) / (T_TEAR - 20))
        slit_v = (0.9 * min(p, 1) ** 1.6 * (0.8 + 0.2 * math.sin(f * 1.7))) if f <= T_TEAR else \
            max(0.0, 1.0 - (f - T_TEAR) / 5.0)
        key_a(S["slit"], f, slit_v * min(k, 1.4))
        # ядро спалаху
        d = f - T_TEAR
        if d < 0:
            fv, fs = 0.0, 2.0
        else:
            fv = min(1.0, (0.3 + 0.5 * k) * (1.0 if d < 2 else max(0.0, 1.0 - (d - 2) / 10.0)) ** 1.5)
            fs = 2.5 + 6.5 * ease_out_cubic(d / 10.0)
        key_a(S["flash"], f, fv)
        S["flash"].scale = (fs, fs * 0.85, 1)
        S["flash"].keyframe_insert("scale", frame=f)
        # ореол та промені за картками
        g = smooth((f - T_TEAR) / 14.0)
        pulse = 0.85 + 0.15 * math.sin(f * 0.35)
        key_a(S["aura"], f, 0.75 * k * g * pulse)
        key_a(S["rays"], f, 0.45 * rar["rays"] * g * (0.8 + 0.2 * math.sin(f * 0.5)))
        S["rays"].rotation_euler = (0, 0, f * 0.012)
        S["rays"].keyframe_insert("rotation_euler", frame=f)
        S["aura"].scale = (9 + 0.4 * math.sin(f * 0.3), 7 + 0.3 * math.sin(f * 0.3), 1)
        S["aura"].keyframe_insert("scale", frame=f)
        # точкове світло та самосвітіння пака/карток
        be = 0.0
        if d >= 0:
            be = 5000 * k * max(0.0, 1.0 - d / 24.0) ** 1.5
        S["burst"].data.energy = be
        S["burst"].data.keyframe_insert("energy", frame=f)
        shake_p = smooth((f - 12) / (T_TEAR - 12)) if f <= T_TEAR else max(0.0, 1.0 - (f - T_TEAR) / 8.0)
        key_a([base, tear], f, 0.04 + 0.55 * min(k, 1.3) * shake_p)
        card_glow = 0.2 + 0.1 * k * (1 + 0.4 * math.sin(f * 0.4)) if f > T_TEAR + 10 else 0.12
        key_a(cards, f, card_glow + (0.5 * k if 0 <= d < 4 else 0.0))

    # ---- монети-конфеті: вилітають при відриві, падають під гравітацією
    n = rar["coins"]
    coin_bpy = []
    for i in range(n):
        bpy.ops.mesh.primitive_cylinder_add(vertices=24, radius=0.7, depth=0.12, location=(0, 0, -20))
        c = bpy.context.active_object
        c.name = f"Coin{i}"
        unwrap_coin(c, [S["coin_mat"], S["gold"]])
        c.color = (1, 1, 1, 0.35)
        coin_bpy.append(c)
        vx = rng.uniform(-9.5, 9.5)
        vy = rng.uniform(7.0, 19.0)
        vz = rng.uniform(2.0, 9.0)
        spin = (rng.uniform(4, 11), rng.uniform(2, 8), rng.uniform(-4, 4))
        delay = rng.randint(0, 4)
        start = Vector((rng.uniform(-1.5, 1.5), 4.6, 1.0))
        sz = rng.uniform(0.8, 1.15)
        for f in range(1, FRAMES + 1):
            t = (f - T_TEAR - delay) / FPS
            if t < 0:
                c.location = (0, 0, -20)
                c.scale = (0.001,) * 3
            else:
                c.location = (start.x + vx * t, start.y + vy * t - 0.5 * 34 * t * t, start.z + vz * t)
                c.rotation_euler = (spin[0] * t, spin[1] * t, spin[2] * t)
                c.scale = (sz,) * 3
            for pth in ("location", "rotation_euler", "scale"):
                c.keyframe_insert(pth, frame=f)


# ------------------------------------------------------------------ рендер і GIF
def render_frames(S, outdir, fast, chunk=None):
    sc = S["sc"]
    os.makedirs(outdir, exist_ok=True)
    if chunk:   # діапазон кадрів "a,b" (кадри в порядку нумерації сцени)
        sc.frame_start, sc.frame_end = (int(x) for x in chunk.split(","))
    sc.render.filepath = os.path.join(outdir, "f_")
    if fast:
        sc.eevee.taa_render_samples = 6
    bpy.ops.render.render(animation=True)


def make_gif(frames_dir, out_path, max_mb=8.0):
    """GIF через ffmpeg із власною палітрою; якщо більше 8 МБ — зменшуємо кількість кольорів."""
    for colors, fps, dither in ((128, FPS, "bayer:bayer_scale=4"), (96, FPS, "bayer:bayer_scale=5"),
                                (64, 20, "bayer:bayer_scale=5"), (48, 16, "none")):
        vf = (f"fps={fps},scale={RES_X}:-1:flags=lanczos,split[a][b];"
              f"[a]palettegen=max_colors={colors}:stats_mode=full[p];"
              f"[b][p]paletteuse=dither={dither}:diff_mode=rectangle")
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-framerate", str(FPS),
                        "-i", os.path.join(frames_dir, "f_%04d.png"), "-filter_complex", vf,
                        "-loop", "0", out_path], check=True)
        size = os.path.getsize(out_path) / 1e6
        print(f"  GIF {os.path.basename(out_path)}: {size:.2f} МБ ({colors} кольорів, {fps} fps)")
        if size <= max_mb:
            return size
    return size


def parse_args():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else sys.argv[1:]
    opts = dict(rarity="all", out=os.path.join(HERE, "..", "..", "assets", "pack_open"),
                work="/tmp/pack_open_work", fast=False, frame=None, blend=None, chunk=None)
    i = 0
    while i < len(argv):
        a = argv[i]
        if a == "--fast":
            opts["fast"] = True
        elif a in ("--rarity", "--out", "--work", "--frame", "--blend", "--chunk"):
            opts[a[2:]] = argv[i + 1]
            i += 1
        i += 1
    return opts


def main():
    o = parse_args()
    names = list(RARITIES) if o["rarity"] == "all" else o["rarity"].split(",")
    for name in names:
        rar = RARITIES[name]
        print(f"=== {name} ===")
        S = build_scene(name, rar, o["work"])
        animate(S, rar)
        fdir = os.path.join(o["work"], name)
        if o["blend"]:
            bpy.ops.wm.save_as_mainfile(filepath=o["blend"])
        if o["frame"]:
            S["sc"].frame_set(int(o["frame"]))
            os.makedirs(fdir, exist_ok=True)
            S["sc"].render.filepath = os.path.join(fdir, f"debug_{o['frame']}.png")
            bpy.ops.render.render(write_still=True)
            continue
        if o["chunk"]:
            render_frames(S, fdir, o["fast"], o["chunk"])
            continue
        if "--" not in sys.argv:
            # Eevee на програмному OpenGL (без GPU) інколи падає посеред анімації,
            # тому рендеримо шматками по 20 кадрів у окремих процесах із повторами.
            for a in range(1, FRAMES + 1, 20):
                b = min(a + 19, FRAMES)
                for attempt in range(4):
                    if all(os.path.exists(os.path.join(fdir, f"f_{i:04d}.png")) for i in range(a, b + 1)):
                        break
                    subprocess.run([sys.executable, os.path.abspath(__file__), "--rarity", name,
                                    "--work", o["work"], "--chunk", f"{a},{b}"]
                                   + (["--fast"] if o["fast"] else []))
        else:
            render_frames(S, fdir, o["fast"])
        os.makedirs(o["out"], exist_ok=True)
        make_gif(fdir, os.path.join(o["out"], f"{name}.gif"))


if __name__ == "__main__":
    main()
