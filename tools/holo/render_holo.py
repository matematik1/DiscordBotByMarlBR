"""Рендер голографічних карток за рідкістю (Blender/bpy, Cycles CPU).
Запуск: python render_holo.py <rarity|all> <out_dir> [frames] [samples]
Кожен кадр -> PNG, далі make_gifs.py збирає GIF з bloom-постобробкою."""
import bpy, sys, math, random, os
from mathutils import Vector

TEX = os.environ.get("CARD_TEX", "/mnt/project-files/pack_textured/textures/card_1.png")
BACK = os.environ.get("CARD_BACK", "/mnt/project-files/pack_textured/textures/card_back.png")
W, H = 600, 400

CFG = {
 "common":   dict(hue=0.5,  holo=0.2, pat="none",    bg=(0.55,0.58,0.65), ramp=[(0.9,0.9,0.95),(0.6,0.65,0.75),(0.95,0.95,1.0)], parts=0),
 "rare":     dict(hue=0.55, holo=0.55,  pat="stripes", bg=(0.1,0.35,1.0),  ramp=[(0.0,0.4,1.0),(0.2,0.9,1.0),(0.6,0.8,1.0),(0.0,0.4,1.0)], parts=14),
 "epic":     dict(hue=0.78, holo=0.8,  pat="prism",   bg=(0.6,0.15,1.0),  ramp=[(1,0.2,0.6),(0.6,0.2,1),(0.2,0.6,1),(0.2,1,0.7),(1,0.9,0.3),(1,0.2,0.6)], parts=26),
 "mythic":   dict(hue=0.95, holo=0.9,  pat="plasma",  bg=(1.0,0.1,0.25),  ramp=[(1,0.05,0.2),(1,0.4,0.0),(1,0.1,0.7),(0.5,0.0,1),(1,0.05,0.2)], parts=40),
 "legendary":dict(hue=0.13, holo=1.0,  pat="burst",   bg=(1.0,0.7,0.1),   ramp=[(1,0.75,0.1),(1,1,0.8),(1,0.4,0.2),(0.4,1,0.9),(1,0.9,0.3),(1,0.75,0.1)], parts=34),
}

def smooth(x): x=max(0,min(1,x)); return x*x*(3-2*x)

def setup(rarity):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    sc = bpy.context.scene
    sc.render.engine = 'CYCLES'
    sc.cycles.device = 'CPU'
    sc.render.resolution_x, sc.render.resolution_y = W, H
    sc.render.resolution_percentage = 100
    sc.view_settings.view_transform = 'Standard'
    sc.cycles.use_denoising = True
    sc.cycles.max_bounces = 4
    w = bpy.data.worlds.new("w"); sc.world = w; w.use_nodes = True
    w.node_tree.nodes["Background"].inputs[0].default_value = (0.01,0.01,0.02,1)
    return sc

def emission_mat(name, color, strength):
    m = bpy.data.materials.new(name); m.use_nodes = True
    nt = m.node_tree; nt.nodes.clear()
    e = nt.nodes.new("ShaderNodeEmission"); e.inputs[0].default_value = (*color,1); e.inputs[1].default_value = strength
    o = nt.nodes.new("ShaderNodeOutputMaterial"); nt.links.new(e.outputs[0], o.inputs[0])
    return m, e

def build_front(cfg, rarity):
    m = bpy.data.materials.new("front"); m.use_nodes = True
    nt = m.node_tree; N = nt.nodes; L = nt.links; N.clear()
    out = N.new("ShaderNodeOutputMaterial")
    tex = N.new("ShaderNodeTexImage"); tex.image = bpy.data.images.load(TEX)
    uv = N.new("ShaderNodeTexCoord")
    L.new(uv.outputs["UV"], tex.inputs[0])
    hs = N.new("ShaderNodeHueSaturation"); hs.inputs[0].default_value = cfg["hue"]; hs.inputs[1].default_value = 1.1
    L.new(tex.outputs[0], hs.inputs["Color"])
    bsdf = N.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Roughness"].default_value = 0.28
    bsdf.inputs["Metallic"].default_value = 0.35 if rarity != "common" else 0.0
    L.new(hs.outputs[0], bsdf.inputs["Base Color"])
    # голографічна смуга: координати об'єкта + фаза
    sep = N.new("ShaderNodeSeparateXYZ"); L.new(uv.outputs["Object"], sep.inputs[0])
    ph = N.new("ShaderNodeValue"); ph.name = "phase"; ph.outputs[0].default_value = 0
    a = N.new("ShaderNodeMath"); a.operation = 'MULTIPLY_ADD'; a.inputs[1].default_value = 0.5
    L.new(sep.outputs[0], a.inputs[0]); a.inputs[2].default_value = 0
    b = N.new("ShaderNodeMath"); b.operation = 'MULTIPLY_ADD'; b.inputs[1].default_value = 0.4
    L.new(sep.outputs[2], b.inputs[0]); L.new(a.outputs[0], b.inputs[2])
    c = N.new("ShaderNodeMath"); c.operation = 'ADD'; L.new(b.outputs[0], c.inputs[0]); L.new(ph.outputs[0], c.inputs[1])
    # шум спотворює смугу
    nz = N.new("ShaderNodeTexNoise"); nz.inputs["Scale"].default_value = 2.5; L.new(uv.outputs["Object"], nz.inputs[0])
    nzv = N.new("ShaderNodeValue"); nzv.name = "nzw"; nzv.outputs[0].default_value = 0.15
    nzm = N.new("ShaderNodeMath"); nzm.operation = 'MULTIPLY'; L.new(nz.outputs["Fac"], nzm.inputs[0]); L.new(nzv.outputs[0], nzm.inputs[1])
    d = N.new("ShaderNodeMath"); d.operation = 'ADD'; L.new(c.outputs[0], d.inputs[0]); L.new(nzm.outputs[0], d.inputs[1])
    fr = N.new("ShaderNodeMath"); fr.operation = 'FRACT'; L.new(d.outputs[0], fr.inputs[0])
    ramp = N.new("ShaderNodeValToRGB"); L.new(fr.outputs[0], ramp.inputs[0])
    el = ramp.color_ramp.elements; cols = cfg["ramp"]
    while len(el) < len(cols): el.new(0.5)
    for i, col in enumerate(cols):
        el[i].position = i/(len(cols)-1); el[i].color = (*col, 1)
    # маска-візерунок
    pat = cfg["pat"]
    if pat == "none":
        mask = N.new("ShaderNodeValue"); mask.outputs[0].default_value = 0.6; mout = mask.outputs[0]
    elif pat == "stripes":
        w = N.new("ShaderNodeTexWave"); w.inputs["Scale"].default_value = 6; w.inputs["Distortion"].default_value = 2
        L.new(uv.outputs["Object"], w.inputs[0]); mout = w.outputs["Fac"]
    elif pat == "prism":
        v = N.new("ShaderNodeTexVoronoi"); v.inputs["Scale"].default_value = 9; v.feature = 'F1'
        L.new(uv.outputs["Object"], v.inputs[0]); mout = v.outputs["Distance"]
    elif pat == "plasma":
        v = N.new("ShaderNodeTexNoise"); v.inputs["Scale"].default_value = 4; v.inputs["Detail"].default_value = 6
        L.new(uv.outputs["Object"], v.inputs[0]); mout = v.outputs["Fac"]
    else:  # burst — радіальні промені
        gr = N.new("ShaderNodeTexGradient"); gr.gradient_type = 'RADIAL'
        L.new(uv.outputs["Object"], gr.inputs[0])
        mm = N.new("ShaderNodeMath"); mm.operation = 'MULTIPLY'; mm.inputs[1].default_value = 14
        L.new(gr.outputs["Fac"], mm.inputs[0])
        sn = N.new("ShaderNodeMath"); sn.operation = 'SINE'; L.new(mm.outputs[0], sn.inputs[0])
        ab = N.new("ShaderNodeMath"); ab.operation = 'ABSOLUTE'; L.new(sn.outputs[0], ab.inputs[0]); mout = ab.outputs[0]
    mk = N.new("ShaderNodeMath"); mk.operation = 'MULTIPLY_ADD'; mk.inputs[1].default_value = 0.9; mk.inputs[2].default_value = 0.15
    L.new(mout, mk.inputs[0])
    # посилення під кутом (Layer Weight)
    lw = N.new("ShaderNodeLayerWeight"); lw.inputs["Blend"].default_value = 0.4
    fa = N.new("ShaderNodeMath"); fa.operation = 'MULTIPLY_ADD'; fa.inputs[1].default_value = 0.8; fa.inputs[2].default_value = 0.35
    L.new(lw.outputs["Facing"], fa.inputs[0])
    m1 = N.new("ShaderNodeMath"); m1.operation = 'MULTIPLY'; L.new(mk.outputs[0], m1.inputs[0]); L.new(fa.outputs[0], m1.inputs[1])
    # шторка: світловий "проблиск" (animated) — окремий вузол Value "glint"
    gl = N.new("ShaderNodeValue"); gl.name = "glint"; gl.outputs[0].default_value = 0
    sp = N.new("ShaderNodeValue"); sp.name = "holo_strength"; sp.outputs[0].default_value = cfg["holo"]
    m2 = N.new("ShaderNodeMath"); m2.operation = 'MULTIPLY'; L.new(m1.outputs[0], m2.inputs[0]); L.new(sp.outputs[0], m2.inputs[1])
    em = N.new("ShaderNodeEmission"); L.new(ramp.outputs[0], em.inputs[0]); L.new(m2.outputs[0], em.inputs[1])
    # діагональний білий проблиск
    s2 = N.new("ShaderNodeMath"); s2.operation = 'ADD'; L.new(sep.outputs[0], s2.inputs[0]); s2.inputs[1].default_value = 0
    s3 = N.new("ShaderNodeMath"); s3.operation = 'MULTIPLY_ADD'; s3.inputs[1].default_value = 0.6; L.new(sep.outputs[2], s3.inputs[0]); L.new(s2.outputs[0], s3.inputs[2])
    s4 = N.new("ShaderNodeMath"); s4.operation = 'SUBTRACT'; L.new(s3.outputs[0], s4.inputs[0]); L.new(gl.outputs[0], s4.inputs[1])
    s5 = N.new("ShaderNodeMath"); s5.operation = 'ABSOLUTE'; L.new(s4.outputs[0], s5.inputs[0])
    s6 = N.new("ShaderNodeMath"); s6.operation = 'SUBTRACT'; s6.inputs[0].default_value = 1; s5b = N.new('ShaderNodeMath'); s5b.operation='MULTIPLY'; s5b.inputs[1].default_value=9; L.new(s5.outputs[0], s5b.inputs[0]); L.new(s5b.outputs[0], s6.inputs[1])
    s7 = N.new("ShaderNodeMath"); s7.operation = 'MULTIPLY'; s7.inputs[1].default_value = 0.7; L.new(s6.outputs[0], s7.inputs[0])
    s8 = N.new("ShaderNodeMath"); s8.operation = 'MAXIMUM'; s8.inputs[1].default_value = 0; L.new(s7.outputs[0], s8.inputs[0])
    s9 = N.new("ShaderNodeMath"); s9.operation = 'POWER'; s9.inputs[1].default_value = 4; L.new(s8.outputs[0], s9.inputs[0])
    em2 = N.new("ShaderNodeEmission"); em2.inputs[0].default_value = (1,1,1,1); L.new(s9.outputs[0], em2.inputs[1])
    add1 = N.new("ShaderNodeAddShader"); L.new(bsdf.outputs[0], add1.inputs[0]); L.new(em.outputs[0], add1.inputs[1])
    add2 = N.new("ShaderNodeAddShader"); L.new(add1.outputs[0], add2.inputs[0]); L.new(em2.outputs[0], add2.inputs[1])
    L.new(add2.outputs[0], out.inputs[0])
    return m

def build_scene(rarity, cfg):
    sc = setup(rarity)
    cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam")); sc.collection.objects.link(cam); sc.camera = cam
    cam.data.lens = 50; cam.location = (0, -9.4, 0.2); cam.rotation_euler = (math.pi/2, 0, 0)
    # світло
    for nm, loc, en, col in [("k",(-4,-6,5),900,(1,1,1)),("f",(5,-5,1),350,(0.8,0.85,1)),("r",(0,4,3),500,cfg["bg"])]:
        ld = bpy.data.lights.new(nm, 'POINT'); ld.energy = en; ld.color = col
        o = bpy.data.objects.new(nm, ld); o.location = loc; sc.collection.objects.link(o)
    root = bpy.data.objects.new("card", None); sc.collection.objects.link(root)
    front = build_front(cfg, rarity)
    def plane(name, y, mat, rot):
        bpy.ops.mesh.primitive_plane_add(size=1); p = bpy.context.object; p.name = name
        p.scale = (2.6, 3.25, 1); p.rotation_euler = rot; p.location = (0, y, 0); p.data.materials.append(mat); p.parent = root
        return p
    pf = plane("front", -0.03, front, (math.pi/2, 0, 0))
    bm = bpy.data.materials.new("back"); bm.use_nodes = True
    t = bm.node_tree.nodes.new("ShaderNodeTexImage"); t.image = bpy.data.images.load(BACK)
    bm.node_tree.links.new(t.outputs[0], bm.node_tree.nodes["Principled BSDF"].inputs["Base Color"])
    bm.node_tree.nodes["Principled BSDF"].inputs["Roughness"].default_value = 0.4
    plane("back", 0.03, bm, (-math.pi/2, 0, 0))
    bpy.ops.mesh.primitive_cube_add(size=1); body = bpy.context.object; body.scale = (2.6, 0.06, 3.25); body.parent = root
    em = bpy.data.materials.new("edge"); em.use_nodes = True
    b = em.node_tree.nodes["Principled BSDF"]; b.inputs["Base Color"].default_value = (*[min(1,c*1.0) for c in cfg["bg"]],1); b.inputs["Metallic"].default_value = 1; b.inputs["Roughness"].default_value = 0.25
    body.data.materials.append(em)
    # фон-ореол
    bpy.ops.mesh.primitive_plane_add(size=1); bg = bpy.context.object; bg.name = "bgglow"
    bg.scale = (14, 9.5, 1); bg.rotation_euler = (math.pi/2, 0, 0); bg.location = (0, 3.5, 0)
    gm = bpy.data.materials.new("bgglow"); gm.use_nodes = True; nt = gm.node_tree; nt.nodes.clear()
    tc = nt.nodes.new("ShaderNodeTexCoord"); gr = nt.nodes.new("ShaderNodeTexGradient"); gr.gradient_type = 'SPHERICAL'
    mp = nt.nodes.new("ShaderNodeMapping"); mp.inputs["Location"].default_value = (-0.5,-0.5,0)
    nt.links.new(tc.outputs["UV"], mp.inputs[0]); nt.links.new(mp.outputs[0], gr.inputs[0])
    inv = nt.nodes.new("ShaderNodeMath"); inv.operation = 'SUBTRACT'; inv.inputs[0].default_value = 1; nt.links.new(gr.outputs[0], inv.inputs[1]); inv.operation='ADD'; inv.inputs[0].default_value=0
    pw = nt.nodes.new("ShaderNodeMath"); pw.operation = 'POWER'; pw.inputs[1].default_value = 2.2; nt.links.new(inv.outputs[0], pw.inputs[0])
    sv = nt.nodes.new("ShaderNodeMath"); sv.name = "bgs"; sv.operation = 'MULTIPLY'; sv.inputs[1].default_value = 0.22; nt.links.new(pw.outputs[0], sv.inputs[0])
    em_ = nt.nodes.new("ShaderNodeEmission"); em_.inputs[0].default_value = (*cfg["bg"],1); nt.links.new(sv.outputs[0], em_.inputs[1])
    o = nt.nodes.new("ShaderNodeOutputMaterial"); nt.links.new(em_.outputs[0], o.inputs[0]); bg.data.materials.append(gm)
    return sc, root, bg

def make_particles(sc, cfg, n, shape="sphere"):
    ms, _ = emission_mat("spark", (1,1,1), 6)
    # колір іскор під рідкість
    ms.node_tree.nodes[0].inputs[0].default_value = (*[min(1,c*0.4+0.6) for c in cfg["bg"]],1)
    ps = []
    for i in range(n):
        if shape == "star":
            bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=1, radius=1)
        else:
            bpy.ops.mesh.primitive_uv_sphere_add(segments=8, ring_count=6, radius=1)
        p = bpy.context.object; p.data.materials.append(ms); ps.append(p)
    return ps

def make_rays(sc, cfg, n=14):
    mat, _ = emission_mat("ray", cfg["bg"], 0.7)
    rays = []
    for i in range(n):
        bpy.ops.mesh.primitive_plane_add(size=1); r = bpy.context.object
        r.data.materials.append(mat); rays.append(r)
    return rays

def make_rings(cfg, n):
    mat, _ = emission_mat("ring", cfg["bg"], 6.0)
    rs = []
    for i in range(n):
        bpy.ops.mesh.primitive_torus_add(major_radius=1, minor_radius=0.025, major_segments=64, minor_segments=8); r = bpy.context.object
        r.data.materials.append(mat); rs.append(r)
    return rs

def render(rarity, outdir, frames, samples):
    cfg = CFG[rarity]
    sc, root, bg = build_scene(rarity, cfg)
    sc.cycles.samples = samples
    mat = bpy.data.materials["front"]; nodes = mat.node_tree.nodes
    ph, gl, hs_ = nodes["phase"], nodes["glint"], nodes["holo_strength"]
    bgs = bpy.data.materials["bgglow"].node_tree.nodes["bgs"]
    rnd = random.Random(7 + len(rarity))
    parts = make_particles(sc, cfg, cfg["parts"]) if cfg["parts"] else []
    pseed = [(rnd.uniform(0,1), rnd.uniform(0,2*math.pi), rnd.uniform(1.8,3.6), rnd.uniform(-2.6,2.6), rnd.uniform(0.5,1.4)) for _ in parts]
    rays = make_rays(sc, cfg, 9) if rarity == "legendary" else []
    rings = make_rings(cfg, 2) if rarity == "mythic" else []
    os.makedirs(outdir, exist_ok=True)
    for f in range(frames):
        t = f / frames; tau = 2*math.pi*t
        yaw = tilt = roll = 0; bob = 0; glint = -3; boost = 1; pulse = 0.9
        if rarity == "common":
            yaw = 0.30*math.sin(tau); tilt = 0.06*math.sin(tau+1); bob = 0.04*math.sin(tau)
            glint = -1.0 + 2.0*t; ph.outputs[0].default_value = 0.2*math.sin(tau)
        elif rarity == "rare":
            yaw = 0.5*math.sin(tau); tilt = 0.12*math.sin(2*tau); bob = 0.08*math.sin(tau)
            glint = -1.0 + 2.0*t; ph.outputs[0].default_value = 0.5*t; pulse = 0.9
        elif rarity == "epic":
            yaw = 2*math.pi*smooth(t*1.15) ; tilt = 0.14*math.sin(tau); bob = 0.1*math.sin(tau)
            glint = -1.0 + 2.0*((t*2) % 1); ph.outputs[0].default_value = 1.0*t*2; pulse = 0.9+0.3*math.sin(2*tau)
        elif rarity == "mythic":
            yaw = 0.55*math.sin(tau); tilt = 0.18*math.sin(tau+0.8); roll = 0.12*math.sin(2*tau)
            bob = 0.2*math.sin(tau); glint = -1.0 + 2.0*((t*2) % 1); ph.outputs[0].default_value = 1.0*t*3
            boost = 1 + 0.5*max(0, math.sin(4*tau)) ; pulse = 1.0+0.4*math.sin(3*tau)
        else:
            yaw = 4*math.pi*smooth(t) if t < 0.85 else 4*math.pi; tilt = 0.18*math.sin(tau)*(1-smooth((t-0.7)/0.3)); bob = 0.12*math.sin(2*tau)
            glint = -1.0 + 2.0*((t*3) % 1); ph.outputs[0].default_value = 1.0*t*4
            flash = max(0.0, 1-abs(t-0.82)/0.08); boost = 1 + 0.8*flash; pulse = 1.0+0.9*flash
        root.rotation_euler = (tilt, roll, yaw); root.location = (0, 0, bob)
        gl.outputs[0].default_value = glint; hs_.outputs[0].default_value = cfg["holo"]*boost
        bgs.inputs[1].default_value = pulse
        bg.rotation_euler = (math.pi/2, 0, 0)
        # частинки
        for p, (ph0, ang, rad, y0, spd) in zip(parts, pseed):
            tt = (t*spd + ph0) % 1.0
            if rarity in ("rare", "mythic"):   # піднімаються вгору
                x = rad*0.9*math.cos(ang+tau*0.3)*0.8; z = -3 + 6.3*tt; yy = -0.3 + 0.6*math.sin(ang)
                size = 0.035*math.sin(math.pi*tt) + 0.004
            else:                               # орбітальні зірки
                a = ang + tau*(1 if rarity=="epic" else -1.0)*spd
                x = rad*math.cos(a); z = 0.5*y0*math.sin(a*2)+ y0*0.5*math.sin(ang); yy = rad*0.5*math.sin(a)
                size = 0.045*(0.5+0.5*math.sin(tau*3*spd + ang))**2 + 0.01
            p.location = (x, yy, z); p.scale = (size,)*3
        for i, r in enumerate(rays):
            a = tau*0.25 + i*2*math.pi/len(rays)
            r.location = (math.cos(a)*5.5, 2.5, math.sin(a)*5.5)
            r.rotation_euler = (math.pi/2, 0, a+math.pi/2) if False else (0, 0, 0)
            # промінь — довга тонка призма, спрямована від центру
            r.scale = (0.5, 12.0, 0.5)
            r.rotation_euler = (math.pi/2 + 0, 0, 0)
            r.location = (0, 2.0, 0)
            r.rotation_euler = (0, 0, 0)
            r.rotation_mode = 'XYZ'
            r.rotation_euler = (math.pi/2, a, 0)  # обертання навколо осі Y камери
            r.scale = (0.28*(1+0.4*math.sin(tau*2+i)), 14.0, 1)
        for i, r in enumerate(rings):
            r.location = (0, 0.4, bob)
            r.scale = (3.9+0.2*i, 3.9+0.2*i, 3.9+0.2*i)
            r.rotation_euler = (math.pi/2*0.5 + 0.7*i, 0.5*i, tau*(1 if i == 0 else -1))
        sc.render.filepath = os.path.join(outdir, f"{rarity}_{f:03d}.png")
        bpy.ops.render.render(write_still=True)
        print("frame", f, flush=True)

if __name__ == "__main__":
    r = sys.argv[1]; out = sys.argv[2]
    frames = int(sys.argv[3]) if len(sys.argv) > 3 else 48
    samples = int(sys.argv[4]) if len(sys.argv) > 4 else 24
    if r == "all":
        import subprocess
        for x in CFG:
            subprocess.run([sys.executable, __file__, x, out, str(frames), str(samples)], check=True)
    else:
        render(r, out, frames, samples)
