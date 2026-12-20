# MV6 v4b (shots11): per-frame strum curve (stroke lands on each guitar onset), wrist lag/flex, code-built gloved hands on the AI body
# MV6 v4 (shots10): shots 19-21 use the AI-made lead (char3d/lead_ai.glb via LEADGLB)
# MV6 v3c (shots9): NOLEAD=1 hides lead+guitar for AI comp plates; PROJ=1 exports camera projection json and exits
# MV6 «آه ای صبا» v3 — 21 animated shots (real guitar rig, knit gloves, sodium light, DOF snow), full code + 3D, with acting, handles for transitions.
# usage: blender -b --factory-startup -P shots7.py -- <shot 1..21> <outdir> [still_frame]
import bpy, sys, os, math, random, bmesh
from mathutils import Vector, Matrix, Euler, Quaternion
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
argv = sys.argv[sys.argv.index("--") + 1:]
SHOT = int(argv[0]); OUT = argv[1]
if SHOT in (19, 20, 21) and not os.environ.get('NOAI'): os.environ['LEADGLB'] = os.path.join(HERE, 'char3d', 'lead_ai.glb'); STILL = argv[2] if len(argv) > 2 else None
bpy.ops.wm.read_factory_settings(use_empty=True)
import world6 as W
import guitar8 as GT
import json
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
DOF_F = float(os.environ.get("DOFF", "2.4")); FOCUS = None
if STILL == 'mid': STILL = (F0 + F1) // 2
elif STILL: STILL = int(STILL)
# ---------------- helpers
def setup(**k):
    W.setup(res=(RX, RY), samples=SAMPLES, **k)
    sc.view_settings.view_transform = 'AgX'
    try: sc.view_settings.look = 'AgX - Medium High Contrast'
    except Exception: pass
    sc.view_settings.exposure = 0.35
    bg = sc.world.node_tree.nodes["Background"]; bg.inputs[0].default_value = (0.006, 0.016, 0.028, 1)
    for o in sc.objects:
        if o.type == 'LIGHT' and o.data.type == 'SUN': o.data.energy = 0.16
    fm = W.M['flake'].node_tree.nodes["Principled BSDF"]; fm.inputs["Emission Strength"].default_value = 0.35
    fm.inputs["Base Color"].default_value = (0.85, 0.9, 1.0, 1)
    try: fm.inputs["Transmission Weight"].default_value = 0.0
    except Exception: pass
    sc.cycles.max_bounces = 6; sc.cycles.diffuse_bounces = 3
    W.M['paper'] = KRAFT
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
    c.data.dof.use_dof = True; c.data.dof.aperture_fstop = DOF_F
    for k in keys:
        f, loc, look = k[0], k[1], k[2]
        c.data.dof.focus_distance = (Vector(look) - Vector(loc)).length if FOCUS is None else FOCUS
        c.data.dof.keyframe_insert("focus_distance", frame=f)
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
        sz = rr.uniform(0.008, 0.02) * big
        bmesh.ops.create_icosphere(bm, subdivisions=1, radius=sz, matrix=Matrix.Translation(p))
    bm.to_mesh(me); bm.free()
    o = bpy.data.objects.new("flakes", me); sc.collection.objects.link(o); me.materials.append(W.M['flake'])
    for pg in me.polygons: pg.use_smooth = True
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
_orig_spot = W.spot
def _sodium_spot(loc, rot, energy, col, size=80):
    l = _orig_spot(loc, rot, energy * (1.6 if size >= 90 else 1.0), (1.0, 0.5, 0.16) if size >= 90 else col, size)
    if size >= 90: l.data.spot_blend = 0.85; l.data.shadow_soft_size = 0.35
    return l
W.spot = _sodium_spot

def lead_anim(loc, face, base='idle', path=None, case=True, emo=SAD, offset=0, rim=0, rimcol=(1, 0.6, 0.3), pose=None):
    """base: 'idle' | 'walk' | None (static pose); path: end location for walking (linear over shot)"""
    root, arm = W.char.add_lead(sc, loc, face, pose or 'none')
    ROOTS.append(root)
    if not os.environ.get('LEADGLB'): GT.gloves(arm, sc); gloves()
    else:
        GT.FINGER_R = {k: v * 1.12 for k, v in GT.FINGER_R.items()}
        for o in GT.gloves(arm, sc):
            if o.name.startswith('cuff_'): bpy.data.objects.remove(o, do_unlink=True)
    hm = W.char._mat('hoodie', (0.04, 0.04, 0.045)); b_ = hm.node_tree.nodes["Principled BSDF"]
    b_.inputs["Base Color"].default_value = (0.03, 0.032, 0.036, 1)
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
LETTERWIN = W.mat("herwindow", (1.0, 0.55, 0.22), emit=0.55)
KRAFT = W.mat("kraft", (0.62, 0.5, 0.36), rough=0.9)
def ribbon(points, width=0.16, m=None, twist=0.0, fringe=True):
    """flat knitted scarf strip along points, with fringe at the end"""
    me = bpy.data.meshes.new("scarf"); bm = bmesh.new(); pts = [Vector(p) for p in points]
    # resample smoothly
    sm = []
    for i in range(len(pts) - 1):
        for k in range(6):
            t = k / 6; a, b = pts[i], pts[i + 1]
            pa = pts[i - 1] if i > 0 else a; pb = pts[i + 2] if i + 2 < len(pts) else b
            sm.append(0.5 * ((2 * a) + (-pa + b) * t + (2 * pa - 5 * a + 4 * b - pb) * t * t + (-pa + 3 * a - 3 * b + pb) * t ** 3))
    sm.append(pts[-1])
    rows = []
    for i, p in enumerate(sm):
        d = (sm[min(i + 1, len(sm) - 1)] - sm[max(i - 1, 0)]).normalized()
        side = d.cross(Vector((0, 0, 1)) if abs(d.z) < 0.9 else Vector((1, 0, 0))).normalized()
        ang = twist * i / len(sm); side = Quaternion(d, ang) @ side
        nrm = side.cross(d).normalized()
        rows.append([bm.verts.new(p + side * width / 2 * u + nrm * 0.004 * math.sin(u * 9 + i)) for u in (-1, -0.5, 0, 0.5, 1)])
    for i in range(len(rows) - 1):
        for j in range(4): bm.faces.new((rows[i][j], rows[i][j + 1], rows[i + 1][j + 1], rows[i + 1][j]))
    if fringe:
        d = (sm[-1] - sm[-2]).normalized()
        for j in range(9):
            u = -1 + 2 * j / 8; a = sm[-1] + (rows[-1][4].co - sm[-1]) * u
            bmesh.ops.create_cone(bm, cap_ends=False, segments=4, radius1=0.004, radius2=0.002, depth=0.07,
                                  matrix=Matrix.Translation(a + d * 0.035) @ Vector((0, 0, 1)).rotation_difference(d).to_matrix().to_4x4())
    bm.to_mesh(me); bm.free(); o = bpy.data.objects.new("scarf", me); sc.collection.objects.link(o)
    sol = o.modifiers.new("t", "SOLIDIFY"); sol.thickness = 0.012
    o.modifiers.new("s", "SUBSURF").levels = 1
    for pg in me.polygons: pg.use_smooth = True
    me.materials.append(m or W.M['scarf']); return o
W.scarf = lambda points, m=None, r=0.06: ribbon(points, width=r * 2.0, m=m)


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
    cam_anim([(F0, (-0.9, 20.2, 0.5), (1.2, 20.35, 0.55), 28), (F1, (-0.9, 20.2 + 0.92 * DUR, 0.5), (1.2, 20.35 + 0.92 * DUR, 0.55), 28)], 'LINEAR')
    snow((1, 22, 0), (4, 6), (0, 4), 700, big=0.8)
elif S == 6:    # من در پی‌اش — her red scarf on the lamp in the foreground, he follows her footprints
    setup(warm=0.6); W.city(n=4, warm=0.6, notree=(30, 60))
    footprints(38, 50, 4.0, W.M['track'], 0.42, True, 1)
    W.lamp_post(3.3, 43.4, -1, True, 0.6)
    sc_ = W.scarf([(3.35, 43.45, 2.7), (3.45, 43.35, 2.35), (3.38, 43.5, 2.0), (3.52, 43.4, 1.65), (3.45, 43.55, 1.35)], r=0.09)
    wobble(sc_, "rotation_euler", 0.08, 14)
    lead_anim((4.0, 38.8, 0.2), 0, 'walk', path=walkpath((4.0, 38.8, 0.2)), emo={'neck': 22, 'head': 16})
    cam_anim([(F0, (2.9, 45.9, 1.95), (3.9, 39.5, 1.1), 30), (F1, (2.95, 46.1, 1.85), (3.9, 41.0, 1.1), 30)])
    snow((3.5, 43, 0), (3, 4), (0, 4), 700)
elif S == 7:    # کو به کو افتادم — high crane over the snowy crossroads; he drifts across, lost
    setup(warm=0.8, haze=0.012); W.city(warm=0.8, notree=(8, 30))
    fa = -35; d = (-math.sin(math.radians(fa)), math.cos(math.radians(fa)))
    st = (-1.5, 14.0, 0)
    lead_anim(st, fa, 'walk', path=(st[0] + d[0] * 0.92 * DUR, st[1] + d[1] * 0.92 * DUR, 0), emo={'neck': 18, 'head': 12}, rim=0)
    cam_anim([(F0, (-4.0, 8.0, 9.0), (-0.5, 16.0, 0), 30), (F1, (-6.0, 10.0, 13.0), (1.0, 17.5, 0), 30, -12)])
    snow((-1, 14, 0), (8, 8), (0, 14), 900, big=1.4)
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
    lt = W.letter((0, 0, 0)); lt.scale = tuple(v * 1.8 for v in lt.scale)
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
    lt = W.letter((0, 0, 0)); lt.scale = tuple(v * 1.8 for v in lt.scale)
    flyer(lt, [(-3.5, 26.6, 12.0), (-2.4, 26.8, 13.3), (-1.4, 27.0, 14.3), (-0.6, 27.1, 15.1)], (4, 3, 5))
    W.plight((0, 0, 0), 4, (1, 1, 0.9), 0.1); bpy.context.object.parent = lt
    cam_anim([(F0, (-4.5, 23.4, 12.4), (-3.3, 26.8, 12.3), 34), (F1, (-1.8, 23.6, 15.0), (-0.7, 27.3, 15.0), 34)])
    snow((-2, 26, 10), (5, 3), (0, 8), 600)
elif S == 13:   # این پیام مرا — the letter lands on her warm window; the red scarf hangs below
    setup(warm=0.6, haze=0.01)
    W.facade(0, 30, 10, 4, 18, 1, 0.0)
    W.sbox((0, 27.9, 15.5), (10, 0.9, 0.3), W.M['snow'])
    W.box((0.8, 27.95, 17.0), (1.4, 0.05, 1.6), LETTERWIN); W.plight((0.8, 27.3, 17.0), 60, (1, 0.6, 0.3), 0.5)
    W.scarf([(1.4, 27.75, 16.0), (1.5, 27.7, 15.5), (1.42, 27.72, 15.0), (1.55, 27.7, 14.5)], r=0.09)
    lt = W.letter((0, 0, 0)); lt.scale = tuple(v * 1.8 for v in lt.scale)
    flyer(lt, [(-0.4, 27.2, 15.4), (0.2, 27.5, 16.3), (0.75, 27.82, 16.85), (0.8, 27.86, 16.9)], (2, 2, 1))
    cam_anim([(F0, (-0.8, 22.6, 15.4), (0.4, 27.8, 16.4), 30), (F1, (-0.3, 23.4, 16.0), (0.7, 27.9, 16.8), 34)])
    snow((0.5, 26, 13), (3, 2), (0, 6), 500)
elif S == 14:   # بی‌چراغ رویت — from behind him in the street: her window goes dark above, the letter slides down the glass
    setup(warm=0.5, haze=0.012)
    W.facade(0, 30, 10, 4, 18, 1, 0.0, dark=True)
    W.sbox((0, 27.9, 15.5), (10, 0.9, 0.3), W.M['snow'])
    W.sbox((0, 22, -0.05), (30, 30, 0.1), W.M['snow']); W.lamp_post(3.6, 25.0, 1, True, 0.6)
    W.box((0.8, 27.95, 17.0), (1.4, 0.05, 1.6), LETTERWIN); hl = W.plight((0.8, 27.3, 17.0), 60, (1, 0.6, 0.3), 0.5)
    key_emit(LETTERWIN, [(sc.frame_start, 0.55), (F(37.0), 0.55), (F(37.0) + 3, 0.0)]); key_energy(hl, [(sc.frame_start, 60), (F(37.0) + 2, 0)])
    W.scarf([(1.4, 27.75, 16.0), (1.5, 27.7, 15.5), (1.42, 27.72, 15.0), (1.55, 27.7, 14.5)], r=0.09)
    lt = W.letter((0, 0, 0)); lt.scale = tuple(v * 1.8 for v in lt.scale)
    lt.location = (0.8, 27.86, 16.9); lt.rotation_euler = (math.radians(90), 0, 0.1); lt.keyframe_insert("location", frame=F(37.3)); lt.keyframe_insert("rotation_euler", frame=F(37.3))
    lt.location = (1.0, 27.4, 13.0); lt.rotation_euler = (math.radians(140), 0.6, 0.9); lt.keyframe_insert("location", frame=F1 + HND); lt.keyframe_insert("rotation_euler", frame=F1 + HND)
    r_, a_ = lead_anim((0.5, 23.0, 0.0), 0, 'idle', emo={'neck': -30, 'head': -22}, rim=0)
    emo_keys(a_, [(F0, {'neck': ('X', 0), 'head': ('X', 0)}), (F(37.2), {'neck': ('X', 0), 'head': ('X', 0)}), (F(38.2), {'neck': ('X', 34), 'head': ('X', 26)})])
    cam_anim([(F0, (-0.3, 20.5, 0.4), (0.8, 27.9, 6.6), 14), (F1, (-0.2, 20.9, 0.45), (0.8, 27.9, 6.4), 15)])
    snow((0.5, 24, 0), (4, 5), (0, 16), 1100)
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
    BUSX = W.mat("busx", (0.12, 0.2, 0.22), rough=0.5); BWIN = W.mat("bwin", (1.0, 0.72, 0.42), emit=0.9)
    bpy.ops.object.empty_add(); bus = bpy.context.object
    parts = [W.box((-1.6, 0, 1.7), (2.6, 12, 2.8), BUSX)]
    for y in range(-5, 6, 2): parts.append(W.box((-0.28, y, 2.1), (0.03, 1.5, 0.9), BWIN))
    SIL = W.mat("sil", (0.008, 0.008, 0.01))
    for yy in (-3.1, 1.0, 2.9):
        parts.append(W.sph((-0.34, yy, 2.28), 0.17, SIL, (1, 1, 1.2), 12))
        parts.append(W.box((-0.34, yy, 1.85), (0.06, 0.62, 0.42), SIL))
    for p in parts: p.parent = bus
    W.plight((-1.6, 0, 3.2), 0, (0.6, 0.9, 1), 0.5)
    for sgn in (-1, 1):
        l = W.spot((-1.6, 6.2 * 1, 1.0), (math.radians(-90), 0, 0), 300, (1, 0.95, 0.8), 40); l.rotation_euler = (math.radians(90), 0, 0); l.location.x += sgn * 0.8; l.parent = bus
    bus.location = (0, -2, 0); bus.keyframe_insert("location", frame=F0); bus.location = (0, -2 + 7 * DUR, 0); bus.keyframe_insert("location", frame=F1)
    for fc in bus.animation_data.action.fcurves:
        for kp in fc.keyframe_points: kp.interpolation = 'LINEAR'
        fc.extrapolation = 'LINEAR'
    cam_anim([(F0, (5.8, 13, 1.5), (-1.0, 5, 2.2), 24), (F1, (5.8, 13.4, 1.5), (-1.0, 15, 2.2), 24)])
    snow((0, 10, 0), (6, 8), (0, 7), 900)
elif S == 18:   # هرگز — the red scarf half buried; snow covers it; his boots
    setup(warm=0.25, haze=0.01); W.city(n=3, warm=0.25, warm_p=0.1)
    W.scarf([(-0.45, 30.3, 0.215), (-0.25, 30.36, 0.22), (-0.05, 30.32, 0.215), (0.15, 30.4, 0.22), (0.32, 30.52, 0.215), (0.42, 30.7, 0.22), (0.5, 30.9, 0.215)], r=0.065)
    cover = W.box((0.1, 30.5, 0.17), (1.4, 1.4, 0.04), W.M['snow'])
    for o_ in [o for o in sc.objects if o.name.startswith('scarf')]: o_.location.z += 0.035
    cover.location.z = 0.15; cover.keyframe_insert("location", frame=F0); cover.location.z = 0.262; cover.keyframe_insert("location", frame=F1)
    lead_anim((0.05, 29.75, 0.2), 0, 'idle', case=False, emo={'neck': 28, 'head': 20}, rim=0)
    W.plight((0.2, 30.4, 1.6), 3, (0.6, 0.85, 1.0), 0.6)
    cam_anim([(F0, (0.1, 31.2, 1.7), (0.05, 30.3, 0.15), 28), (F1, (0.1, 31.05, 1.35), (0.05, 30.3, 0.15), 32)])
    snow((0.1, 30.3, 0), (1.4, 1.4), (0, 2.2), 380, big=0.6)
elif S in (19, 20, 21):   # باور نکنم / عهد و پیمان ما / شد فراموش — he plays on the rooftop ledge
    setup(warm=0.35, haze=0.012); W.moon((-30, 200, 70), 7)
    W.city(n=(4 if S == 20 else 9), warm=0.35, lamps_on=True, warm_p=0.14); top = W.rooftop(0, -2, 30)
    PL = (-1.0, 2.3, top - 0.86)
    rb = random.Random(5)
    for k in range(9):   # the city behind the roof, so it is never an empty wall of sky
        W.facade(-26 + k * 6.5 + rb.uniform(-1, 1), -24 - rb.uniform(0, 14), 6, 8, rb.choice((24, 33, 42, 51)), 1, 0.3)
    root, arm = lead_anim(PL, 0, None, case=False, emo=None)
    GT.base_pose(arm, CH)
    if os.environ.get('LEADGLB'):
        # sit ON the snowy ledge: lift the figure until no part of the seat sinks below the ledge surface
        bpy.context.view_layer.update(); dg = bpy.context.evaluated_depsgraph_get()
        body = GT.body_mesh(arm)
        for o in sc.objects:
            if o.parent == arm or o is body: o.hide_viewport = True
        dg.update()
        def surf(x, y):
            hit = sc.ray_cast(bpy.context.evaluated_depsgraph_get(), Vector((x, y, top + 3)), Vector((0, 0, -1)))
            return hit[1].z if hit[0] else -99
        sx = PL[0] + 0.7
        ztop = top; edge = -2 + 9 / 2 + 0.225     # parapet snow cap (world6.rooftop): top surface z, front edge y
        for o in sc.objects:
            if o.parent == arm or o is body: o.hide_viewport = False
        bpy.context.view_layer.update(); dg = bpy.context.evaluated_depsgraph_get()
        ev = body.evaluated_get(dg); me = ev.to_mesh(); Mw = ev.matrix_world
        gi = {g_.index for g_ in body.vertex_groups if g_.name in ('hips', 'thigh_L', 'thigh_R', 'spine')}
        okv = [sum(g_.weight for g_ in v.groups if g_.group in gi) > 0.5 for v in body.data.vertices]
        P_ = [(Mw @ v.co) for v in me.vertices if okv[v.index]]
        P_ = [p for p in P_ if p.y < edge - 0.015]
        zs = [p.z for p in P_]
        if zs: print('SEATDBG', round(min(zs) - ztop, 3), round(min(p.y for p in P_), 3), round(max(p.y for p in P_), 3), len(P_))
        ev.to_mesh_clear()
        lift = max(0.0, ztop + 0.012 - min(zs)) if zs else 0.0
        print('SEAT', round(ztop, 3), round(edge - PL[1], 3), round(lift, 3))
        root.location.z += lift; bpy.context.view_layer.update()
    g = GT.build_guitar(sc); GT.place_guitar(arm, g)
    ON = [t for t in json.load(open(os.path.join(HERE, 'onsets8.json')))['onsets'] if B[S - 1] - 0.4 < t < (59.3 if S == 21 else B[S] + 0.4)]
    BEATS = json.load(open(os.path.join(HERE, 'onsets8.json')))['beats']
    def chord_at(t):
        k = sum(1 for b in BEATS if b <= t) // 4
        return [0, 1, 2, 1][k % 4]
    cache = {}
    if os.environ.get('LEADGLB'):   # thick AI sleeve rests on the guitar: only hands/fingers count for the solve
        _sp = GT.side_pen
        GT.side_pen = lambda parts, side: _sp([(b, n) for b, n in parts if not b.startswith(('forearm', 'upperarm', 'thigh'))], side)
        def _solve_keepcurl(arm, g, CH, **kw):
            # a strumming hand keeps its loose fist: lift the hand off the top instead of straightening fingers
            r = 0.0; l = 0.0; lifts = {}
            for it in range(22):
                GT.hold(arm, g, CH, r_out=r, l_out=l, lifts=lifts, rcurl=1.0, **kw)
                w, c, parts = GT.penetration(arm, g, all_parts=True)
                pr, pl = GT.side_pen(parts, 'R'), GT.side_pen(parts, 'L')
                if pr == 0 and pl == 0: break
                if pr: r += 0.006
                bad = {b.split('_')[0] for b, n in parts if b.endswith('_L') and n and b.split('_')[0] in GT.CURL}
                if bad:
                    for f in bad: lifts[f] = lifts.get(f, 0.0) + 0.006
                elif pl: l += 0.005
            GT.kw_rc[0] = 1.0
            return r, l, lifts, parts
        GT.solve = _solve_keepcurl
    def offs(ch, st):
        if (ch, st) not in cache:
            r_, l_, lf_, _ = GT.solve(arm, g, CH, fret=2.5, strum=st, chord=ch)
            print('OFFS', ch, st, round(r_,3), round(l_,3), lf_, round(GT.kw_rc[0],2), _[:6] if _ else _)
            cache[(ch, st)] = (r_ + (0.016 if os.environ.get('LEADGLB') else 0.006), l_ + (0.01 if os.environ.get('LEADGLB') else 0.004), lf_, GT.kw_rc[0] * 0.95)
        return cache[(ch, st)]
    # ---- strum curve: hand rests at one end, each stroke takes ~0.09 s and crosses the strings ON the onset
    STR = []; last = -9; d = 1
    for t in ON:
        if t - last < 0.17: continue
        STR.append((t, d)); last = t; d = -d
    def s_at(t):
        pos = -STR[0][1] if STR else 0.0
        for tk, dk in STR:
            a0, a1 = tk - 0.075, tk + 0.03
            if t < a0: break
            if t >= a1: pos = dk; continue
            u = (t - a0) / (a1 - a0); u = u * u * (3 - 2 * u)
            return pos + (dk - pos) * u
        return pos
    def offs_i(ch, st):
        q = [-1.0, -0.5, 0.0, 0.5, 1.0]
        i = max(0, min(3, int((st + 1) / 0.5))); u = (st - q[i]) / 0.5
        A_, B_ = offs(ch, q[i]), offs(ch, q[i + 1])
        lf = {k: A_[2].get(k, 0) * (1 - u) + B_[2].get(k, 0) * u for k in set(A_[2]) | set(B_[2])}
        return A_[0] * (1 - u) + B_[0] * u, A_[1] * (1 - u) + B_[1] * u, lf, A_[3] * (1 - u) + B_[3] * u
    CHG = sorted({(sum(1 for b in BEATS if b <= x) // 4) for x in [ (f - 1) / FPS for f in range(sc.frame_start, sc.frame_end + 1)]})
    def change_lift(t):
        # fingers come off the strings for ~0.12 s around each chord change (every 4 beats)
        bt = [b for i, b in enumerate(BEATS) if i % 4 == 0]
        dmin = min([abs(t - b) for b in bt] or [9])
        return max(0.0, 1 - dmin / 0.12) * 0.022
    keys = []
    up_side_v = GT.gdir(g, (-(1 if GT.gdir(g, (1, 0, 0)).z < 0 else -1), 0, 0))
    for f in range(sc.frame_start - 1, sc.frame_end + 2):
        t = (f - 1) / FPS; st = s_at(t); v = (s_at(t + 0.5 / FPS) - s_at(t - 0.5 / FPS)) * FPS
        ch = chord_at(t + 0.06)
        r_, l_, lf_, rc_ = offs_i(ch, st)
        cl = change_lift(t)
        if cl: lf_ = {k: lf_.get(k, 0) + cl for k in ('index', 'middle', 'ring', 'pinky')}
        br = 2.2 * math.sin(2 * math.pi * t / 3.6)
        sway = 1.5 * math.sin(2 * math.pi * t / 1.76)
        GT.hold(arm, g, CH, fret=2.5, strum=st * 0.95, chord=ch, breathe=br, r_out=r_, l_out=l_, lifts=lf_, rcurl=rc_,
                extra=(('rot', 'head', 'X', 3 * math.sin(2 * math.pi * t / 0.88)), ('rot', 'chest', 'Z', sway)))
        # wrist lag: the hand trails the forearm through the stroke, then snaps through
        bpy.context.view_layer.update()
        pb = arm.pose.bones['hand_R']; Mw = arm.matrix_world
        dvec = (Mw.to_3x3() @ (pb.tail - pb.head)).normalized()
        ax = dvec.cross(up_side_v)
        if ax.length > 1e-4:
            axl = tuple((Mw.inverted().to_3x3() @ ax.normalized()).normalized())
            W.char._rot_bone(arm, 'hand_R', axl, max(-14, min(14, -1.1 * v)))
        GT.key_all(arm, f); keys.append((f, st))
    sc.frame_set(keys[len(keys) // 2][0]); w_, c_, pp = GT.penetration(arm, g); print("GTR_PEN", S, round(w_ * 1000, 1), c_, pp)
    gc = g.matrix_world @ Vector((0, 0, 0.12))
    bpy.ops.object.light_add(type='AREA', location=tuple(gc + Vector((0.35, 1.1, 0.7)))); al = bpy.context.object
    al.data.energy = 9 if S != 21 else 14; al.data.size = 0.8; al.data.color = (1.0, 0.66, 0.36)
    al.rotation_euler = (gc - al.location).to_track_quat('-Z', 'Y').to_euler(); al.visible_camera = False
    if S == 19:   # 3/4 front, slow push in: whole figure, hands readable
        W.plight((PL[0] + 0.9, PL[1] + 1.6, top + 1.4), 18, (1.0, 0.62, 0.3), 0.6)      # warm key from the city
        W.plight((PL[0] - 1.0, PL[1] - 0.8, top + 1.8), 10, (0.55, 0.75, 1.0), 0.8)     # cold rim
        cam_anim([(F0, tuple(gc + Vector((0.9, 2.6, 0.35))), tuple(gc + Vector((0, 0, 0.15))), 40),
                  (F1, tuple(gc + Vector((0.6, 2.0, 0.25))), tuple(gc + Vector((0, 0, 0.15))), 44)])
        snow((PL[0], PL[1] + 1.5, top - 1), (3, 3), (0, 4), 700)
    elif S == 20:  # close on the strumming hand over the soundhole; the carved heart in the snow beside him
        hm = heart_mesh((PL[0] + 0.62, PL[1] + 0.05, top + 0.005), 0.12, W.M['track'], (math.radians(90), 0, 0))
        hm.keyframe_insert("scale", frame=F0); hm.scale = (1, 0.15, 1); hm.keyframe_insert("scale", frame=F1)
        W.plight((gc.x + 0.5, gc.y + 0.8, gc.z + 0.5), 6, (1.0, 0.62, 0.3), 0.3)
        W.plight((gc.x - 0.6, gc.y - 0.3, gc.z + 0.8), 4, (0.55, 0.75, 1.0), 0.5)
        sh = g.matrix_world @ Vector((0, -0.06, 0.15))
        cam_anim([(F0, tuple(sh + Vector((-0.55, 0.85, 0.32))), tuple(sh + Vector((0.0, 0, 0.02))), 42),
                  (F1, tuple(sh + Vector((-0.42, 0.8, 0.24))), tuple(sh + Vector((0.06, 0, 0.0))), 46)])
        snow((gc.x - 0.2, gc.y - 0.5, top - 0.2), (1.2, 0.7), (0, 2.2), 300, big=0.5)
    else:          # crane up and away while he keeps playing; snow spiral
        W.plight((PL[0] + 0.9, PL[1] + 1.6, top + 1.4), 16, (1.0, 0.62, 0.3), 0.6)
        sw = snow((PL[0], PL[1], top), (1.8, 1.8), (0, 2.4), 240, fall=0.2, drift=0.0, big=1.2)
        sw.keyframe_insert("rotation_euler", frame=F0); sw.rotation_euler = (0, 0, math.radians(140)); sw.keyframe_insert("rotation_euler", frame=F1)
        cam_anim([(F0, (1.2, 5.6, top + 1.2), (-1.0, 2.3, top + 0.1), 30), (F1, (6, 24, top + 24), (-1.0, 2.0, top - 4), 24)])
        snow((0, 6, top - 10), (20, 22), (0, 40), 1500, big=1.4)

# extend motion through the transition handles
for ob in sc.objects:
    ad = ob.animation_data
    if ad and ad.action and (ob.type == 'CAMERA' or ob.name.startswith('flakes') or ob in ROOTS):
        for fc in ad.action.fcurves:
            if fc.data_path in ('location', 'rotation_euler'): fc.extrapolation = 'LINEAR'
if S in (19, 20, 21) and (os.environ.get("NOLEAD") or os.environ.get("PROJ")):
    def _top(o):
        while o.parent: o = o.parent
        return o
    tops = set(ROOTS) | {g}
    if os.environ.get("PROJ"):
        from bpy_extras.object_utils import world_to_camera_view as w2c
        PTS = {"gc": gc, "gc_up": gc + Vector((0, 0, 0.5)), "seat": Vector((PL[0], PL[1], top)), "seat_l": Vector((PL[0] - 0.3, PL[1], top)), "seat_r": Vector((PL[0] + 0.3, PL[1], top))}
        res = {}
        for f in range(sc.frame_start, sc.frame_end + 1):
            sc.frame_set(f)
            res[f] = {k: tuple(round(x, 5) for x in w2c(sc, sc.camera, v)) for k, v in PTS.items()}
        json.dump({"F0": F0, "F1": F1, "start": sc.frame_start, "frames": res}, open(os.path.join(OUT, f"proj_{S:02d}.json"), "w"))
        print("PROJ_DONE"); sys.exit(0)
    for o in list(sc.objects):
        if _top(o) in tops:
            o.hide_render = True

W.finalize()
sc.render.image_settings.file_format = 'PNG'
if os.environ.get('FRAMES'):
    for fr in [int(x) for x in os.environ['FRAMES'].split(',')]:
        sc.frame_set(fr); sc.render.filepath = os.path.join(OUT, f"f_{SHOT:02d}_{fr:04d}.png"); bpy.ops.render.render(write_still=True)
    sys.exit(0)
if STILL:
    sc.frame_set(STILL); sc.render.filepath = os.path.join(OUT, f"still_{SHOT:02d}_{STILL:04d}.png"); dg_=bpy.context.evaluated_depsgraph_get(); cm=sc.camera.matrix_world; dv=(cm.to_3x3()@Vector((0,0,-1))).normalized(); hit=sc.ray_cast(dg_, cm.translation, dv); [print("SC", n, tuple(round(x,3) for x in arm.pose.bones[n].matrix.to_scale()), tuple(round(x,3) for x in bpy.data.objects[n+"_g"].matrix_world.to_scale())) for n in ("thumb_01_R","thumb_02_R","thumb_03_R","index_01_R")] if S in (19,20,21) and not os.environ.get("LEADGLB") else None; print("HIT", hit[0], hit[4].name if hit[4] else None, round((hit[1]-cm.translation).length,3) if hit[0] else None); print("CAM", tuple(round(c, 2) for c in sc.camera.matrix_world.translation), sc.camera.data.lens, sc.camera.data.dof.focus_distance)
    bpy.ops.render.render(write_still=True)
else:
    sc.render.filepath = os.path.join(OUT, "####")
    bpy.ops.render.render(animation=True)
