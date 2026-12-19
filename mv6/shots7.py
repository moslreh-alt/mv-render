# MV6 «آه ای صبا» v2 — 21 animated shots, full code + 3D, with acting, handles for transitions.
# usage: blender -b --factory-startup -P shots7.py -- <shot 1..21> <outdir> [still_frame]
import bpy, sys, os, math, random, bmesh
from mathutils import Vector, Matrix, Euler, Quaternion
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
argv = sys.argv[sys.argv.index("--") + 1:]
SHOT = int(argv[0]); OUT = argv[1]; STILL = argv[2] if len(argv) > 2 else None
bpy.ops.wm.read_factory_settings(use_empty=True)
import world6 as W
sc = bpy.context.scene; W.sc = sc
SAMPLES = int(os.environ.get("SAMPLES", "64")); RX = int(os.environ.get("RX", "360")); RY = int(os.environ.get("RY", "640"))
FPS = 24; HND = 6
def F(t): return int(round(t * FPS)) + 1
B = [0.0, 2.6, 5.3, 7.9, 10.25, 14.1, 15.9, 18.6, 21.2, 23.7, 26.8, 30.7, 33.2, 36.2, 38.6, 41.5, 44.2, 47.1, 49.9, 52.6, 55.3, 59.05]
F0, F1 = F(B[SHOT - 1]), F(B[SHOT]) - 1
if SHOT == 21: F1 = F(59.05)
sc.frame_start, sc.frame_end = max(1, F0 - HND), F1 + HND
sc.render.fps = FPS
ROOTS = []
if STILL == 'mid': STILL = (F0 + F1) // 2
elif STILL: STILL = int(STILL)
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
    ROOTS.append(root); gloves()
    arm.animation_data_create()
    if base:
        act = bpy.data.actions.get(base + '_skeleton')
        tr = arm.animation_data.nla_tracks.new(); st = tr.strips.new(base, F0 - HND - offset, act)
        if base == 'walk': st.scale = 1.25
        n = (F1 - F0 + offset + 2 * HND + 2) / (1.25 if base == 'walk' else 1) / max(1, act.frame_range[1] - act.frame_range[0]); st.repeat = max(1.0, n)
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


import char as CH
def gloves(arm=None):
    for m in bpy.data.materials:
        if m.name.startswith('skin') and m.use_nodes:
            bs = m.node_tree.nodes.get("Principled BSDF")
            if bs: bs.inputs["Base Color"].default_value = (0.03, 0.03, 0.035, 1); bs.inputs["Roughness"].default_value = 0.95

def pose_keys(arm, keys):
    """keys: [(frame, ops)] ops = list like char.POSES entries; keys every bone (static-pose acting)"""
    for f, ops in keys:
        for pb in arm.pose.bones:
            pb.rotation_mode = 'QUATERNION'; pb.rotation_quaternion = (1, 0, 0, 0); pb.location = (0, 0, 0)
        bpy.context.view_layer.update()
        for op in ops:
            if op[0] == 'aim': CH._aim(arm, op[1], op[2])
            else: CH._rot_bone(arm, op[1], {'X': (1, 0, 0), 'Y': (0, 1, 0), 'Z': (0, 0, 1)}[op[2]], op[3])
        for pb in arm.pose.bones:
            pb.keyframe_insert("rotation_quaternion", frame=f)

def emo_keys(arm, keys):
    """time-varying COMBINE layer: keys [(frame, {bone: (axis, deg)})] local axes"""
    act = bpy.data.actions.new(f'emok{SHOT}')
    bones = sorted({b for _, d in keys for b in d})
    for b in bones:
        fcs = [act.fcurves.new(f'pose.bones["{b}"].rotation_quaternion', index=i, action_group=b) for i in range(4)]
        for f, d in keys:
            ax, deg = d.get(b, ('X', 0))
            q = Quaternion({'X': (1, 0, 0), 'Y': (0, 1, 0), 'Z': (0, 0, 1)}[ax], math.radians(deg))
            for i in range(4): fcs[i].keyframe_points.insert(f, q[i])
    tr = arm.animation_data.nla_tracks.new(); st = tr.strips.new('emok', 1, act)
    st.blend_type = 'COMBINE'; st.extrapolation = 'HOLD'

def wobble(obj, path, strength, scale=20):
    fc = obj.driver_add(path) if False else None
    if not obj.animation_data or not obj.animation_data.action:
        obj.keyframe_insert(path, frame=F0)
    for i in range(3):
        f = obj.animation_data.action.fcurves.find(path, index=i)
        if f is None: obj.keyframe_insert(path, index=i, frame=F0); f = obj.animation_data.action.fcurves.find(path, index=i)
        m = f.modifiers.new('NOISE'); m.scale = scale; m.strength = strength; m.phase = i * 3.1

SIT_GTR = CH.SIT + [('rot', 'spine', 'X', 10), ('rot', 'spine1', 'X', 8), ('rot', 'neck', 'X', 22), ('rot', 'head', 'X', 14)]
def strum_ops(up):
    return SIT_GTR + CH._arms((0.35, -0.5, -0.75), (-0.75, -0.65, 0.1), ur=(-0.25, -0.4, -0.85), fr=((0.3, -0.9, 0.15) if up else (0.35, -0.75, -0.45)))
def strum(arm, beat=0.5):
    keys = []; f = F0 - HND; up = True
    while f <= F1 + HND:
        keys.append((f, strum_ops(up))); up = not up; f += int(beat * FPS / 2)
    pose_keys(arm, keys)

# ---------------- shots (v2)
S = SHOT
DUR = (F1 - F0 + 1) / FPS
def walkpath(start, sp=0.92):
    return (start[0], start[1] + sp * DUR, start[2])

if S == 1:      # آه ای صبا — rooftop, wind spiral, crane down; he lifts his head to the wind
    setup(warm=1.0); W.moon((-30, 200, 70), 7); W.city(); top = W.rooftop(0, -2, 30)
    r, a = lead_anim((0.0, 1.85, 30.12), 0, 'idle', emo=None, rim=120)
    emo_keys(a, [(F0, {'neck': ('X', 14), 'head': ('X', 8)}), (F(0.9), {'neck': ('X', 14), 'head': ('X', 8)}), (F(2.2), {'neck': ('X', -10), 'head': ('X', -10)})])
    sw = snow((0, 1.8, 30.2), (1.6, 1.6), (0, 2.4), 260, fall=0.3, drift=0.0, big=1.4)
    sw.keyframe_insert("rotation_euler", frame=F0); sw.rotation_euler = (0, 0, math.radians(160)); sw.keyframe_insert("rotation_euler", frame=F1)
    snow((0, 10, 22), (16, 16), (0, 16), 1100)
    cam_anim([(F0, (0.6, -4.8, 36.0), (0, 30, 24), 22), (F1, (0.7, -3.6, 32.0), (0, 30, 22), 24)])
elif S == 2:    # چون تو مدهوشم من — he leans his hood against the lamp post, dizzy
    setup(warm=1.0); W.city(notree=(14, 24))
    W.lamp_post(5.0, 19.4, 1, True)
    r, a = lead_anim((4.72, 19.25, 0.2), -70, 'idle', emo=None, rim=160)
    emo_keys(a, [(F0, {'spine1': ('X', 4), 'neck': ('X', 10), 'head': ('X', 6)}), (F1, {'spine1': ('Z', -8), 'neck': ('Z', -14), 'head': ('X', 18)})])
    cam_anim([(F0, (2.2, 16.6, 1.55), (4.8, 19.3, 1.9), 30, -7), (F1, (2.6, 17.3, 1.45), (4.8, 19.3, 1.8), 34, 6)])
    snow((4, 19, 0), (4, 4), (0, 6), 600)
elif S == 3:    # خودفراموشم من — dark shop glass; he turns to his own reflection
    setup(warm=1.0); W.city(notree=(20, 40))
    W.box((7.85, 30, 1.6), (0.05, 3.6, 2.8), GLASS); W.box((7.8, 30, 3.1), (0.15, 3.9, 0.2), W.M['frame'])
    W.box((7.8, 30, 0.15), (0.15, 3.9, 0.3), W.M['frame']); W.plight((7.6, 27.6, 3.6), 120, (1, 0.55, 0.2), 0.3)
    r, a = lead_anim((6.6, 30.2, 0.2), -40, 'idle', emo={'neck': 10, 'head': 6})
    r.keyframe_insert("rotation_euler", frame=F0); r.rotation_euler.z += math.radians(-50); r.keyframe_insert("rotation_euler", frame=F(6.8))
    cam_anim([(F0, (4.4, 31.6, 1.6), (7.8, 29.8, 1.5), 30), (F1, (5.1, 31.1, 1.6), (7.8, 29.8, 1.5), 36)])
    snow((6, 30, 0), (4, 4), (0, 5), 600)
elif S == 4:    # خانه بر دوشم من — walks away down the road, case on his back
    setup(warm=1.0); W.moon((-20, 220, 40), 5); W.city()
    lead_anim((0.9, 8, 0), 0, 'walk', path=walkpath((0.9, 8, 0)), rim=180)
    cam_anim([(F0, (0.4, 4.6, 1.25), (0.8, 30, 2.4), 26), (F1, (0.4, 4.6 + 0.92 * DUR * 0.85, 1.3), (0.8, 40, 2.6), 26)], 'LINEAR')
    snow((0, 12, 0), (8, 10), (0, 8), 1100)
elif S == 5:    # خانه بر دوش — low side tracking: boots crunching snow, the case swaying
    setup(warm=0.9); W.city(notree=(15, 40))
    lead_anim((1.2, 20, 0), 0, 'walk', path=walkpath((1.2, 20, 0)), rim=120)
    cam_anim([(F0, (-0.6, 19.6, 0.45), (1.2, 21.2, 0.6), 30), (F1, (-0.6, 19.6 + 0.92 * DUR * 0.95, 0.5), (1.2, 21.2 + 0.92 * DUR, 0.8), 30)], 'LINEAR')
    snow((1, 22, 0), (4, 6), (0, 4), 700, big=0.8)
elif S == 6:    # من در پی‌اش — her red scarf on the lamp in the foreground, he follows her footprints
    setup(warm=0.6); W.city(n=4, warm=0.6, notree=(30, 60))
    footprints(38, 50, 4.0, W.M['track'], 0.42, True, 1)
    W.lamp_post(3.2, 46.0, -1, True, 0.6)
    sc_ = W.scarf([(3.25, 46.05, 2.6), (3.35, 45.95, 2.25), (3.28, 46.1, 1.9), (3.42, 46.0, 1.55), (3.35, 46.15, 1.25)], r=0.09)
    wobble(sc_, "rotation_euler", 0.08, 14)
    lead_anim((4.0, 38.8, 0.2), 0, 'walk', path=walkpath((4.0, 38.8, 0.2)), emo={'neck': 22, 'head': 16})
    cam_anim([(F0, (2.7, 44.4, 1.9), (4.0, 39.5, 0.8), 32), (F1, (2.75, 44.6, 1.8), (4.0, 41.0, 0.9), 32)])
    snow((3.5, 43, 0), (3, 4), (0, 4), 700)
elif S == 7:    # کو به کو افتادم — straight down on a crossroads of snowy alleys; he wanders across
    setup(warm=0.6, haze=0.004)
    W.sbox((0, 0, -0.05), (80, 80, 0.1), W.M['snow'])
    rr = random.Random(5)
    for i in range(-4, 5):
        for j in range(-4, 5):
            if i == 0 or j == 0: continue
            W.facade(i * 7.5, j * 7.5, 5.2, 5.2, rr.choice((8, 11, 14)), rr.choice((-1, 1)), 0.35)
    for (x, y) in ((2.6, 2.6), (-2.6, -2.6), (2.6, -9), (-2.6, 9)):
        W.plight((x, y, 4.0), 60, (1, 0.6, 0.3), 0.3)
    lead_anim((0.6, -3.5, 0), 0, 'walk', path=walkpath((0.6, -3.5, 0)), rim=0)
    cam_anim([(F0, (0.6, -2.0, 22), (0.6, -1.9, 0), 32, 0), (F1, (0.6, -0.8, 27), (0.6, -0.7, 0), 32, 40)])
    snow((0, 0, 0), (10, 10), (0, 24), 900, big=1.8)
elif S == 8:    # دل به عشقش دادم — gloved hands hold out a beating glowing heart
    setup(warm=0.7); W.city(n=4, warm=0.7, notree=(10, 30))
    root, arm = lead_anim((2.0, 20.0, 0.2), 90, None, pose='write', case=False, emo={'neck': 10, 'head': 8})
    bpy.context.view_layer.update()
    hl = arm.matrix_world @ arm.pose.bones['hand_L'].tail; hr = arm.matrix_world @ arm.pose.bones['hand_R'].tail
    hc = (hl + hr) / 2 + Vector((0, 0, 0.07))
    h = heart_mesh(hc, 0.085, GLOW, (0, 0, math.radians(90)))
    W.plight(hc + Vector((0, -0.05, 0.08)), 9, (1, 0.5, 0.2), 0.05)
    f = F0
    while f <= F1 + HND:
        h.scale = (1, 1, 1); h.keyframe_insert("scale", frame=f); h.scale = (1.12, 1.12, 1.12); h.keyframe_insert("scale", frame=f + 4); h.scale = (1, 1, 1); h.keyframe_insert("scale", frame=f + 9); f += 20
    cam_anim([(F0, tuple(hc + Vector((0.4, -1.1, 0.3))), tuple(hc), 36), (F1, tuple(hc + Vector((0.25, -0.75, 0.2))), tuple(hc), 46)])
    snow((2, 19.5, 0), (2.5, 2.5), (0, 3), 400, big=0.7)
elif S == 9:    # حلقه در گوشم من — the ring at the edge of his hood catches the lamp
    setup(warm=1.0); W.city(n=5, notree=(10, 30))
    root, arm = lead_anim((0.0, 20.0, 0.2), 0, 'idle', emo={'neck': 10, 'head': 6})
    bpy.context.view_layer.update()
    hp = arm.matrix_world @ arm.pose.bones['head'].head
    ep = hp + Vector((0.115, -0.04, 0.02))
    rg = ring(ep, METAL); rg.scale = (1.5, 1.5, 1.5)
    rg.parent = arm; rg.parent_type = 'BONE'; rg.parent_bone = 'head'; bpy.context.view_layer.update()
    rg.matrix_world = Matrix.Translation(ep) @ Euler((0, math.radians(90), 0)).to_matrix().to_4x4() @ Matrix.Scale(1.5, 4)
    W.plight(ep + Vector((0.5, -0.5, 0.35)), 12, (1, 0.6, 0.3), 0.05)
    cam_anim([(F0, tuple(ep + Vector((0.8, -0.35, 0.1))), tuple(ep + Vector((-0.1, 0.05, -0.08))), 45), (F1, tuple(ep + Vector((0.75, -0.1, 0.08))), tuple(ep + Vector((-0.1, 0.05, -0.08))), 52)])
    snow((0.5, 19.8, 0.5), (1.5, 1.5), (0, 2.5), 300, big=0.5)
elif S == 10:   # حلقه در گوش — very wide: one boy under one lamp on an empty street, pull back
    setup(warm=0.9, haze=0.014); W.moon((-20, 200, 50), 5); W.city(warm=0.9)
    lead_anim((4.3, 30.0, 0.2), -90, 'idle', emo={'neck': 22, 'head': 14}, rim=0)
    cam_anim([(F0, (-2.5, 18.0, 4.5), (3.5, 30.5, 1.0), 30), (F1, (-3.0, 12.0, 6.0), (3.5, 30.5, 1.0), 30)])
    snow((1, 24, 0), (8, 10), (0, 9), 1100)
elif S == 11:   # گر در کویش برسی — alley: the letter leaves his hand and the camera chases it up
    setup(warm=0.6, haze=0.02); random.seed(4)
    alley(30, 24, 0.05, endwall=33)
    W.box((0, 30.95, 14), (1.4, 0.05, 1.6), LETTERWIN); W.plight((0, 30.2, 14), 200, (1, 0.6, 0.3), 0.5)
    W.scarf([(0.35, 30.8, 13.1), (0.4, 30.7, 12.4), (0.3, 30.75, 11.7), (0.45, 30.7, 11.1)], r=0.11)
    lead_anim((0, 4.5, 0), 0, 'idle', emo=UP, rim=60, rimcol=(0.6, 0.8, 1))
    lt = W.letter((0, 0, 0)); lt.scale = (1.8, 1.8, 1.8)
    pts = [(0.3, 5.0, 1.6), (1.0, 7.5, 3.2), (-0.7, 11.5, 5.8), (0.8, 17, 8.8), (-0.4, 23, 11.5), (0.1, 28.5, 13.4)]
    flyer(lt, pts)
    W.plight((0, 0, 0), 6, (1, 1, 0.9), 0.1); bpy.context.object.parent = lt
    ck = []
    for i, p in enumerate(pts):
        f = F0 + (F1 - F0) * i / (len(pts) - 1); q = Vector(p)
        ck.append((int(f), tuple(q + Vector((0.2, -3.2, -0.6))), tuple(q + Vector((0, 2, 0.3))), 24))
    cam_anim(ck)
    snow((0, 15, 0), (5, 16), (0, 20), 1200)
elif S == 12:   # برسان — the letter tumbles up past icicles
    setup(warm=0.6, haze=0.015)
    W.facade(0, 30, 10, 4, 18, 1, 0.0)
    W.sbox((0, 27.9, 15.5), (10, 0.9, 0.3), W.M['snow'])
    rr = random.Random(3)
    for i in range(22):
        x = -4.6 + i * 0.44; L = rr.uniform(0.3, 1.3)
        W.scyl((x, 27.6, 15.35 - L / 2), 0.0, L, W.M['snow'], (0, 0, 0), 5, 0.05)
    lt = W.letter((0, 0, 0)); lt.scale = (1.8, 1.8, 1.8)
    flyer(lt, [(-3.5, 26.6, 12.0), (-2.4, 26.8, 13.3), (-1.4, 27.0, 14.3), (-0.6, 27.1, 15.1)], (4, 3, 5))
    W.plight((0, 0, 0), 4, (1, 1, 0.9), 0.1); bpy.context.object.parent = lt
    cam_anim([(F0, (-4.5, 23.4, 12.4), (-3.3, 26.8, 12.3), 34), (F1, (-1.8, 23.6, 15.0), (-0.7, 27.3, 15.0), 34)])
    snow((-2, 26, 10), (5, 3), (0, 8), 600)
elif S == 13:   # این پیام مرا — the letter lands on her warm window; the red scarf hangs below
    setup(warm=0.6, haze=0.01)
    W.facade(0, 30, 10, 4, 18, 1, 0.0)
    W.sbox((0, 27.9, 15.5), (10, 0.9, 0.3), W.M['snow'])
    W.box((0.8, 27.95, 17.0), (1.4, 0.05, 1.6), LETTERWIN); W.plight((0.8, 27.3, 17.0), 150, (1, 0.6, 0.3), 0.5)
    W.scarf([(1.4, 27.75, 16.0), (1.5, 27.7, 15.5), (1.42, 27.72, 15.0), (1.55, 27.7, 14.5)], r=0.09)
    lt = W.letter((0, 0, 0)); lt.scale = (1.8, 1.8, 1.8)
    flyer(lt, [(-0.4, 27.2, 15.4), (0.2, 27.5, 16.3), (0.75, 27.82, 16.85), (0.8, 27.86, 16.9)], (2, 2, 1))
    cam_anim([(F0, (0.2, 24.6, 16.0), (0.6, 27.8, 16.6), 32), (F1, (0.6, 25.6, 16.7), (0.8, 27.9, 16.9), 40)])
    snow((0.5, 26, 13), (3, 2), (0, 6), 500)
elif S == 14:   # بی‌چراغ رویت — her window goes dark; the letter slides down the glass
    setup(warm=0.5, haze=0.01)
    W.facade(0, 30, 10, 4, 18, 1, 0.0)
    W.sbox((0, 27.9, 15.5), (10, 0.9, 0.3), W.M['snow'])
    W.box((0.8, 27.95, 17.0), (1.4, 0.05, 1.6), LETTERWIN); hl = W.plight((0.8, 27.3, 17.0), 150, (1, 0.6, 0.3), 0.5)
    key_emit(LETTERWIN, [(sc.frame_start, 4), (F(37.0), 4), (F(37.0) + 3, 0.0)]); key_energy(hl, [(sc.frame_start, 150), (F(37.0) + 2, 0)])
    W.scarf([(1.4, 27.75, 16.0), (1.5, 27.7, 15.5), (1.42, 27.72, 15.0), (1.55, 27.7, 14.5)], r=0.09)
    lt = W.letter((0, 0, 0)); lt.scale = (1.8, 1.8, 1.8)
    lt.location = (0.8, 27.86, 16.9); lt.rotation_euler = (math.radians(90), 0, 0.1); lt.keyframe_insert("location", frame=F(37.3)); lt.keyframe_insert("rotation_euler", frame=F(37.3))
    lt.location = (1.0, 27.4, 13.0); lt.rotation_euler = (math.radians(140), 0.6, 0.9); lt.keyframe_insert("location", frame=F1 + HND); lt.keyframe_insert("rotation_euler", frame=F1 + HND)
    cam_anim([(F0, (0.6, 25.4, 16.6), (0.8, 27.9, 16.8), 38), (F1, (0.5, 24.6, 16.2), (0.8, 27.9, 16.4), 34)])
    snow((0.5, 26, 13), (3, 2), (0, 6), 500)
elif S == 15:   # من ندارم دیگر — the street lamps die one by one toward him
    setup(warm=0.5, haze=0.012); W.moon((-25, 160, 55), 6)
    W.city(warm=0.5, warm_p=0.15)
    lead_anim((0.6, 22, 0), 0, 'idle', emo={'neck': 24, 'head': 16}, rim=0)
    sp = sorted([o for o in sc.objects if o.type == 'LIGHT' and o.data.type == 'SPOT'], key=lambda o: -o.location.y)
    for k, l in enumerate(sp):
        key_energy(l, [(sc.frame_start, l.data.energy), (F(39.0) + k * 5, 0)])
    key_emit(W.M['lamp'], [(sc.frame_start, 15), (F(40.6), 15), (F(41.0), 0)])
    cam_anim([(F0, (0.2, 15, 2.2), (0.4, 60, 6), 28), (F1, (0.2, 12, 3.4), (0.4, 60, 6), 28)])
    snow((0, 22, 0), (8, 12), (0, 8), 700)
elif S == 16:   # تاب این شب‌های — night bus, hood against the cold window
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
    root, arm = lead_anim((0.85, 0.75, 0.15), 90, None, pose='sit', case=False, emo=None)
    pose_keys(arm, [(sc.frame_start, CH.SIT + [('rot', 'neck', 'Y', -14), ('rot', 'head', 'Y', -12), ('rot', 'head', 'X', 6)] + CH._arms((0.1, -0.3, -0.95), (-0.25, -0.95, -0.2))),
                    (sc.frame_end, CH.SIT + [('rot', 'neck', 'Y', -20), ('rot', 'head', 'Y', -16), ('rot', 'head', 'X', 10)] + CH._arms((0.1, -0.3, -0.95), (-0.25, -0.95, -0.2)))])
    W.guitar_case((0.9, 1.9, 0.75), (math.radians(90), 0, 0))
    ow = []; rr = random.Random(9)
    for i in range(30):
        hh = rr.uniform(8, 30)
        ow.append(W.box((8 + rr.uniform(0, 6), -80 + i * 8, hh / 2), (5, 6, hh), W.M['bld']))
        for z in range(2, int(hh), 3):
            if rr.random() < 0.35: ow.append(W.box((5.4, -80 + i * 8 + rr.uniform(-2, 2), z), (0.05, 1, 1.2), W.M['winc'] if rr.random() < 0.6 else W.M['win']))
        ow.append(W.box((3.4, -80 + i * 8, 5.5), (0.3, 0.3, 0.2), W.mat("busl", (0.7, 0.9, 1.0), emit=20)))
    bpy.ops.object.empty_add(); pv = bpy.context.object
    for o in ow: o.parent = pv
    pv.keyframe_insert("location", frame=F0); pv.location.y = -9 * DUR; pv.keyframe_insert("location", frame=F1)
    for fc in pv.animation_data.action.fcurves:
        for kp in fc.keyframe_points: kp.interpolation = 'LINEAR'
        fc.extrapolation = 'LINEAR'
    W.sbox((10, 0, -0.1), (30, 400, 0.1), W.M['snow'])
    cam_anim([(F0, (-0.6, -1.4, 1.6), (0.95, 1.2, 1.15), 28), (F1, (-0.4, -0.8, 1.55), (0.95, 1.2, 1.15), 34)])
elif S == 17:   # سرد و خاموش — outside: the lit night bus slides through the dark snowy street
    setup(warm=0.3, haze=0.012); W.city(warm=0.3, lamps_on=False, warm_p=0.1)
    BUSX = W.mat("busx", (0.12, 0.2, 0.22), rough=0.5); BWIN = W.mat("bwin", (0.6, 0.9, 1.0), emit=2.5)
    bpy.ops.object.empty_add(); bus = bpy.context.object
    parts = [W.box((-1.6, 0, 1.7), (2.6, 12, 2.8), BUSX)]
    for y in range(-5, 6, 2): parts.append(W.box((-0.28, y, 2.1), (0.03, 1.5, 0.9), BWIN))
    parts.append(W.box((-0.27, 1.1, 2.0), (0.03, 0.5, 0.55), W.M['hood'] if 'hood' in W.M else W.mat("sil", (0.01, 0.01, 0.01))))
    for p in parts: p.parent = bus
    W.plight((-1.6, 0, 3.2), 0, (0.6, 0.9, 1), 0.5)
    for sgn in (-1, 1):
        l = W.spot((-1.6, 6.2 * 1, 1.0), (math.radians(-90), 0, 0), 300, (1, 0.95, 0.8), 40); l.rotation_euler = (math.radians(90), 0, 0); l.location.x += sgn * 0.8; l.parent = bus
    bus.location = (0, -2, 0); bus.keyframe_insert("location", frame=F0); bus.location = (0, -2 + 7 * DUR, 0); bus.keyframe_insert("location", frame=F1)
    for fc in bus.animation_data.action.fcurves:
        for kp in fc.keyframe_points: kp.interpolation = 'LINEAR'
        fc.extrapolation = 'LINEAR'
    cam_anim([(F0, (3.6, 10, 1.2), (-1.0, 4, 2.0), 26), (F1, (3.6, 10.5, 1.2), (-1.0, 14, 2.0), 26)])
    snow((0, 10, 0), (6, 8), (0, 7), 900)
elif S == 18:   # هرگز — the red scarf half buried; snow covers it; his boots
    setup(warm=0.25, haze=0.01); W.city(n=3, warm=0.25, warm_p=0.1)
    W.scarf([(-0.45, 30.3, 0.215), (-0.25, 30.36, 0.22), (-0.05, 30.32, 0.215), (0.15, 30.4, 0.22), (0.32, 30.52, 0.215), (0.42, 30.7, 0.22), (0.5, 30.9, 0.215)], r=0.065)
    cover = W.box((0.1, 30.5, 0.17), (1.4, 1.4, 0.04), W.M['snow'])
    cover.keyframe_insert("location", frame=F0); cover.location.z = 0.252; cover.keyframe_insert("location", frame=F1)
    lead_anim((0.05, 29.75, 0.2), 0, 'idle', case=False, emo={'neck': 28, 'head': 20}, rim=0)
    W.plight((0.2, 30.4, 1.6), 3, (0.6, 0.85, 1.0), 0.6)
    cam_anim([(F0, (0.1, 31.2, 1.7), (0.05, 30.3, 0.15), 28), (F1, (0.1, 31.05, 1.35), (0.05, 30.3, 0.15), 32)])
    snow((0.1, 30.3, 0), (1.4, 1.4), (0, 2.2), 380, big=0.6)
elif S == 19:   # باور نکنم — rooftop ledge, he plays
    setup(warm=0.25, haze=0.015); W.city(warm=0.25, lamps_on=False, warm_p=0.12); top = W.rooftop(0, -2, 30)
    root, arm = lead_anim((-1.0, 2.3, top - 0.86), 0, None, pose='write', case=False, emo=None); strum(arm)
    W.guitar((-1.0, 2.62, top + 0.32), (math.radians(-15), math.radians(-78), 0))
    W.guitar_case((0.2, 2.2, top + 0.12), (0, math.radians(90), math.radians(90)))
    W.plight((-1.0, 1.2, top + 1.2), 8, (0.6, 0.85, 1.0), 1.0)
    cam_anim([(F0, (0.9, 4.9, top + 0.9), (-1.0, 2.5, top + 0.25), 30), (F1, (0.5, 4.4, top + 0.8), (-1.0, 2.5, top + 0.25), 35)])
    snow((-1, 3, top - 3), (5, 5), (0, 7), 700)
elif S == 20:   # عهد و پیمان ما — guitar on his lap, the carved heart filling with snow
    setup(warm=0.25, haze=0.01); W.city(n=4, warm=0.25, lamps_on=False, warm_p=0.12); top = W.rooftop(0, -2, 30)
    root, arm = lead_anim((-1.0, 2.3, top - 0.86), 0, None, pose='write', case=False, emo=None); strum(arm)
    W.guitar((-1.0, 2.62, top + 0.32), (math.radians(-15), math.radians(-78), 0))
    hm = heart_mesh((-0.35, 2.45, top + 0.005), 0.14, W.M['track'], (math.radians(90), 0, 0))
    hm.keyframe_insert("scale", frame=F0); hm.scale = (1, 0.15, 1); hm.keyframe_insert("scale", frame=F1)
    W.plight((-0.6, 2.0, top + 1.0), 6, (0.6, 0.85, 1.0), 0.6)
    cam_anim([(F0, (-0.45, 1.55, top + 1.25), (-0.65, 2.55, top + 0.1), 30), (F1, (-0.4, 1.7, top + 1.1), (-0.6, 2.55, top + 0.1), 34)])
    snow((-0.6, 2.4, top - 0.2), (1.5, 1.5), (0, 2.5), 350, big=0.6)
elif S == 21:   # شد فراموش — crane up and away, the wind spiral returns
    setup(warm=0.25, haze=0.012); W.moon((-30, 200, 70), 7)
    W.city(warm=0.25, lamps_on=False, warm_p=0.08); top = W.rooftop(0, -2, 30)
    root, arm = lead_anim((-1.0, 2.3, top - 0.86), 0, None, pose='write', case=False, emo=None); strum(arm, 0.9)
    W.guitar((-1.0, 2.62, top + 0.32), (math.radians(-15), math.radians(-78), 0))
    sw = snow((-1, 2.3, top), (1.8, 1.8), (0, 2.4), 240, fall=0.2, drift=0.0, big=1.4)
    sw.keyframe_insert("rotation_euler", frame=F0); sw.rotation_euler = (0, 0, math.radians(140)); sw.keyframe_insert("rotation_euler", frame=F1)
    cam_anim([(F0, (1.2, -2.5, top + 2.0), (-1.0, 2.5, top), 28), (F1, (6, -22, top + 26), (-1.0, 20, top - 8), 24)])
    snow((0, 6, top - 10), (20, 22), (0, 40), 1500, big=1.6)

# extend motion through the transition handles
for ob in sc.objects:
    ad = ob.animation_data
    if ad and ad.action and (ob.type == 'CAMERA' or ob.name.startswith('flakes') or ob in ROOTS):
        for fc in ad.action.fcurves:
            if fc.data_path in ('location', 'rotation_euler'): fc.extrapolation = 'LINEAR'
W.finalize()
sc.render.image_settings.file_format = 'PNG'
if STILL:
    sc.frame_set(STILL); sc.render.filepath = os.path.join(OUT, f"still_{SHOT:02d}_{STILL:04d}.png")
    bpy.ops.render.render(write_still=True)
else:
    sc.render.filepath = os.path.join(OUT, "####")
    bpy.ops.render.render(animation=True)
