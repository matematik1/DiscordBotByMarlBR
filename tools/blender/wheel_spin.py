"""
Генератор GIF для колеса фортуни (Blender 4.2+ / 5.x, рушій Eevee).

Одна універсальна анімація без результату: колесо з'являється, робить замах назад,
сильно розкручується, крутиться на повній швидкості (стрілка клацає по кілочках) і в кінці
вибухає спалахом, ніколи не зупиняючись на призі. Сам виграш бот показує в embed після GIF.

Колесо: 8 об'ємних трикутних секторів (по одному на лот), на кожному іконка типу призу:
  1 монета · 2 монети · 3 монети (джекпот) · XP · XP×2 · звичайний пак · преміум-пак.
Суми й шанси в GIF не показуються, тому їх можна змінювати в utils/config.py (WHEEL_PRIZES)
без повторного рендеру.

Запуск (з кореня репозиторію), потрібні `pip install bpy numpy pillow` та ffmpeg:
    python tools/blender/wheel_spin.py
або через Blender:
    blender -b -P tools/blender/wheel_spin.py -- --out assets/wheel

Параметри: --out <тека>, --work <тека кадрів>, --fast, --frame N (один кадр PNG для налагодження),
--blend файл.blend (зберегти сцену для ручного доопрацювання).
"""
import math
import os
import subprocess
import sys

import bpy
import bmesh
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont
from mathutils import Vector

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from pack_open import (  # noqa: E402  (спільні функції: текстури, матеріали, спрайти)
    SRC, grid, lin, load_rgba, make_coin, make_glow_texture, make_rays_texture, mat_flat, mat_sprite,
    mat_textured, new_image, smooth, sprite, srgb, ease_out_back, ease_out_cubic,
)

FPS = 24
FRAMES = 96
RES_X, RES_Y = 600, 400
ORTHO = 23.5
N = 8                    # кількість секторів
STEP = 360.0 / N
R_OUT, R_IN, H = 6.0, 1.45, 0.5

# Хронологія (кадри)
T_POP = 12               # колесо з'являється
T_WIND = 21              # кінець замаху назад
T_FAST = 40              # кінець розгону
T_BURST = 74             # початок фіналу: колесо розкручується ще сильніше і вибухає спалахом
V_MAX = 21.0             # градусів за кадр на повній швидкості

# Сектори: (іконка, кількість, колір)
SECTORS = [
    ("coin", 1, (232, 160, 30)),
    ("xp", 1, (120, 72, 214)),
    ("coin", 2, (205, 112, 24)),
    ("pack", 0, (36, 116, 220)),
    ("coin", 3, (244, 204, 46)),
    ("xp", 2, (88, 52, 176)),
    ("coin", 1, (232, 160, 30)),
    ("pack", 1, (196, 36, 72)),
]


# ------------------------------------------------------------------ іконки (Pillow)
def font(size):
    for p in ("/usr/share/fonts/opentype/inter/Inter-Bold.otf", "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
              "C:/Windows/Fonts/arialbd.ttf", "/System/Library/Fonts/Supplemental/Arial Bold.ttf"):
        if os.path.exists(p):
            return ImageFont.truetype(p, size)
    return ImageFont.load_default()


def to_pil(arr):
    return Image.fromarray((np.flipud(np.clip(arr, 0, 1)) * 255).astype(np.uint8), "RGBA")


def from_pil(img):
    return np.flipud(np.asarray(img.convert("RGBA"), dtype=np.float32) / 255.0)


def shadowed(layer, blur=10, off=(0, 8), alpha=0.55):
    """Шар з м'якою тінню під ним."""
    sh = Image.new("RGBA", layer.size, (0, 0, 0, 0))
    a = layer.split()[3].point(lambda v: int(v * alpha))
    sh.paste((0, 0, 0, 255), off, a)
    sh = sh.filter(ImageFilter.GaussianBlur(blur))
    return Image.alpha_composite(sh, layer)


def coin_icon(n, S=512):
    coin = to_pil(make_coin())
    layer = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    spots = {1: [(0.5, 0.5, 0.78)],
             2: [(0.34, 0.60, 0.58), (0.66, 0.40, 0.58)],
             3: [(0.30, 0.62, 0.50), (0.70, 0.62, 0.50), (0.50, 0.32, 0.50)]}[n]
    for cx, cy, sz in spots:
        d = int(S * sz)
        c = coin.resize((d, d), Image.LANCZOS)
        layer.alpha_composite(shadowed(c, 6, (0, 5), 0.5), (int(cx * S - d / 2), int((1 - cy) * S - d / 2)))
    return layer


def star4(draw, cx, cy, r, fill):
    pts = []
    for i in range(8):
        a = math.pi / 4 * i - math.pi / 2
        rr = r if i % 2 == 0 else r * 0.28
        pts.append((cx + rr * math.cos(a), cy + rr * math.sin(a)))
    draw.polygon(pts, fill=fill)


def xp_icon(n, S=512):
    layer = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    spots = [(0.5, 0.5, 0.40)] if n == 1 else [(0.38, 0.40, 0.31), (0.62, 0.62, 0.31)]
    for cx, cy, rr in spots:
        cx, cy, rr = cx * S, cy * S, rr * S
        d.ellipse((cx - rr, cy - rr, cx + rr, cy + rr), fill=(24, 36, 92, 255), outline=(150, 230, 255, 255), width=int(rr * 0.12))
        d.ellipse((cx - rr * 0.8, cy - rr * 0.8, cx + rr * 0.8, cy + rr * 0.8), fill=(46, 92, 190, 255))
        f = font(int(rr * 0.95))
        d.text((cx, cy + rr * 0.04), "XP", font=f, fill=(255, 255, 255, 255), anchor="mm")
    star4(d, S * 0.80, S * 0.22, S * 0.11, (255, 245, 170, 255))
    star4(d, S * 0.22, S * 0.80, S * 0.07, (255, 245, 170, 255))
    return shadowed(layer, 7, (0, 6), 0.5)


def pack_icon(premium, S=512):
    logo = to_pil(load_rgba(os.path.join(SRC, "dota.png"), (200, 200)))
    layer = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    w, h = int(S * 0.52), int(S * 0.74)
    x0, y0 = (S - w) // 2, (S - h) // 2
    body = (255, 214, 90) if premium else (225, 232, 245)
    edge = (120, 70, 10) if premium else (40, 60, 110)
    d.rounded_rectangle((x0, y0, x0 + w, y0 + h), radius=18, fill=body + (255,), outline=edge + (255,), width=8)
    for y in (y0, y0 + h - 34):   # зазублені краї паку
        d.rectangle((x0, y, x0 + w, y + 34), fill=tuple(int(c * 0.82) for c in body) + (255,))
        for i in range(0, w, 14):
            d.line((x0 + i, y + 2, x0 + i, y + 32), fill=edge + (150,), width=3)
    face = (196, 36, 72) if premium else (36, 90, 190)
    d.rounded_rectangle((x0 + 18, y0 + 52, x0 + w - 18, y0 + h - 52), radius=14, fill=face + (255,))
    layer.alpha_composite(logo, ((S - 200) // 2, (S - 200) // 2))
    if premium:
        star4(d, x0 + w - 6, y0 + 10, S * 0.11, (255, 255, 220, 255))
        star4(d, x0 + 12, y0 + h - 24, S * 0.07, (255, 255, 220, 255))
    return shadowed(layer.rotate(-8, resample=Image.BICUBIC), 8, (0, 7), 0.55)


def make_icon(kind, n):
    return {"coin": lambda: coin_icon(n), "xp": lambda: xp_icon(n), "pack": lambda: pack_icon(bool(n))}[kind]()


# ------------------------------------------------------------------ геометрія
def pol(ang_deg, r):
    """Точка за кутом (за годинниковою від +Y) і радіусом."""
    a = math.radians(ang_deg)
    return (r * math.sin(a), r * math.cos(a))


def make_wedge(name, mat, half=STEP / 2 - 0.9, h=H):
    outer = [pol(-half + 2 * half * i / 10, R_OUT) for i in range(11)]
    poly = [pol(-half * 0.55, R_IN)] + outer + [pol(half * 0.55, R_IN)]
    bm = bmesh.new()
    bot = [bm.verts.new((x, y, 0)) for x, y in poly]
    top = [bm.verts.new((x, y, h)) for x, y in poly]
    bm.faces.new(top)
    bm.faces.new(bot[::-1])
    for i in range(len(poly)):
        j = (i + 1) % len(poly)
        bm.faces.new((bot[i], bot[j], top[j], top[i]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    o = bpy.data.objects.new(name, me)
    bpy.context.collection.objects.link(o)
    o.data.materials.append(mat)
    bev = o.modifiers.new("Bevel", "BEVEL")
    bev.width, bev.segments, bev.limit_method = 0.07, 2, "ANGLE"
    for p in me.polygons:
        p.use_smooth = False
    return o


def mat_wedge(name, color):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    b = m.node_tree.nodes["Principled BSDF"]
    c = (*srgb(color), 1)
    b.inputs["Base Color"].default_value = c
    b.inputs["Metallic"].default_value = 0.25
    b.inputs["Roughness"].default_value = 0.22
    b.inputs["Emission Color"].default_value = c
    b.inputs["Emission Strength"].default_value = 0.1
    return m


def mat_bulb(name):
    """Лампочка: яскравість = альфа кольору об'єкта (анімується ключами)."""
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    em = nt.nodes.new("ShaderNodeEmission")
    em.inputs["Color"].default_value = (1.0, 0.86, 0.45, 1)
    info = nt.nodes.new("ShaderNodeObjectInfo")
    mul = nt.nodes.new("ShaderNodeMath")
    mul.operation = "MULTIPLY"
    mul.inputs[1].default_value = 9.0
    nt.links.new(info.outputs["Alpha"], mul.inputs[0])
    nt.links.new(mul.outputs[0], em.inputs["Strength"])
    nt.links.new(em.outputs[0], out.inputs["Surface"])
    return m


def smooth_obj(o):
    for p in o.data.polygons:
        p.use_smooth = True


def add_prim(kind, name, loc, mat, parent=None, **kw):
    getattr(bpy.ops.mesh, kind)(location=loc, **kw)
    o = bpy.context.active_object
    o.name = name
    o.data.materials.append(mat)
    smooth_obj(o)
    if parent:
        o.parent = parent
    return o


def key(obj, path, frame, value, index=-1):
    setattr(obj, path, value)
    obj.keyframe_insert(path, frame=frame, index=index)


# ------------------------------------------------------------------ сцена
def build_scene():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    sc = bpy.context.scene
    bpy.context.preferences.edit.keyframe_new_interpolation_type = "LINEAR"

    bpy.ops.object.empty_add(location=(0, 0, 0))
    rig = bpy.context.active_object          # обертається: сектори, обід, кілочки, лампочки
    rig.name = "WheelRig"
    bpy.ops.object.empty_add(location=(0, 0, 0))
    body = bpy.context.active_object         # весь корпус (масштаб при появі)
    body.name = "WheelBody"
    rig.parent = body

    gold = mat_flat("Gold", (232, 176, 58), metallic=1.0, rough=0.22)
    dark = mat_flat("Dark", (22, 20, 34), metallic=0.6, rough=0.4)
    red = mat_flat("Red", (210, 30, 52), metallic=0.5, rough=0.3)
    bulb_mat = mat_bulb("Bulb")

    # основа під секторами й обід
    add_prim("primitive_cylinder_add", "Base", (0, 0, -0.1), dark, rig, radius=R_OUT + 0.55, depth=0.4, vertices=64)
    rim = add_prim("primitive_torus_add", "Rim", (0, 0, 0.25), gold, rig, major_radius=R_OUT + 0.45, minor_radius=0.38,
                   major_segments=72, minor_segments=14)
    rim.scale = (1, 1, 1.15)

    # сектори + іконки
    for i, (kind, n, col) in enumerate(SECTORS):
        mat = mat_wedge(f"Sector{i}", col)
        w = make_wedge(f"Sector{i}", mat)
        w.rotation_euler = (0, 0, -math.radians(i * STEP))
        w.parent = rig
        img = new_image(f"Icon{i}", from_pil(make_icon(kind, n)))
        im = bpy.data.materials.new(f"IconMat{i}")
        im.use_nodes = True
        nt = im.node_tree
        nt.nodes.clear()
        out = nt.nodes.new("ShaderNodeOutputMaterial")
        tex = nt.nodes.new("ShaderNodeTexImage")
        tex.image = img
        bs = nt.nodes.new("ShaderNodeBsdfPrincipled")
        bs.inputs["Roughness"].default_value = 0.4
        bs.inputs["Emission Strength"].default_value = 0.35
        nt.links.new(tex.outputs["Color"], bs.inputs["Base Color"])
        nt.links.new(tex.outputs["Color"], bs.inputs["Emission Color"])
        nt.links.new(tex.outputs["Alpha"], bs.inputs["Alpha"])
        nt.links.new(bs.outputs["BSDF"], out.inputs["Surface"])
        try:
            im.surface_render_method = "BLENDED"
        except Exception:
            pass
        bpy.ops.mesh.primitive_plane_add(size=2, location=(0, 0, 0))
        ic = bpy.context.active_object
        ic.name = f"Icon{i}"
        ic.data.materials.append(im)
        ic.scale = (1.45, 1.45, 1)
        ang = -math.radians(i * STEP)
        ic.location = (4.1 * math.sin(-ang), 4.1 * math.cos(-ang), H + 0.02)
        ic.rotation_euler = (0, 0, ang)
        ic.visible_shadow = False
        ic.parent = rig

    # хаб із логотипом
    add_prim("primitive_cylinder_add", "Hub", (0, 0, H / 2 + 0.2), gold, rig, radius=1.5, depth=H + 0.4, vertices=48)
    logo = new_image("Logo", np.flipud(from_pil(Image.fromarray(
        (np.flipud(load_rgba(os.path.join(SRC, "dota.png"), (256, 256))) * 255).astype(np.uint8), "RGBA"))))
    logo_mat = mat_textured("LogoMat", logo, (255, 200, 80), metallic=0.3, rough=0.4, emit_scale=0.0)
    lg = sprite("LogoPlane", logo_mat, (0, 0, H + 0.42), (1.05, 1.05), rig)
    lg.visible_shadow = False
    lg.color = (1, 1, 1, 0.35)

    # кілочки між секторами й лампочки
    bulbs = []
    for i in range(N):
        a = math.radians(i * STEP + STEP / 2)
        p = add_prim("primitive_cone_add", f"Peg{i}", ((R_OUT + 0.62) * math.sin(a), (R_OUT + 0.62) * math.cos(a), 0.3),
                     gold, rig, radius1=0.2, radius2=0.04, depth=0.8, vertices=16)
        p.rotation_euler = (math.radians(-90), 0, -a)   # вістря назовні
    for j in range(2 * N):
        a = math.radians(j * STEP / 2 + STEP / 4)
        b = add_prim("primitive_uv_sphere_add", f"Bulb{j}", ((R_OUT + 0.45) * math.sin(a), (R_OUT + 0.45) * math.cos(a), 0.66),
                     bulb_mat, rig, radius=0.17, segments=12, ring_count=8)
        b.visible_shadow = False
        bulbs.append(b)

    # стрілка (не обертається): ось у (0, 7.55)
    bpy.ops.object.empty_add(location=(0, 7.55, 1.0))
    pivot = bpy.context.active_object
    pivot.name = "PointerPivot"
    mesh = bpy.data.meshes.new("Pointer")
    bm = bmesh.new()
    pts = [(-0.75, 0.0), (0.75, 0.0), (0.0, -2.0)]
    top = [bm.verts.new((x, y, 0.35)) for x, y in pts]
    bot = [bm.verts.new((x, y, -0.35)) for x, y in pts]
    bm.faces.new(top[::-1])
    bm.faces.new(bot)
    for i in range(3):
        j = (i + 1) % 3
        bm.faces.new((bot[i], bot[j], top[j], top[i]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    bm.to_mesh(mesh)
    bm.free()
    ptr = bpy.data.objects.new("Pointer", mesh)
    bpy.context.collection.objects.link(ptr)
    ptr.data.materials.append(red)
    bv = ptr.modifiers.new("Bevel", "BEVEL")
    bv.width, bv.segments = 0.08, 2
    ptr.parent = pivot
    add_prim("primitive_uv_sphere_add", "PointerKnob", (0, 7.55, 1.0), gold, None, radius=0.6, segments=24, ring_count=12)

    # промені, ореол і спалах
    glow = make_glow_texture()
    rays = make_rays_texture(512, 16)
    aura = sprite("Aura", mat_sprite("Aura", glow, (255, 190, 70), 0.0), (0, 0, -2), (10.5, 10.5))
    aura.color = (1, 1, 1, 0.55)
    rays_o = sprite("Rays", mat_sprite("Rays", rays, (255, 210, 110), 0.2), (0, 0, -1.5), (13, 13))
    rays_o.color = (1, 1, 1, 0.0)
    flash = sprite("Flash", mat_sprite("Flash", glow, (255, 235, 170), 0.65), (0, 0.4, 8), (16, 16))
    flash.color = (1, 1, 1, 0.0)

    # світло
    bpy.ops.object.light_add(type="SUN", location=(-6, 8, 20))
    sun = bpy.context.active_object
    sun.rotation_euler = (math.radians(28), math.radians(-18), 0)
    sun.data.energy = 2.0
    bpy.ops.object.light_add(type="AREA", location=(5, -6, 14))
    fill = bpy.context.active_object
    fill.data.energy = 1100
    fill.data.size = 12
    fill.data.color = (1.0, 0.93, 0.85)

    # камера: ортографічна зверху, зсунута вгору (враховує стрілку)
    bpy.ops.object.camera_add(location=(0, 0.8, 30))
    cam = bpy.context.active_object
    cam.data.type = "ORTHO"
    cam.data.ortho_scale = ORTHO
    sc.camera = cam

    # світ: темний фон для камери
    w = bpy.data.worlds.new("W")
    sc.world = w
    w.use_nodes = True
    nt = w.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputWorld")
    lp = nt.nodes.new("ShaderNodeLightPath")
    bg_cam = nt.nodes.new("ShaderNodeBackground")
    bg_cam.inputs["Color"].default_value = (0.0035, 0.0035, 0.007, 1)
    bg_env = nt.nodes.new("ShaderNodeBackground")
    bg_env.inputs["Color"].default_value = (0.35, 0.38, 0.5, 1)
    bg_env.inputs["Strength"].default_value = 0.45
    mix = nt.nodes.new("ShaderNodeMixShader")
    nt.links.new(lp.outputs["Is Camera Ray"], mix.inputs["Fac"])
    nt.links.new(bg_env.outputs[0], mix.inputs[1])
    nt.links.new(bg_cam.outputs[0], mix.inputs[2])
    nt.links.new(mix.outputs[0], out.inputs["Surface"])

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
    # розмиття руху (Eevee Next, Blender 4.5+/5.x); якщо недоступне, колесо просто крутиться чітко
    for attr, val in (("use_motion_blur", True), ("motion_blur_shutter", 0.85)):
        try:
            setattr(r, attr, val)
        except Exception:
            pass
    try:
        sc.eevee.motion_blur_steps = 6
    except Exception:
        pass
    return dict(sc=sc, rig=rig, body=body, pivot=pivot, bulbs=bulbs, aura=aura, rays=rays_o, flash=flash)


# ------------------------------------------------------------------ анімація
def speed(f):
    """Кутова швидкість (градусів за кадр, за годинниковою) на кадрі f."""
    if f < T_POP:
        return 0.0
    if f < T_WIND:                      # замах назад
        p = (f - T_POP) / (T_WIND - T_POP)
        return -2.2 * math.sin(p * math.pi)
    if f < T_FAST:                      # різкий розгін
        p = (f - T_WIND) / (T_FAST - T_WIND)
        return V_MAX * p ** 1.6
    if f < T_BURST:
        return V_MAX
    # фінал: ще сильніше розкручування, колесо не зупиняється
    return V_MAX * (1 + 0.25 * min((f - T_BURST) / 14, 1.0))


def animate(S):
    sc, rig, body, pivot = S["sc"], S["rig"], S["body"], S["pivot"]
    angle = 0.0
    for f in range(1, FRAMES + 1):
        angle += speed(f)
        v = speed(f)
        key(rig, "rotation_euler", f, (0, 0, -math.radians(angle)), 2)

        # поява корпусу
        s = max(ease_out_back(min((f - 1) / (T_POP - 1), 1.0)), 0.001)
        bp = smooth((f - T_BURST) / 16)
        s *= 1 + 0.18 * bp                   # колесо роздувається перед вибухом
        body.location = (0.18 * bp * math.sin(f * 5.1), 0.18 * bp * math.cos(f * 4.3), 0)
        body.keyframe_insert("location", frame=f)
        body.scale = (s, s, s)
        body.keyframe_insert("scale", frame=f)

        # стрілка клацає по кілочках: phi = кут кілочка відносно стрілки (градуси)
        phi = ((angle + STEP / 2 + STEP / 2) % STEP) - STEP / 2
        W = 9.0
        if phi < 0:
            tilt = min(1.0, (phi + W) / W) if phi > -W else 0.0
        else:
            tilt = max(0.0, 1.0 - phi / (W * 0.35))
        damp = 1.0 if abs(v) < 6 else 0.35   # на великій швидкості стрілка просто трясеться
        tilt = tilt * damp
        key(pivot, "rotation_euler", f, (0, 0, math.radians(30) * tilt), 2)

        # лампочки миготять по черзі, швидше при розгоні
        period = 4 if abs(v) < 12 else 2
        for j, b in enumerate(S["bulbs"]):
            on = ((f // period) + j) % 2 == 0 if f >= T_POP else False
            b.color = (1, 1, 1, 1.0 if on else 0.12)
            b.keyframe_insert("color", index=3, frame=f)

        # ореол/промені розгораються разом зі швидкістю, в кінці спалах
        sp = min(abs(v) / V_MAX, 1.0)
        bp = smooth((f - T_BURST) / 16)
        S["rays"].color = (1, 1, 1, min(0.28 * sp + 0.5 * bp, 0.9))
        S["rays"].keyframe_insert("color", index=3, frame=f)
        S["rays"].rotation_euler = (0, 0, math.radians(f * 1.6))
        S["rays"].keyframe_insert("rotation_euler", index=2, frame=f)
        S["aura"].color = (1, 1, 1, 0.35 + 0.35 * sp)
        S["aura"].keyframe_insert("color", index=3, frame=f)
        fl = smooth((f - (T_BURST + 6)) / 14)
        S["flash"].scale = (16 * (0.6 + 0.9 * fl), 16 * (0.6 + 0.9 * fl), 1)
        S["flash"].keyframe_insert("scale", frame=f)
        S["flash"].color = (1, 1, 1, fl)
        S["flash"].keyframe_insert("color", index=3, frame=f)


def render_frames(S, outdir, fast, chunk=None):
    sc = S["sc"]
    os.makedirs(outdir, exist_ok=True)
    if chunk:
        sc.frame_start, sc.frame_end = (int(x) for x in chunk.split(","))
    sc.render.filepath = os.path.join(outdir, "f_")
    if fast:
        sc.eevee.taa_render_samples = 6
    bpy.ops.render.render(animation=True)


def make_gif(frames_dir, out_path, max_mb=7.0):
    """GIF через ffmpeg зі своєю палітрою; без повторів (loop -1): застигає на останньому кадрі."""
    for colors, fps, dither in ((128, FPS, "bayer:bayer_scale=4"), (96, FPS, "bayer:bayer_scale=5"),
                                (64, 20, "bayer:bayer_scale=5"), (48, 16, "none")):
        vf = (f"fps={fps},scale={RES_X}:-1:flags=lanczos,split[a][b];"
              f"[a]palettegen=max_colors={colors}:stats_mode=full[p];"
              f"[b][p]paletteuse=dither={dither}:diff_mode=rectangle")
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-framerate", str(FPS),
                        "-i", os.path.join(frames_dir, "f_%04d.png"), "-filter_complex", vf,
                        "-loop", "-1", out_path], check=True)
        size = os.path.getsize(out_path) / 1e6
        print(f"  GIF {os.path.basename(out_path)}: {size:.2f} МБ ({colors} кольорів, {fps} fps)")
        if size <= max_mb:
            return size
    return size


def parse_args():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else sys.argv[1:]
    opts = dict(out=os.path.join(HERE, "..", "..", "assets", "wheel"), work="/tmp/wheel_work",
                fast=False, frame=None, blend=None, chunk=None)
    i = 0
    while i < len(argv):
        a = argv[i]
        if a == "--fast":
            opts["fast"] = True
        elif a in ("--out", "--work", "--frame", "--blend", "--chunk"):
            opts[a[2:]] = argv[i + 1]
            i += 1
        i += 1
    return opts


def main():
    o = parse_args()
    S = build_scene()
    animate(S)
    fdir = os.path.join(o["work"], "wheel")
    if o["blend"]:
        bpy.ops.wm.save_as_mainfile(filepath=o["blend"])
    if o["frame"]:
        S["sc"].frame_set(int(o["frame"]))
        os.makedirs(fdir, exist_ok=True)
        S["sc"].render.filepath = os.path.join(fdir, f"debug_{o['frame']}.png")
        bpy.ops.render.render(write_still=True)
        return
    if o["chunk"]:
        render_frames(S, fdir, o["fast"], o["chunk"])
        return
    if "--" not in sys.argv:
        # Eevee без GPU інколи падає посеред анімації: рендеримо шматками по 20 кадрів у окремих процесах
        for a in range(1, FRAMES + 1, 20):
            b = min(a + 19, FRAMES)
            for attempt in range(4):
                if all(os.path.exists(os.path.join(fdir, f"f_{i:04d}.png")) for i in range(a, b + 1)):
                    break
                subprocess.run([sys.executable, os.path.abspath(__file__), "--work", o["work"], "--chunk", f"{a},{b}"]
                               + (["--fast"] if o["fast"] else []))
    else:
        render_frames(S, fdir, o["fast"])
    os.makedirs(o["out"], exist_ok=True)
    make_gif(fdir, os.path.join(o["out"], "spin.gif"))


if __name__ == "__main__":
    main()
