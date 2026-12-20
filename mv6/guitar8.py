# MV6 v3: a real acoustic guitar + a seated player rig that actually holds and strums it.
# Guitar local frame: +Z along the neck (toward headstock), X across the body, top (soundboard) faces -Y.
import bpy, bmesh, math, os
from mathutils import Vector, Matrix, Euler, Quaternion
from mathutils.bvhtree import BVHTree

def _m(name, col, rough=0.5, metal=0.0, emit=0, coat=0.0):
    m = bpy.data.materials.get(name)
    if m: return m
    m = bpy.data.materials.new(name); m.use_nodes = True
    b = m.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (*col, 1); b.inputs["Roughness"].default_value = rough
    b.inputs["Metallic"].default_value = metal
    try: b.inputs["Coat Weight"].default_value = coat
    except Exception: pass
    return m

def _sunburst():
    m = bpy.data.materials.get("g_top")
    if m: return m
    m = bpy.data.materials.new("g_top"); m.use_nodes = True; nt = m.node_tree
    b = nt.nodes["Principled BSDF"]; b.inputs["Roughness"].default_value = 0.35
    try: b.inputs["Coat Weight"].default_value = 0.6
    except Exception: pass
    tc = nt.nodes.new("ShaderNodeTexCoord"); sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    mth = nt.nodes.new("ShaderNodeVectorMath"); mth.operation = 'LENGTH'
    mp = nt.nodes.new("ShaderNodeMapping"); mp.inputs["Location"].default_value = (0, 0, 0.06)   # center lower bout
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].position = 0.08; ramp.color_ramp.elements[0].color = (0.62, 0.36, 0.12, 1)
    ramp.color_ramp.elements[1].position = 0.24; ramp.color_ramp.elements[1].color = (0.06, 0.025, 0.01, 1)
    # grain
    wave = nt.nodes.new("ShaderNodeTexWave"); wave.inputs["Scale"].default_value = 60; wave.inputs["Distortion"].default_value = 3
    mix = nt.nodes.new("ShaderNodeMix"); mix.data_type = 'RGBA'; mix.blend_type = 'MULTIPLY'; mix.inputs["Factor"].default_value = 0.18
    nt.links.new(tc.outputs["Object"], mp.inputs["Vector"])
    # radial distance in the XZ plane (top face)
    sxz = nt.nodes.new("ShaderNodeVectorMath"); sxz.operation = 'MULTIPLY'; sxz.inputs[1].default_value = (1, 0, 1)
    nt.links.new(mp.outputs["Vector"], sxz.inputs[0]); nt.links.new(sxz.outputs["Vector"], mth.inputs[0])
    nt.links.new(mth.outputs["Value"], ramp.inputs["Fac"])
    nt.links.new(tc.outputs["Object"], wave.inputs["Vector"])
    nt.links.new(ramp.outputs["Color"], mix.inputs[6]); nt.links.new(wave.outputs["Color"], mix.inputs[7])
    nt.links.new(mix.outputs[2], b.inputs["Base Color"])
    return m

def _halfw(z):
    lo = 0.19 ** 2 - (z + 0.06) ** 2; up = 0.142 ** 2 - (z - 0.135) ** 2
    a = math.sqrt(lo) if lo > 0 else 0.0; b = math.sqrt(up) if up > 0 else 0.0
    w = (a ** 6 + b ** 6) ** (1 / 6)   # soft max: gentle waist
    return w

def _outline(n=64):
    zs = [-0.25 + (0.277 - -0.25) * (0.5 - 0.5 * math.cos(math.pi * i / n)) for i in range(n + 1)]
    right = [(_halfw(z), z) for z in zs]
    pts = right + [(-x, z) for x, z in reversed(right[1:-1])]
    return pts

def _prism(bm, pts, y0, y1, mi):
    v0 = [bm.verts.new((x, y0, z)) for x, z in pts]; v1 = [bm.verts.new((x, y1, z)) for x, z in pts]
    f0 = bm.faces.new(v0); f1 = bm.faces.new(list(reversed(v1)))
    f0.material_index = mi; f1.material_index = mi
    n = len(pts)
    for i in range(n):
        f = bm.faces.new((v0[i], v0[(i + 1) % n], v1[(i + 1) % n], v1[i])); f.material_index = mi
    return f0, f1

def _boxbm(bm, c, s, mi, rot=None):
    M4 = Matrix.Translation(c) @ (rot.to_4x4() if rot else Matrix()) @ Matrix.Diagonal((*s, 1))
    r = bmesh.ops.create_cube(bm, size=1.0, matrix=M4)
    for f in {f for v in r['verts'] for f in v.link_faces}: f.material_index = mi

def _cylbm(bm, c, r, d, mi, axis='Y', seg=24, r2=None):
    rot = {'Y': Euler((math.pi / 2, 0, 0)), 'Z': Euler((0, 0, 0)), 'X': Euler((0, math.pi / 2, 0))}[axis].to_matrix().to_4x4()
    res = bmesh.ops.create_cone(bm, cap_ends=True, segments=seg, radius1=r, radius2=(r if r2 is None else r2), depth=d,
                                matrix=Matrix.Translation(c) @ rot)
    for f in {f for v in res['verts'] for f in v.link_faces}: f.material_index = mi

NUT, SCALE = 0.62, 0.64
TOP = -0.05            # soundboard plane y
FB = -0.062            # fretboard surface y (raised over top)
SY = -0.068            # strings y
def fret_z(n): return NUT - SCALE * (1 - 2 ** (-n / 12))

def build_guitar(sc, name="guitar"):
    mats = [_m("g_body", (0.05, 0.022, 0.01), 0.3, coat=0.6), _sunburst(), _m("g_black", (0.004, 0.004, 0.004), 0.6),
            _m("g_fb", (0.02, 0.012, 0.008), 0.55), _m("g_metal", (0.8, 0.78, 0.72), 0.25, 1.0),
            _m("g_bone", (0.85, 0.8, 0.7), 0.4), _m("g_neck", (0.22, 0.1, 0.04), 0.4, coat=0.4), _m("g_bind", (0.8, 0.75, 0.62), 0.4)]
    bm = bmesh.new()
    pts = _outline()
    _prism(bm, pts, TOP + 0.002, 0.05, 0)                              # body (sides + back)
    _prism(bm, [(x * 1.004, z * 1.0) for x, z in pts], TOP - 0.001, TOP + 0.002, 7)   # binding line
    _prism(bm, [(x * 0.985, z) for x, z in pts], TOP - 0.0025, TOP - 0.001, 1)         # sunburst top
    _cylbm(bm, (0, TOP - 0.0035, 0.135), 0.043, 0.002, 2, seg=40)      # soundhole
    _cylbm(bm, (0, TOP - 0.003, 0.135), 0.052, 0.0012, 7, seg=40)      # rosette
    # pickguard (teardrop under the hole, player's strumming side = -X... in local, picks side is x<0)
    pg = [(-0.03 - 0.06 * math.sin(t) ** 1.2, 0.1 - 0.09 * (1 - math.cos(t))) for t in [math.pi * i / 20 for i in range(21)]]
    pg = [(-0.035, 0.17)] + pg
    _boxbm(bm, (0, TOP - 0.006, -0.03), (0.17, 0.009, 0.03), 3)       # bridge
    _boxbm(bm, (0, TOP - 0.012, -0.022), (0.075, 0.004, 0.003), 5)    # saddle
    for i in range(6):                                                 # bridge pins
        _cylbm(bm, (-0.025 + 0.01 * i, TOP - 0.011, -0.04), 0.0025, 0.004, 5, seg=8)
    # neck: heel to nut, slight taper; fretboard on top
    for k in range(10):
        z0 = 0.24 + (NUT - 0.24) * k / 10; z1 = 0.24 + (NUT - 0.24) * (k + 1) / 10
        w = 0.056 - 0.012 * (k + 0.5) / 10
        _boxbm(bm, (0, -0.035, (z0 + z1) / 2), (w * 0.94, 0.03, z1 - z0 + 0.001), 6)
        _boxbm(bm, (0, FB + 0.004, (z0 + z1) / 2), (w, 0.008, z1 - z0 + 0.001), 3)
    _boxbm(bm, (0, -0.02, 0.23), (0.06, 0.05, 0.05), 6)               # heel
    _boxbm(bm, (0, -0.02, 0.36), (0.054, 0.08, 0.30), 6) if False else None
    for n in range(1, 20):                                             # frets
        z = fret_z(n)
        if z < 0.25: break
        w = 0.044 + 0.012 * (NUT - z) / (NUT - 0.24)
        _boxbm(bm, (0, FB - 0.0008, z), (w, 0.0016, 0.0016), 4)
    for n in (3, 5, 7, 9):
        _cylbm(bm, (0, FB - 0.0002, (fret_z(n - 1) + fret_z(n)) / 2), 0.0028, 0.0008, 5, seg=10)
    _boxbm(bm, (0, FB - 0.002, NUT), (0.046, 0.006, 0.005), 5)        # nut
    # headstock, angled back 13 deg
    hr = Euler((math.radians(-13), 0, 0)).to_matrix()
    hc = Vector((0, -0.045, NUT + 0.0)) + hr @ Vector((0, 0, 0.095))
    _boxbm(bm, hc, (0.075, 0.016, 0.18), 2, hr)
    for i in range(3):
        for s in (-1, 1):
            p = Vector((0, -0.045, NUT)) + hr @ Vector((0.0, 0, 0.04 + 0.05 * i))
            _cylbm(bm, p + Vector((s * 0.05, 0.006, 0)), 0.004, 0.03, 4, axis='X', seg=8)
            _boxbm(bm, p + Vector((s * 0.072, 0.006, 0)), (0.012, 0.004, 0.018), 5)
    me = bpy.data.meshes.new(name); bm.to_mesh(me); bm.free()
    for m in mats: me.materials.append(m)
    g = bpy.data.objects.new(name, me); sc.collection.objects.link(g)
    bev = g.modifiers.new("bev", "BEVEL"); bev.width = 0.0015; bev.segments = 2; bev.limit_method = 'ANGLE'
    for p in me.polygons: p.use_smooth = False
    # strings as one mesh of thin cylinders (from saddle to nut)
    sb = bmesh.new()
    for i in range(6):
        xb = -0.026 + 0.0104 * i; xn = -0.018 + 0.0072 * i
        a = Vector((xb, SY + 0.001, -0.022)); b = Vector((xn, SY + 0.0045, NUT))
        d = b - a; L = d.length; mid = (a + b) / 2
        q = Vector((0, 0, 1)).rotation_difference(d.normalized())
        res = bmesh.ops.create_cone(sb, cap_ends=False, segments=5, radius1=0.0007 + 0.00018 * (5 - i), radius2=0.0007 + 0.00018 * (5 - i), depth=L,
                                    matrix=Matrix.Translation(mid) @ q.to_matrix().to_4x4())
    sme = bpy.data.meshes.new(name + "_str"); sb.to_mesh(sme); sb.free(); sme.materials.append(mats[4])
    st = bpy.data.objects.new(name + "_str", sme); sc.collection.objects.link(st); st.parent = g
    g["strings"] = st.name
    pb = bmesh.new(); _prism(pb, _outline(), TOP - 0.004, 0.05, 0)
    _boxbm(pb, (0, -0.04, (0.26 + NUT) / 2), (0.05, 0.05, NUT - 0.26), 0)
    pme = bpy.data.meshes.new(name + "_proxy"); pb.to_mesh(pme); pb.free()
    px = bpy.data.objects.new(name + "_proxy", pme); sc.collection.objects.link(px); px.parent = g
    px.hide_render = True; px.display_type = 'WIRE'; g["proxy"] = px.name
    return g

# ---------------- player rig ----------------------------------------------------------------
def _aim_world(arm, bone, target_w):
    pb = arm.pose.bones[bone]; bpy.context.view_layer.update()
    h = pb.head.copy(); cur = (pb.tail - pb.head).normalized()
    tl = arm.matrix_world.inverted() @ Vector(target_w)
    q = cur.rotation_difference((tl - h).normalized())
    pb.matrix = Matrix.Translation(h) @ q.to_matrix().to_4x4() @ Matrix.Translation(-h) @ pb.matrix
    pb.scale = (1, 1, 1); pb.location = (0, 0, 0) if pb.parent and pb.bone.use_connect else pb.location
    bpy.context.view_layer.update()

def _roll_bone(arm, bone, up_w):
    """twist a bone about its own axis so its local +Z points as close as possible to up_w (world dir)"""
    pb = arm.pose.bones[bone]; bpy.context.view_layer.update()
    Mw = arm.matrix_world @ pb.matrix
    ax = (Mw.to_3x3() @ Vector((0, 1, 0))).normalized()
    z = (Mw.to_3x3() @ Vector((0, 0, 1))).normalized()
    u = Vector(up_w); u = (u - ax * u.dot(ax)).normalized(); zz = (z - ax * z.dot(ax)).normalized()
    ang = zz.angle(u); s = 1 if ax.dot(zz.cross(u)) > 0 else -1
    axl = (arm.matrix_world.inverted().to_3x3() @ ax).normalized()
    h = pb.head.copy()
    R = Matrix.Translation(h) @ Matrix.Rotation(s * ang, 4, axl) @ Matrix.Translation(-h)
    pb.matrix = R @ pb.matrix; pb.scale = (1, 1, 1); bpy.context.view_layer.update()

def two_bone(arm, upper, lower, target_w, pole_w):
    """analytic 2-bone IK: upper/lower bone names, hand (lower.tail) to target, elbow toward pole"""
    bpy.context.view_layer.update()
    pu = arm.pose.bones[upper]; pl = arm.pose.bones[lower]
    S = arm.matrix_world @ pu.head
    a = (pu.tail - pu.head).length * arm.matrix_world.to_scale()[0]; b = (pl.tail - pl.head).length * arm.matrix_world.to_scale()[0]
    T = Vector(target_w); d = T - S; L = min(d.length, (a + b) * 0.999); dn = d.normalized()
    if os.environ.get("IKDBG"): print("IK", upper, round(d.length, 3), round(a + b, 3))
    x = (a * a - b * b + L * L) / (2 * L); h = math.sqrt(max(0.0, a * a - x * x))
    P = Vector(pole_w) - S; perp = (P - dn * P.dot(dn)).normalized()
    E = S + dn * x + perp * h
    _aim_world(arm, upper, E)
    _aim_world(arm, lower, S + dn * L)
    return E

def roll_knuckles(arm, side, want_w):
    hb = 'hand_' + side; pb = arm.pose.bones[hb]; bpy.context.view_layer.update()
    Mw = arm.matrix_world
    ax = (Mw.to_3x3() @ (pb.tail - pb.head)).normalized()
    ki = Mw @ arm.pose.bones[f'index_01_{side}'].head; kp = Mw @ arm.pose.bones[f'pinky_01_{side}'].head
    cur = ki - kp; cur = (cur - ax * cur.dot(ax)).normalized()
    w = Vector(want_w); w = (w - ax * w.dot(ax)).normalized()
    ang = cur.angle(w); sgn = 1 if ax.dot(cur.cross(w)) > 0 else -1
    axl = (Mw.inverted().to_3x3() @ ax).normalized(); h = pb.head.copy()
    pb.matrix = Matrix.Translation(h) @ Matrix.Rotation(sgn * ang, 4, axl) @ Matrix.Translation(-h) @ pb.matrix; pb.scale = (1, 1, 1)
    bpy.context.view_layer.update()

CURL = {'index': 1.0, 'middle': 1.0, 'ring': 1.0, 'pinky': 1.0, 'thumb': 0.4}
def curl(arm, side, amt, per=None, axis=None):
    import os
    axis = axis or tuple(float(c) for c in os.environ.get('CURLAX', '1,0,0').split(','))
    """curl fingers: rotate each phalanx about its local X by amt*deg"""
    for f in ('index', 'middle', 'ring', 'pinky', 'thumb'):
        k = (per or CURL).get(f, 1.0)
        for j, deg in ((1, 35), (2, 55), (3, 40)):
            pb = arm.pose.bones.get(f'{f}_0{j}_{side}')
            if not pb: continue
            pb.rotation_mode = 'QUATERNION'
            pb.rotation_quaternion = Quaternion(axis, math.radians(deg * amt * k)) @ pb.rotation_quaternion
    bpy.context.view_layer.update()

def G(g, local):
    return g.matrix_world @ Vector(local)

def gdir(g, local):
    return (g.matrix_world.to_3x3() @ Vector(local)).normalized()

def place_guitar(arm, g, tilt=12, neck_up=30, neck_fwd=16, pos=(0.0, -0.22, 0.045)):
    """put the guitar in the lap of a seated armature (native space: char faces -Y, left = +X).
    The waist (local z=0.05) cradles the right thigh."""
    bpy.context.view_layer.update()
    thR = arm.pose.bones['thigh_R']
    th_mid = arm.matrix_world @ (thR.head * 0.55 + thR.tail * 0.45)
    Rw = arm.matrix_world.to_3x3().normalized()
    n = Rw @ Vector((math.cos(math.radians(neck_up)), -math.sin(math.radians(neck_fwd)), math.sin(math.radians(neck_up)))).normalized()
    front = Rw @ Vector((0, -1, math.tan(math.radians(tilt))))
    front = (front - n * front.dot(n)).normalized()
    Y = -front; Z = n; X = Y.cross(Z).normalized()
    R = Matrix((X, Y, Z)).transposed()
    # waist bottom edge: the in-plane side pointing down
    down = X if X.z < 0 else -X
    wl = Vector((_halfw(0.05) * (1 if down is X else -1), 0.0, 0.05))
    base = th_mid + Vector((0, 0, 0.075))   # top of thigh
    M = Matrix.Translation(base) @ R.to_4x4()
    off = M.to_3x3() @ wl
    g.matrix_world = Matrix.Translation(base - off + Rw @ Vector(pos)) @ R.to_4x4()
    bpy.context.view_layer.update()
    return g

SITG = [('aim', 'thigh_L', (0.10, -1, -0.04)), ('aim', 'thigh_R', (-0.08, -1, 0.06)),
        ('aim', 'calf_L', (0.02, 0.12, -1)), ('aim', 'calf_R', (-0.02, 0.05, -1)),
        ('rot', 'spine', 'X', 8), ('rot', 'spine1', 'X', 7), ('rot', 'chest', 'X', 4),
        ('rot', 'neck', 'X', 20), ('rot', 'head', 'X', 16), ('rot', 'head', 'Z', 14)]

def base_pose(arm, CH, extra=()):
    for pb in arm.pose.bones:
        pb.rotation_mode = 'QUATERNION'; pb.rotation_quaternion = (1, 0, 0, 0); pb.location = (0, 0, 0); pb.scale = (1, 1, 1)
    bpy.context.view_layer.update()
    for op in list(SITG) + list(extra):
        if op[0] == 'aim': CH._aim(arm, op[1], op[2])
        else: CH._rot_bone(arm, op[1], {'X': (1, 0, 0), 'Y': (0, 1, 0), 'Z': (0, 0, 1)}[op[2]], op[3])

# chord shapes: finger -> (string 0=low E .. 5=high E, fret offset from the hand position)
CHORDS = [{'index': (4, 0), 'middle': (2, 1), 'ring': (3, 1), 'pinky': (1, 2)},      # Am-ish
          {'index': (4, 0), 'middle': (2, 1), 'ring': (1, 2), 'pinky': (0, 2)},      # C-ish
          {'index': (3, 0), 'middle': (1, 1), 'ring': (2, 1), 'pinky': (0, 2)}]      # Em/G-ish
def string_x(si, z, up):
    t = (z + 0.022) / (NUT + 0.022)
    xb = 0.026 - 0.0104 * si; xn = 0.018 - 0.0072 * si
    return up * (xb + (xn - xb) * t)
def fret_finger(arm, side, fn, g, si, fret, down_x, lift_k=0.0):
    fret = max(1, int(round(fret)))
    z = fret_z(fret) + 0.35 * (fret_z(fret - 1) - fret_z(fret))
    x = string_x(si, z, -down_x)
    tip = G(g, (x, SY - 0.004, z)); lift = gdir(g, (0, -1, 0)); out = gdir(g, (down_x, 0, 0))
    k = arm.matrix_world @ arm.pose.bones[f'{fn}_01_{side}'].head
    mid = k * 0.45 + tip * 0.55 + lift * (0.03 + lift_k) + out * 0.005
    _aim_world(arm, f'{fn}_01_{side}', mid)
    j2 = arm.matrix_world @ arm.pose.bones[f'{fn}_02_{side}'].head
    _aim_world(arm, f'{fn}_02_{side}', tip + lift * (0.012 + lift_k * 0.6))
    _aim_world(arm, f'{fn}_03_{side}', tip)

def fist(arm, side, palm_w, angs=None, pick=True):
    """natural loose fist: each phalanx bends further toward the palm; index holds a pick against the thumb"""
    bpy.context.view_layer.update(); Mw = arm.matrix_world
    pb = arm.pose.bones['hand_' + side]
    d = (Mw.to_3x3() @ (pb.tail - pb.head)).normalized()
    n = Vector(palm_w); n = (n - d * n.dot(d)).normalized()
    A = angs or {'index': (38, 72, 95), 'middle': (52, 98, 125), 'ring': (60, 108, 135), 'pinky': (68, 116, 142)}
    for f, (a1, a2, a3) in A.items():
        for j, a in ((1, a1), (2, a2), (3, a3)):
            b = arm.pose.bones[f'{f}_0{j}_{side}']; bpy.context.view_layer.update()
            h = Mw @ b.head; r = math.radians(a)
            _aim_world(arm, f'{f}_0{j}_{side}', h + (d * math.cos(r) + n * math.sin(r)) * 0.05)
    # thumb: gentle bend toward the index (pick grip), done with the safe aim on a well-separated target
    bpy.context.view_layer.update()
    th = Mw @ arm.pose.bones[f'thumb_01_{side}'].head
    ix = Mw @ arm.pose.bones[f'index_02_{side}'].head
    tgt = th + ((ix - th).normalized() * 0.7 + d * 0.5).normalized() * 0.06
    _aim_world(arm, f'thumb_01_{side}', tgt)
    bpy.context.view_layer.update()
    h2 = Mw @ arm.pose.bones[f'thumb_02_{side}'].head
    _aim_world(arm, f'thumb_02_{side}', h2 + ((ix - h2).normalized() * 0.5 + d * 0.5).normalized() * 0.05)
    bpy.context.view_layer.update()
    h3 = Mw @ arm.pose.bones[f'thumb_03_{side}'].head
    _aim_world(arm, f'thumb_03_{side}', h3 + ((ix - h3).normalized() * 0.4 + d * 0.6).normalized() * 0.05)

def hold(arm, g, CH, fret=2.5, strum=0.0, chord=0, breathe=0.0, extra=(), r_out=0.0, l_out=0.0, lifts=None, rcurl=1.0):
    """pose both arms on guitar g. strum in [-1, 1] = right hand position across the strings (up/down);
    fret = fret position of the left hand; chord varies finger shape."""
    base_pose(arm, CH, extra + ((('rot', 'chest', 'X', breathe),) if breathe else ()))
    # left hand: wrist behind/below the neck at the fret, palm facing the fretboard
    zf = (fret_z(int(fret)) + fret_z(int(fret) + 1)) / 2 if fret >= 1 else NUT - 0.03
    side_dn = Vector((1, 0, 0)) if gdir(g, (1, 0, 0)).z < 0 else Vector((-1, 0, 0))
    wrist_L = G(g, (side_dn.x * (0.05 + 0.3 * l_out), 0.012 + l_out, zf - 0.05))
    Rw = arm.matrix_world.to_3x3().normalized()
    two_bone(arm, 'upperarm_L', 'forearm_L', wrist_L, arm.matrix_world @ Vector((0.55, -0.15, 0.75)))
    # hand points from wrist across to the fretboard front edge
    _aim_world(arm, 'hand_L', G(g, (side_dn.x * 0.02, FB - 0.01, zf - 0.005)))
    roll_knuckles(arm, 'L', gdir(g, (0, 0, 1)))
    for fn, (si, fr) in CHORDS[chord % len(CHORDS)].items():
        fret_finger(arm, 'L', fn, g, si, fret + fr - 1, side_dn.x, (lifts or {}).get(fn, 0.0))
    th = arm.pose.bones.get('thumb_01_L')
    _aim_world(arm, 'thumb_02_L', G(g, (-side_dn.x * 0.005, 0.0, zf - 0.01)))
    # right hand: forearm over the lower bout edge, hand over the strings between soundhole and bridge
    up_side = -side_dn.x
    s = max(-1, min(1, strum))
    wrist_R = G(g, (up_side * (0.10 + 0.06 * s), -0.085 - r_out, 0.17 - 0.03 * s))
    pole_R = G(g, (up_side * 0.30, -0.16, 0.02))
    if os.environ.get('LEADGLB'):   # elbow drops beside the body and rests on the upper bout, not winged out
        pole_R = G(g, (up_side * 0.40, 0.06, 0.12))
    two_bone(arm, 'upperarm_R', 'forearm_R', wrist_R, pole_R)
    _aim_world(arm, 'hand_R', G(g, (up_side * (-0.10 + 0.04 * s), SY - 0.03 - r_out, 0.14 - 0.03 * s)))
    roll_knuckles(arm, 'R', gdir(g, (0, 0, 1)))
    A0 = {'index': (38, 72, 95), 'middle': (52, 98, 125), 'ring': (60, 108, 135), 'pinky': (68, 116, 142)}
    fist(arm, 'R', gdir(g, (0, 1, 0)), {k: tuple(a * rcurl for a in v) for k, v in A0.items()})

def key_all(arm, f):
    for pb in arm.pose.bones:
        pb.keyframe_insert("rotation_quaternion", frame=f)

def body_mesh(arm):
    return next(c for c in arm.children if c.type == 'MESH' and len(c.data.vertices) > 1000)

def penetration(arm, g, report_parts=False, all_parts=False):
    """max depth (m) of body vertices inside the guitar's closed body prism, and count; fingers on the
    fretboard are allowed to touch (<4 mm)."""
    dg = bpy.context.evaluated_depsgraph_get()
    px = bpy.data.objects[g["proxy"]]
    bm = bmesh.new(); bm.from_mesh(px.data); bm.transform(px.matrix_world)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    bvh = BVHTree.FromBMesh(bm)
    be = body_mesh(arm).evaluated_get(dg); m = be.to_mesh(); W = be.matrix_world
    worst = 0.0; cnt = 0; where = []; vg = {g_.index: g_.name for g_ in body_mesh(arm).vertex_groups}
    from collections import Counter; parts = Counter()
    for v in m.vertices:
        p = W @ v.co
        loc, nor, idx, dist = bvh.find_nearest(p, 0.3)
        if loc is None: continue
        if (p - loc).dot(nor) < 0:
            # inside: confirm with ray parity along the guitar's thickness axis
            hits = 0; o = p.copy(); dd = gdir(g, (0, 1, 0))
            for _ in range(8):
                h = bvh.ray_cast(o, dd, 1.0)
                if h[0] is None: break
                hits += 1; o = h[0] + dd * 1e-4
            if hits % 2 == 1:
                if dist > 0.004:
                    cnt += 1; where.append((round(dist*1000), tuple(round(c, 2) for c in p)))
                    if v.groups: parts[vg[max(v.groups, key=lambda e: e.weight).group]] += 1
                if dist > worst: worst = dist
    be.to_mesh_clear()
    for o in [c for c in bpy.data.objects if c.parent is arm and c.type == 'MESH' and c.name.endswith(('_g',)) or c.name.startswith(('palm_',))]:
        bn = o.parent_bone if o.parent_type == 'BONE' else ''
        me2 = o.evaluated_get(dg).to_mesh()
        for v in list(me2.vertices)[::3]:
            p = o.matrix_world @ v.co
            loc, nor, idx, dist = bvh.find_nearest(p, 0.3)
            if loc is None or (p - loc).dot(nor) >= 0: continue
            hits = 0; oo = p.copy(); dd = gdir(g, (0, 1, 0))
            for _ in range(8):
                h = bvh.ray_cast(oo, dd, 1.0)
                if h[0] is None: break
                hits += 1; oo = h[0] + dd * 1e-4
            if hits % 2 == 1 and dist > 0.003:
                cnt += 1; parts[bn] += 1; worst = max(worst, dist)
        o.evaluated_get(dg).to_mesh_clear()
    bm.free()
    where.sort(reverse=True); return worst, cnt, (list(parts.items()) if all_parts else parts.most_common(8))

def side_pen(parts, side):
    return sum(n for b, n in parts if b.endswith('_' + side) and not b.startswith('thigh') and not b.startswith('calf'))

kw_rc = [1.0]
def solve(arm, g, CH, **kw):
    """find hand offsets with no hand/finger penetration (fingers may touch < 4 mm)"""
    r = 0.0; l = 0.0; lifts = {}; rc = 1.0
    for it in range(18):
        hold(arm, g, CH, r_out=r, l_out=l, lifts=lifts, rcurl=rc, **kw)
        w, c, parts = penetration(arm, g, all_parts=True)
        pr, pl = side_pen(parts, 'R'), side_pen(parts, 'L')
        if pr == 0 and pl == 0: break
        rf = sum(n for b, n in parts if b.endswith('_R') and b.split('_')[0] in CURL)
        if rf and rc > 0.45: rc *= 0.85
        elif pr: r += 0.008
        bad = {b.split('_')[0] for b, n in parts if b.endswith('_L') and n and b.split('_')[0] in CURL}
        if bad: 
            for f in bad: lifts[f] = lifts.get(f, 0.0) + 0.006
        elif pl: l += 0.005
    kw_rc[0] = rc
    return r, l, lifts, parts

# ---------------- procedural knit gloves (replace the mitten hands so every finger is real) ----
def glove_mat():
    m = bpy.data.materials.get("glove")
    if m: return m
    m = bpy.data.materials.new("glove"); m.use_nodes = True; nt = m.node_tree; b = nt.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (0.018, 0.018, 0.02, 1); b.inputs["Roughness"].default_value = 0.92
    try: b.inputs["Sheen Weight"].default_value = 0.4
    except Exception: pass
    n = nt.nodes.new("ShaderNodeTexNoise"); n.inputs["Scale"].default_value = 900
    bp = nt.nodes.new("ShaderNodeBump"); bp.inputs["Strength"].default_value = 0.25
    nt.links.new(n.outputs["Fac"], bp.inputs["Height"]); nt.links.new(bp.outputs["Normal"], b.inputs["Normal"])
    return m

def _capsule(name, length, r0, r1, m, sc):
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, segments=10, radius1=r0, radius2=r1, depth=length,
                          matrix=Matrix.Translation((0, length / 2, 0)) @ Matrix.Rotation(-math.pi / 2, 4, 'X'))
    bmesh.ops.create_uvsphere(bm, u_segments=10, v_segments=6, radius=r1, matrix=Matrix.Translation((0, length, 0)))
    bmesh.ops.create_uvsphere(bm, u_segments=10, v_segments=6, radius=r0)
    me = bpy.data.meshes.new(name); bm.to_mesh(me); bm.free(); me.materials.append(m)
    for p in me.polygons: p.use_smooth = True
    o = bpy.data.objects.new(name, me); sc.collection.objects.link(o); return o

def _attach(o, arm, bone):
    o.parent = arm; o.parent_type = 'BONE'; o.parent_bone = bone
    # bone parenting places the child at the bone TAIL; shift back to the head along bone Y
    L = arm.data.bones[bone].length
    o.matrix_parent_inverse = Matrix.Translation((0, -L, 0))
    o.location = (0, 0, 0); o.rotation_euler = (0, 0, 0)

def W_HOOD():
    return bpy.data.materials.get('hoodie') or glove_mat()

FINGER_R = {'index': 0.0085, 'middle': 0.009, 'ring': 0.0085, 'pinky': 0.0075, 'thumb': 0.0105}
def gloves(arm, sc):
    """remove mesh hands, add capsule fingers + palm on the finger bones (rest pose required)"""
    body = body_mesh(arm); m = glove_mat()
    vg = {g_.index: g_.name for g_ in body.vertex_groups}
    handish = lambda n: n.startswith(('hand_', 'index_', 'middle_', 'ring_', 'pinky_', 'thumb_'))
    bm = bmesh.new(); bm.from_mesh(body.data); dl = bm.verts.layers.deform.active
    kill = []
    for v in bm.verts:
        d = v[dl]
        if d:
            w = sum(wt for gi, wt in d.items() if handish(vg.get(gi, '')))
            if w > 0.5: kill.append(v)
    bmesh.ops.delete(bm, geom=kill, context='VERTS'); bm.to_mesh(body.data); bm.free()
    made = []
    for side in ('L', 'R'):
        for f in ('index', 'middle', 'ring', 'pinky', 'thumb'):
            for j in (1, 2, 3):
                bn = f'{f}_0{j}_{side}'; b = arm.data.bones[bn]
                r = FINGER_R[f] * (1.0 - 0.07 * (j - 1))
                L = b.length if j < 3 else max(b.length, 0.018)
                o = _capsule(bn + "_g", L, r, r * 0.93, m, sc); _attach(o, arm, bn); made.append(o)
        # palm: a rounded slab from the wrist to the knuckles
        hb = arm.data.bones[f'hand_{side}']
        k = [arm.data.bones[f'{f}_01_{side}'].head_local for f in ('index', 'middle', 'ring', 'pinky')]
        kc = sum(k, Vector()) / 4
        L = (kc - hb.head_local).length
        inv = hb.matrix_local.inverted().to_3x3()
        wd = inv @ (k[0] - k[3]); wd.y = 0; wd.normalize(); zd = wd.cross(Vector((0, 1, 0))).normalized()
        Rp = Matrix((wd, Vector((0, 1, 0)), zd)).transposed().to_4x4()
        # local Y in bone space follows the bone; centre the slab between wrist and knuckles
        kcl = inv @ (kc - hb.head_local)
        bm = bmesh.new(); bmesh.ops.create_cube(bm, size=1.0, matrix=Matrix.Translation(kcl * 0.5) @ Rp @ Matrix.Diagonal((0.078, L * 1.0, 0.028, 1)))
        me = bpy.data.meshes.new("palm_" + side); bm.to_mesh(me); bm.free(); me.materials.append(m)
        o = bpy.data.objects.new("palm_" + side, me); sc.collection.objects.link(o)
        o.modifiers.new("b", "BEVEL").width = 0.013; o.modifiers["b"].segments = 4
        o.modifiers.new("s", "SUBSURF").levels = 1
        for p in me.polygons: p.use_smooth = True
        _attach(o, arm, f'hand_{side}'); made.append(o)
        # cuff
        c = _capsule("cuff_" + side, 0.11, 0.05, 0.034, W_HOOD(), sc); _attach(c, arm, f'hand_{side}')
        c.matrix_parent_inverse = Matrix.Translation((0, -hb.length - 0.09, 0)); made.append(c)
    return made
