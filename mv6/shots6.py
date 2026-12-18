# MV6 «آه ای صبا» — 16 animated shots, full code + 3D.
# usage: blender -b --factory-startup -P shots6.py -- <shot 1..16> <outdir> [still_frame]
import bpy, sys, os, math, random, bmesh
from mathutils import Vector, Matrix, Euler, Quaternion
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
argv = sys.argv[sys.argv.index("--") + 1:]
SHOT = int(argv[0]); OUT = argv[1]; STILL = int(argv[2]) if len(argv) > 2 else None
bpy.ops.wm.read_factory_settings(use_empty=True)
import world6 as W
sc = bpy.context.scene; W.sc = sc
SAMPLES = int(os.environ.get("SAMPLES", "64")); RX = int(os.environ.get("RX", "360")); RY = int(os.environ.get("RY", "640"))
FPS = 24
def F(t): return int(round(t * FPS)) + 1
# shot boundaries (seconds) from lines.json
B = [0.0, 2.6, 5.3, 7.9, 14.1, 15.9, 18.6, 21.2, 26.8, 30.7, 36.2, 41.5, 47.1, 49.9, 52.6, 55.3, 59.05]
F0, F1 = F(B[SHOT - 1]), F(B[SHOT]) - 1
if SHOT == 16: F1 = F(59.05)
sc.frame_start, sc.frame_end = F0, F1
sc.render.fps = FPS

# ---------------- helpers
def setup(**k):
    W.setup(res=(RX, RY), samples=SAMPLES, **k)
    if os.environ.get("DENOISE") == "1":
        sc.cycles.use_denoising = True; sc.cycles.denoiser = 'OPENIMAGEDENOISE'

def look_rot(loc, look, roll=0):
    d = Vector(look) - Vector(loc); e = d.to_track_quat('-Z', 'Y').to_euler(); e.rotate_axis('Z', math.radians(roll)); return e

def cam_anim(keys, interp='BEZIER'):
    """keys: [(frame, loc, look, lens[, roll])]"""
    bpy.ops.object.camera_add(); c = bpy.context.object; c.data.clip_end = 800; sc.camera = c
    prev = None
    for k in keys:
        f, loc, look, lens = k[:4]; roll = k[4] if len(k) > 4 else 0
        c.location = loc; e = look_rot(loc, look, roll)
        if prev is not None: e.make_compatible(prev)
        c.rotation_euler = e; prev = e.copy(); c.data.lens = lens
        c.keyframe_insert("location", frame=f); c.keyframe_insert("rotation_euler", frame=f); c.data.keyframe_insert("lens", frame=f)
    for fc in list(c.animation_data.action.fcurves) + list(c.data.animation_data.action.fcurves):
        for kp in fc.keyframe_points: kp.interpolation = interp
    # tiny handheld breathing on the camera
    for i in range(3):
        fc = c.animation_data.action.fcurves.find("rotation_euler", index=i)
        m = fc.modifiers.new('NOISE'); m.scale = 60; m.strength = 0.004; m.phase = 7 * i + SHOT
    return c

def snow(center, half=(14, 14), zr=(0, 14), n=900, seed=1, fall=1.0, drift=0.35, big=1.0):
    """falling geometric snow in a box; animated over the shot"""
    dur = (F1 - F0 + 1) / FPS
    rr = random.Random(seed + SHOT); me = bpy.data.meshes.new("flakes"); bm = bmesh.new()
    cx, cy, cz = center
    for i in range(n):
        p = Vector((cx + rr.uniform(-half[0], half[0]), cy + rr.uniform(-half[1], half[1]), cz + rr.uniform(zr[0], zr[1] + fall * dur)))
        sz = rr.uniform(0.012, 0.03) * big
        bmesh.ops.create_icosphere(bm, subdivisions=0, radius=sz, matrix=Matrix.Translation(p))
    bm.to_mesh(me); bm.free()
    o = bpy.data.objects.new("flakes", me); sc.collection.objects.link(o); me.materials.append(W.M['flake'])
    o.location = (0, 0, 0); o.keyframe_insert("location", frame=F0)
    o.location = (drift * dur, 0, -fall * dur); o.keyframe_insert("location", frame=F1)
    for fc in o.animation_data.action.fcurves:
        for kp in fc.keyframe_points: kp.interpolation = 'LINEAR'
    return o

def _emo_action(arm, name, pitch):
    """COMBINE layer: local X rotations (degrees) per bone, e.g. {'neck': 20}"""
    act = bpy.data.actions.new(name)
    for b, deg in pitch.items():
        q = Quaternion((1, 0, 0), math.radians(deg))
        for i in range(4):
            fc = act.fcurves.new(f'pose.bones["{b}"].rotation_quaternion', index=i, action_group=b)
            fc.keyframe_points.insert(1, q[i])
    tr = arm.animation_data.nla_tracks.new(); st = tr.strips.new(name, 1, act)
    st.blend_type = 'COMBINE'; st.extrapolation = 'HOLD'
    return act

SAD = {'spine1': 7, 'chest': 5, 'neck': 20, 'head': 14}
UP = {'neck': -14, 'head': -12}
def lead_anim(loc, face, base='idle', path=None, case=True, emo=SAD, offset=0, rim=0, rimcol=(1, 0.6, 0.3), pose=None):
    """base: 'idle' | 'walk' | None (static pose); path: end location for walking (linear over shot)"""
    root, arm = W.char.add_lead(sc, loc, face, pose or 'none')
    arm.animation_data_create()
    if base:
        act = bpy.data.actions.get(base + '_skeleton')
        tr = arm.animation_data.nla_tracks.new(); st = tr.strips.new(base, F0 - offset, act)
        n = (F1 - F0 + offset + 2) / max(1, act.frame_range[1] - act.frame_range[0]); st.repeat = max(1.0, n)
        st.blend_type = 'REPLACE'
    if emo: _emo_action(arm, f'emo{SHOT}{loc[0]:.0f}', emo)
    if path:
        root.keyframe_insert("location", frame=F0); root.location = path; root.keyframe_insert("location", frame=F1)
        for fc in root.animation_data.action.fcurves:
            for kp in fc.keyframe_points: kp.interpolation = 'LINEAR'
    if case:
        bpy.context.view_layer.update()
        c = W.guitar_case((0, 0, 0)); c.parent = arm; c.parent_type = 'BONE'; c.parent_bone = 'chest'
        bpy.context.view_layer.update()
        c.matrix_world = arm.matrix_world @ Matrix.Translation((0.03, 0.2, 1.02)) @ Euler((math.radians(6), math.radians(-16), math.pi)).to_matrix().to_4x4()
    if rim:
        a = math.radians(face); fx, fy = -math.sin(a), math.cos(a)
        W.spot((loc[0] + fx * 2.5, loc[1] + fy * 2.5, loc[2] + 2.6), (0, 0, 0), rim, rimcol, 40)
        l = bpy.context.object; d = Vector((loc[0], loc[1], loc[2] + 1.3)) - l.location; l.rotation_euler = d.to_track_quat('-Z', 'Y').to_euler()
        if path: l.parent = root; l.matrix_parent_inverse = root.matrix_world.inverted()
    return root, arm

def key_energy(light, pairs):
    for f, e in pairs:
        light.data.energy = e; light.data.keyframe_insert("energy", frame=f)
    for fc in light.data.animation_data.action.fcurves:
        for kp in fc.keyframe_points: kp.interpolation = 'CONSTANT'

def key_emit(mat, pairs):
    b = mat.node_tree.nodes["Principled BSDF"].inputs["Emission Strength"]
    for f, e in pairs:
        b.default_value = e; b.keyframe_insert("default_value", frame=f)

def flyer(obj, pts, spin=(3, 5, 2)):
    """animate an object along points across the shot with tumbling"""
    n = len(pts) - 1
    for i, p in enumerate(pts):
        f = F0 + (F1 - F0) * i / n
        obj.location = p; obj.rotation_euler = (spin[0] * i * 0.6, spin[1] * i * 0.4, spin[2] * i * 0.5)
        obj.keyframe_insert("location", frame=f); obj.keyframe_insert("rotation_euler", frame=f)

def footprints(y0, y1, x, m, step=0.45, small=True, seed=0):
    rr = random.Random(seed)
    y = y0; k = 0
    while y < y1:
        xx = x + (0.09 if k % 2 else -0.09)
        W.sbox((xx + rr.uniform(-0.02, 0.02), y, 0.205), (0.09 if small else 0.12, 0.2 if small else 0.28, 0.02), m, (0, 0, rr.uniform(-0.15, 0.15)))
        y += step; k += 1

def heart_mesh(loc, size, m, rot=(0, 0, 0)):
    me = bpy.data.meshes.new("heart"); bm = bmesh.new(); vs = []
    for i in range(48):
        t = 2 * math.pi * i / 48
        x = 16 * math.sin(t) ** 3; z = 13 * math.cos(t) - 5 * math.cos(2 * t) - 2 * math.cos(3 * t) - math.cos(4 * t)
        vs.append(bm.verts.new((x / 17 * size, 0, z / 17 * size)))
    f = bm.faces.new(vs); r = bmesh.ops.extrude_face_region(bm, geom=[f])
    for v in [e for e in r['geom'] if isinstance(e, bmesh.types.BMVert)]: v.co.y += size * 0.35
    bm.to_mesh(me); bm.free(); o = bpy.data.objects.new("heart", me); sc.collection.objects.link(o)
    o.location = loc; o.rotation_euler = rot; me.materials.append(m); return o

def ring(loc, m):
    bpy.ops.mesh.primitive_torus_add(major_radius=0.018, minor_radius=0.004, location=loc, rotation=(0, math.radians(90), 0))
    o = bpy.context.object; o.data.materials.append(m); return o

def alley(depth=40, h=24, lit=0.05, endwall=None):
    W.sbox((0, depth / 2, -0.05), (30, depth + 30, 0.1), W.M['snow'])
    y = 0
    while y < depth:
        W.facade(4.6, y + 5, 5, 10, h + random.choice((0, 3, 6)), -1, lit)
        W.facade(-4.6, y + 5, 5, 10, h + random.choice((0, 3, 6)), 1, lit)
        y += 10
    if endwall: W.facade(0, endwall, 14, 4, h + 2, 1, 0.0, dark=True)

METAL = W.mat("metal", (0.9, 0.9, 0.95), rough=0.15)
GLASS = W.mat("glassdark", (0.01, 0.015, 0.02), rough=0.03)
PRINT = W.mat("print", (0.42, 0.45, 0.52))
GLOW = W.mat("heartglow", (1.0, 0.45, 0.15), emit=12)
LETTERWIN = W.mat("herwindow", (1.0, 0.62, 0.3), emit=4)

# ---------------- shots
S = SHOT
if S == 1:      # آه ای صبا — rooftop, wind spiral of snow, crane down to him
    setup(warm=1.0); W.moon((-30, 200, 70), 7); W.city(); top = W.rooftop(0, -2, 30)
    lead_anim((0.0, 1.85, 30.12), 0, 'idle', emo={'neck': 8, 'head': 4}, rim=120)
    # wind spiral: ring of flakes swirling around him
    sw = snow((0, 1.8, 30.2), (1.6, 1.6), (0, 2.4), 260, fall=0.3, drift=0.0, big=1.4)
    sw.rotation_euler = (0, 0, 0); sw.keyframe_insert("rotation_euler", frame=F0)
    sw.rotation_euler = (0, 0, math.radians(160)); sw.keyframe_insert("rotation_euler", frame=F1)
    sw.location = (0, 0, 0)
    snow((0, 10, 22), (16, 16), (0, 16), 1100)
    cam_anim([(F0, (0.6, -4.8, 36.0), (0, 30, 24), 22), (F1, (0.7, -3.6, 32.0), (0, 30, 22), 24)])
elif S == 2:    # چون تو مدهوشم من — leaning on the lamp, dizzy, dutch sway
    setup(warm=1.0); W.city()
    lead_anim((4.25, 19.4, 0.2), -70, 'idle', emo={'spine1': 6, 'neck': 16, 'head': 10}, rim=200)
    cam_anim([(F0, (1.4, 15.6, 1.5), (4.4, 19.4, 2.4), 26, -6), (F1, (1.7, 16.1, 1.4), (4.4, 19.4, 2.3), 28, 5)])
    snow((3, 19, 0), (5, 5), (0, 6), 700)
elif S == 3:    # خودفراموشم من — dark shop glass, his reflection; slow push
    setup(warm=1.0); W.city(notree=(20, 40))
    W.box((7.85, 30, 1.6), (0.05, 3.6, 2.8), GLASS); W.box((7.8, 30, 3.1), (0.15, 3.9, 0.2), W.M['frame'])
    W.box((7.8, 30, 0.15), (0.15, 3.9, 0.3), W.M['frame'])
    W.plight((7.6, 27.6, 3.6), 120, (1, 0.55, 0.2), 0.3)
    lead_anim((6.6, 30.2, 0.2), -90, 'idle', emo={'neck': 12, 'head': 8}, rim=0)
    cam_anim([(F0, (4.4, 31.6, 1.6), (7.8, 29.8, 1.5), 30), (F1, (5.0, 31.2, 1.6), (7.8, 29.8, 1.5), 34)])
    snow((6, 30, 0), (4, 4), (0, 5), 600)
elif S == 4:    # خانه بر دوشم من / خانه بر دوش — walks away down the road, camera follows
    setup(warm=1.0); W.moon((-20, 220, 40), 5); W.city()
    dur = (F1 - F0 + 1) / FPS; sp = 1.15
    lead_anim((0.9, 8, 0), 0, 'walk', path=(0.9, 8 + sp * dur, 0), rim=180)
    cam_anim([(F0, (0.4, 3.4, 1.2), (0.8, 30, 2.5), 26), (F1, (0.4, 3.4 + sp * dur * 0.82, 1.3), (0.8, 40, 2.6), 26)], 'LINEAR')
    snow((0, 14, 0), (8, 14), (0, 8), 1300)
elif S == 5:    # من در پی‌اش — top-down: her footprints, his boots step into them, red scarf on the lamp
    setup(warm=0.55); W.city(n=4, warm=0.55, notree=(30, 60))
    footprints(41, 50, 4.0, W.M['track'], 0.42, True, 1)
    W.scarf([(3.95, 50.2, 5.85), (4.05, 50.1, 5.4), (3.95, 50.25, 4.95), (4.1, 50.15, 4.5), (4.0, 50.3, 4.1), (4.15, 50.2, 3.75)], r=0.08)
    dur = (F1 - F0 + 1) / FPS
    lead_anim((4.0, 40.2, 0.2), 0, 'walk', path=(4.0, 40.2 + 0.9 * dur, 0.2), case=True, emo={'neck': 18, 'head': 14})
    cam_anim([(F0, (4.0, 38.8, 4.2), (4.0, 46.0, 0.6), 20, 0), (F1, (4.0, 40.0, 4.2), (4.0, 48.5, 1.6), 20, 0)])
    snow((4, 44, 0), (4, 6), (0, 6), 700)
elif S == 6:    # کو به کو افتادم — bird's eye over a maze of snowy alleys
    setup(warm=0.35, haze=0.006)
    W.sbox((0, 0, -0.05), (120, 120, 0.1), W.M['snow'])
    rr = random.Random(5)
    for i in range(-6, 7):
        for j in range(-6, 7):
            if rr.random() < 0.72:
                W.facade(i * 8 + rr.uniform(-0.5, 0.5), j * 8, rr.choice((5, 6)), rr.choice((5, 6)), rr.choice((6, 9, 12)), rr.choice((-1, 1)), 0.3)
            elif rr.random() < 0.5:
                W.lamp_post(i * 8 + 2.5, j * 8, 1, True, 0.35)
    dur = (F1 - F0 + 1) / FPS
    lead_anim((4.0, -2.0, 0), 0, 'walk', path=(4.0, -2.0 + 1.2 * dur, 0), rim=0)
    cam_anim([(F0, (4.0, -1.0, 18), (4.0, -0.6, 0), 30, 0), (F1, (4.0, -0.2, 34), (4.0, 0.4, 0), 30, 50)])
    snow((4, 0, 0), (12, 12), (0, 30), 900, big=1.6)
elif S == 7:    # دل به عشقش دادم — he holds out a glowing heart in his hands (side, no face)
    setup(warm=0.7); W.city(n=4, warm=0.7, notree=(10, 30))
    root, arm = lead_anim((2.0, 20.0, 0.2), 90, None, pose='write', case=False, emo={'neck': 10, 'head': 8})
    bpy.context.view_layer.update()
    hl = arm.matrix_world @ arm.pose.bones['hand_L'].tail; hr = arm.matrix_world @ arm.pose.bones['hand_R'].tail
    hc = (hl + hr) / 2 + Vector((0, 0, 0.05))
    h = heart_mesh(hc, 0.06, GLOW, (0, 0, math.radians(90)))
    W.plight(hc + Vector((0, 0, 0.05)), 5, (1, 0.5, 0.2), 0.05)
    h.keyframe_insert("location", frame=F0); h.location.z += 0.03; h.keyframe_insert("location", frame=F1)
    side = Vector((0, -1.0, 0.25))
    cam_anim([(F0, tuple(hc + Vector((0.35, -1.05, 0.25))), tuple(hc), 38), (F1, tuple(hc + Vector((0.25, -0.8, 0.2))), tuple(hc), 44)])
    snow((2, 19.5, 0), (2.5, 2.5), (0, 3), 400, big=0.7)
elif S == 8:    # حلقه در گوشم من — close on the hood; the ring at its edge catches the lamp
    setup(warm=1.0); W.city(n=5, notree=(10, 30))
    root, arm = lead_anim((0.0, 20.0, 0.2), 0, 'idle', emo={'neck': 10, 'head': 6})
    bpy.context.view_layer.update()
    hp = arm.matrix_world @ arm.pose.bones['head'].head
    ep = hp + Vector((0.13, 0.02, 0.0))
    rg = ring(ep, METAL)
    W.plight(ep + Vector((0.5, 0.6, 0.3)), 6, (1, 0.6, 0.3), 0.05)
    cam_anim([(F0, tuple(ep + Vector((0.55, -0.55, 0.08))), tuple(ep + Vector((-0.05, 0.05, 0))), 50), (F1, tuple(ep + Vector((0.65, -0.3, 0.06))), tuple(ep + Vector((-0.05, 0.05, 0))), 58)])
    snow((0.5, 19.8, 0.5), (1.5, 1.5), (0, 2.5), 300, big=0.5)
elif S == 9:    # گر در کویش برسی — alley: letter released, flies toward her lit window with the red scarf
    setup(warm=0.6, haze=0.02); random.seed(4)
    alley(30, 24, 0.05, endwall=33)
    W.box((0, 30.95, 14), (1.2, 0.05, 1.4), LETTERWIN); W.plight((0, 30.2, 14), 160, (1, 0.6, 0.3), 0.5)
    W.scarf([(0.3, 30.8, 13.3), (0.35, 30.7, 12.6), (0.25, 30.75, 11.9), (0.4, 30.7, 11.3)], r=0.09)
    lead_anim((0, 4.5, 0), 0, 'idle', emo=UP, rim=60, rimcol=(0.6, 0.8, 1))
    lt = W.letter((0, 0, 0)); flyer(lt, [(0.3, 5.0, 1.7), (1.2, 8, 4), (-0.8, 13, 7), (0.9, 19, 10), (-0.4, 25, 12.5), (0.1, 29.5, 13.6)])
    W.plight((0, 0, 0), 4, (1, 1, 0.9), 0.1); pl = bpy.context.object; pl.parent = lt
    cam_anim([(F0, (0.2, -1.0, 0.6), (0, 18, 6), 18), (F1, (0.2, -0.6, 0.5), (0, 30, 15), 18)])
    snow((0, 15, 0), (5, 16), (0, 20), 1300)
elif S == 10:   # برسان این پیام مرا — the letter tumbles past icicles to the window
    setup(warm=0.6, haze=0.015)
    W.facade(0, 30, 10, 4, 18, 1, 0.0)
    W.sbox((0, 27.9, 15.5), (10, 0.9, 0.3), W.M['snow'])
    rr = random.Random(3)
    for i in range(22):
        x = -4.6 + i * 0.44; L = rr.uniform(0.3, 1.3)
        W.scyl((x, 27.6, 15.35 - L / 2), 0.05, L, W.M['snow'], (0, 0, 0), 5, 0.0) if False else W.scyl((x, 27.6, 15.35 - L / 2), 0.0, L, W.M['snow'], (0, 0, 0), 5, 0.05)
    W.box((0.8, 27.95, 17.0), (1.2, 0.05, 1.4), LETTERWIN); W.plight((0.8, 27.3, 17.0), 120, (1, 0.6, 0.3), 0.5)
    lt = W.letter((0, 0, 0)); flyer(lt, [(-3.5, 26.6, 12.2), (-2.0, 26.8, 13.6), (-0.6, 27.0, 14.6), (0.3, 27.2, 16.0), (0.8, 27.5, 16.9)], (4, 3, 5))
    W.plight((0, 0, 0), 3, (1, 1, 0.9), 0.1); bpy.context.object.parent = lt
    cam_anim([(F0, (-4.5, 23.0, 12.8), (-3.2, 26.8, 12.6), 34), (F1, (-0.6, 23.2, 16.2), (0.6, 27.6, 16.6), 34)])
    snow((-1, 26, 10), (6, 4), (0, 9), 700)
elif S == 11:   # بی‌چراغ رویت / من ندارم دیگر — her window dies, then the lamps; pull back
    setup(warm=0.5, haze=0.016); W.moon((-25, 160, 55), 6)
    W.city(warm=0.5, warm_p=0.2)
    W.facade(0, 60, 14, 6, 30, 1, 0.0, dark=True)
    W.box((0, 56.95, 16), (1.2, 0.05, 1.4), LETTERWIN); hl = W.plight((0, 56.3, 16), 160, (1, 0.6, 0.3), 0.5)
    key_emit(LETTERWIN, [(F0, 4), (F(37.0), 4), (F(37.0) + 2, 0.0)]); key_energy(hl, [(F0, 160), (F(37.0) + 2, 0)])
    lead_anim((0.6, 48, 0), 0, 'idle', emo=UP, rim=0)
    for l in [o for o in sc.objects if o.type == 'LIGHT' and o.data.type == 'SPOT']:
        k = int((l.location.y - 6) / 6.5); fo = F(38.4) + max(0, 10 - k) * 3
        key_energy(l, [(F0, l.data.energy), (fo, 0)])
    key_emit(W.M['lamp'], [(F0, 15), (F(40.2), 15), (F(40.6), 0)])
    cam_anim([(F0, (0.3, 42, 1.6), (0.3, 60, 9), 30), (F1, (0.2, 34, 3.2), (0.3, 60, 10), 28)])
    snow((0, 46, 0), (8, 14), (0, 10), 1300)
elif S == 12:   # تاب این شب‌های سرد و خاموش — empty night bus, city sliding past (cold)
    setup(warm=0.3, haze=0.0)
    BUS = W.mat("bus", (0.08, 0.12, 0.14), rough=0.6); SEAT = W.mat("seat", (0.05, 0.07, 0.09))
    W.box((0, 0, 0.02), (2.6, 12, 0.05), BUS); W.box((0, 0, 2.35), (2.6, 12, 0.05), BUS)
    W.box((1.3, 0, 0.45), (0.05, 12, 0.9), BUS); W.box((-1.3, 0, 0.45), (0.05, 12, 0.9), BUS)
    W.box((1.3, 0, 2.15), (0.05, 12, 0.4), BUS); W.box((-1.3, 0, 2.15), (0.05, 12, 0.4), BUS)
    for y in range(-5, 6, 2):
        W.box((1.3, y, 1.4), (0.08, 0.1, 1.1), BUS); W.box((-1.3, y, 1.4), (0.08, 0.1, 1.1), BUS)
        for x in (0.85, -0.85):
            W.box((x, y + 0.6, 0.5), (0.8, 0.5, 0.12), SEAT); W.box((x, y + 0.85, 0.85), (0.8, 0.1, 0.7), SEAT)
    for y in (-4, 0, 4):
        W.box((0, y, 2.31), (0.3, 1.4, 0.04), W.mat("tube", (0.7, 0.95, 1.0), emit=1.2))
    W.plight((0, 0, 2.1), 30, (0.6, 0.9, 1.0), 1.0)
    lead_anim((0.75, 0.75, 0.15), 90, None, pose='sitbed', case=False, emo={'neck': 4, 'head': 10})
    W.guitar_case((0.9, 1.9, 0.75), (math.radians(90), 0, 0))
    # outside world slides past
    ow = []
    rr = random.Random(9)
    for i in range(30):
        h = rr.uniform(8, 30)
        o = W.box((8 + rr.uniform(0, 6), -80 + i * 8, h / 2), (5, 6, h), W.M['bld']); ow.append(o)
        for z in range(2, int(h), 3):
            if rr.random() < 0.35: w_ = W.box((5.4 + 0 * 1, -80 + i * 8 + rr.uniform(-2, 2), z), (0.05, 1, 1.2), W.M['winc'] if rr.random() < 0.6 else W.M['win']); ow.append(w_)
        lp = W.box((3.4, -80 + i * 8, 5.5), (0.3, 0.3, 0.2), W.mat("busl", (0.7, 0.9, 1.0), emit=20)); ow.append(lp)
    bpy.ops.object.empty_add(); pv = bpy.context.object
    for o in ow: o.parent = pv
    pv.keyframe_insert("location", frame=F0); pv.location.y = -9 * (F1 - F0 + 1) / FPS; pv.keyframe_insert("location", frame=F1)
    for fc in pv.animation_data.action.fcurves:
        for kp in fc.keyframe_points: kp.interpolation = 'LINEAR'
    W.sbox((10, 0, -0.1), (30, 400, 0.1), W.M['snow'])
    cam_anim([(F0, (-0.6, -1.4, 1.6), (0.9, 1.3, 1.05), 28), (F1, (-0.45, -0.9, 1.55), (0.9, 1.3, 1.05), 32)])
elif S == 13:   # هرگز — the red scarf half buried; snow keeps falling on it
    setup(warm=0.25, haze=0.01); W.city(n=3, warm=0.25, warm_p=0.1)
    W.scarf([(-0.45, 30.3, 0.215), (-0.25, 30.36, 0.22), (-0.05, 30.32, 0.215), (0.15, 30.4, 0.22), (0.32, 30.52, 0.215), (0.42, 30.7, 0.22), (0.5, 30.9, 0.215)], r=0.065)
    cover = W.box((0.1, 30.4, 0.18), (1.2, 1.2, 0.04), W.M['snow'])
    cover.keyframe_insert("location", frame=F0); cover.location.z = 0.255; cover.keyframe_insert("location", frame=F1)
    lead_anim((0.05, 29.75, 0.2), 0, 'idle', case=False, emo={'neck': 26, 'head': 18}, rim=0)
    W.plight((0.2, 30.4, 1.6), 3, (0.6, 0.85, 1.0), 0.6)
    cam_anim([(F0, (0.1, 31.2, 1.7), (0.05, 30.3, 0.15), 28), (F1, (0.1, 31.1, 1.45), (0.05, 30.3, 0.15), 30)])
    snow((0.1, 30.3, 0), (1.4, 1.4), (0, 2.2), 350, big=0.6)
elif S == 14:   # باور نکنم — rooftop ledge, he sits and takes out the guitar (cold)
    setup(warm=0.25, haze=0.015); W.city(warm=0.25, lamps_on=False, warm_p=0.12); top = W.rooftop(0, -2, 30)
    lead_anim((-1.0, 2.3, top - 0.86), 0, None, pose='write', case=False, emo={'neck': 12, 'head': 8})
    g = W.guitar((-1.0, 2.62, top + 0.32), (math.radians(-15), math.radians(-78), 0))
    g.keyframe_insert("location", frame=F0); g.location = (-0.4, 2.3, top + 0.15); g.keyframe_insert("location", frame=F0 - 1)
    W.guitar_case((0.2, 2.2, top + 0.12), (0, math.radians(90), math.radians(90)))
    W.plight((-1.0, 1.2, top + 1.2), 8, (0.6, 0.85, 1.0), 1.0)
    cam_anim([(F0, (0.9, 4.9, top + 0.9), (-1.0, 2.5, top + 0.25), 30), (F1, (0.5, 4.5, top + 0.8), (-1.0, 2.5, top + 0.25), 34)])
    snow((-1, 3, top - 3), (5, 5), (0, 7), 700)
elif S == 15:   # عهد و پیمان ما — guitar on his lap, carved heart in the ledge snow filling up
    setup(warm=0.25, haze=0.01); W.city(n=4, warm=0.25, lamps_on=False, warm_p=0.12); top = W.rooftop(0, -2, 30)
    lead_anim((-1.0, 2.3, top - 0.86), 0, None, pose='write', case=False, emo={'neck': 14, 'head': 10})
    W.guitar((-1.0, 2.62, top + 0.32), (math.radians(-15), math.radians(-78), 0))
    hm = heart_mesh((-0.35, 2.45, top + 0.005), 0.14, W.M['track'], (math.radians(90), 0, 0))
    hm.keyframe_insert("scale", frame=F0); hm.scale = (1, 0.15, 1); hm.keyframe_insert("scale", frame=F1)
    W.plight((-0.6, 2.0, top + 1.0), 6, (0.6, 0.85, 1.0), 0.6)
    cam_anim([(F0, (-0.45, 1.55, top + 1.25), (-0.65, 2.55, top + 0.1), 30), (F1, (-0.4, 1.7, top + 1.1), (-0.6, 2.55, top + 0.1), 34)])
    snow((-0.6, 2.4, top - 0.2), (1.5, 1.5), (0, 2.5), 350, big=0.6)
elif S == 16:   # شد فراموش — crane up and away; most windows dark; snow
    setup(warm=0.25, haze=0.012); W.moon((-30, 200, 70), 7)
    W.city(warm=0.25, lamps_on=False, warm_p=0.08); top = W.rooftop(0, -2, 30)
    lead_anim((-1.0, 2.3, top - 0.86), 0, None, pose='write', case=False, emo={'neck': 12, 'head': 8})
    W.guitar((-1.0, 2.62, top + 0.32), (math.radians(-15), math.radians(-78), 0))
    sw = snow((-1, 2.3, top), (1.8, 1.8), (0, 2.4), 240, fall=0.2, drift=0.0, big=1.4)
    sw.rotation_euler = (0, 0, 0); sw.keyframe_insert("rotation_euler", frame=F0); sw.rotation_euler = (0, 0, math.radians(140)); sw.keyframe_insert("rotation_euler", frame=F1)
    cam_anim([(F0, (1.2, -2.5, top + 2.0), (-1.0, 2.5, top), 28), (F1, (6, -22, top + 26), (-1.0, 20, top - 8), 24)])
    snow((0, 6, top - 10), (20, 22), (0, 40), 1500, big=1.6)
    # fade to black at the very end
    W.M['moon']

W.finalize()
sc.render.image_settings.file_format = 'PNG'
if STILL:
    sc.frame_set(STILL); sc.render.filepath = os.path.join(OUT, f"still_{SHOT:02d}_{STILL:04d}.png")
    bpy.ops.render.render(write_still=True)
else:
    sc.render.filepath = os.path.join(OUT, "####")
    bpy.ops.render.render(animation=True)
