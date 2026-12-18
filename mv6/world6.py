# MV6 «آه ای صبا» world: snowy low-poly night city, built from code. Import from scene files.
import bpy, sys, math, random, bmesh
from mathutils import Vector
import os
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "mv5"))
import char

sc = bpy.context.scene
R = random.Random(11)

def mat(name, col, emit=0, rough=0.85, ecol=None):
    m = bpy.data.materials.get(name)
    if m: return m
    m = bpy.data.materials.new(name); m.use_nodes = True
    b = m.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (*col, 1); b.inputs["Roughness"].default_value = rough
    if emit:
        b.inputs["Emission Color"].default_value = (*(ecol or col), 1); b.inputs["Emission Strength"].default_value = emit
    return m

M = {}
def mats(warm=1.0):
    M['snow'] = mat("snow", (0.78, 0.82, 0.88), rough=0.9)
    M['road'] = mat("road", (0.5, 0.52, 0.56))
    M['track'] = mat("track", (0.14, 0.15, 0.18))
    M['conc'] = mat("conc", (0.32, 0.33, 0.35))
    M['brick'] = mat("brick", (0.16, 0.09, 0.07))
    M['bld'] = mat("bld", (0.07, 0.085, 0.10))
    M['bld2'] = mat("bld2", (0.11, 0.10, 0.10))
    M['frame'] = mat("frame", (0.03, 0.03, 0.035))
    M['win'] = mat("win", (1.0, 0.6, 0.27), emit=2.0 * warm)
    M['winc'] = mat("winc", (0.55, 0.85, 1.0), emit=1.5)
    M['windark'] = mat("windark", (0.02, 0.03, 0.04), rough=0.2)
    M['lamp'] = mat("lamp", (1.0, 0.55, 0.15), emit=30 * warm)
    M['pole'] = mat("pole", (0.05, 0.05, 0.06))
    M['hood'] = mat("casemat", (0.09, 0.1, 0.12), rough=0.5)
    M['scarf'] = mat("scarf", (0.5, 0.02, 0.03), rough=0.95)
    M['paper'] = mat("paper", (0.9, 0.9, 0.85), emit=0.3)
    M['wood'] = mat("wood", (0.35, 0.18, 0.08), rough=0.5)
    M['moon'] = mat("moon", (0.9, 0.95, 1.0), emit=20)
    M['flake'] = mat("flake", (1, 1, 1), emit=1.5)
    M['ac'] = mat("ac", (0.4, 0.42, 0.44))
    M['sign'] = mat("sign", (0.2, 1.0, 0.6), emit=4)
    return M

from mathutils import Matrix, Euler
STATIC = {"bm": None, "mats": []}
def _sbm():
    if STATIC["bm"] is None: STATIC["bm"] = bmesh.new()
    return STATIC["bm"]
def _midx(m):
    if m not in STATIC["mats"]: STATIC["mats"].append(m)
    return STATIC["mats"].index(m)
def _tag(new_faces, m):
    i = _midx(m)
    for f in new_faces: f.material_index = i
def sbox(loc, size, m, rot=(0, 0, 0)):
    bm = _sbm(); M4 = Matrix.Translation(loc) @ Euler(rot).to_matrix().to_4x4() @ Matrix.Diagonal((*size, 1))
    r = bmesh.ops.create_cube(bm, size=1.0, matrix=M4); _tag({f for v in r['verts'] for f in v.link_faces}, m)
def scyl(loc, r, d, m, rot=(0, 0, 0), v=8, r2=None):
    bm = _sbm(); M4 = Matrix.Translation(loc) @ Euler(rot).to_matrix().to_4x4()
    res = bmesh.ops.create_cone(bm, cap_ends=True, segments=v, radius1=r, radius2=(r if r2 is None else r2), depth=d, matrix=M4)
    _tag({f for vv in res['verts'] for f in vv.link_faces}, m)
def flush_static():
    if STATIC["bm"] is None: return
    me = bpy.data.meshes.new("static"); STATIC["bm"].to_mesh(me); STATIC["bm"].free(); STATIC["bm"] = None
    for m in STATIC["mats"]: me.materials.append(m)
    o = bpy.data.objects.new("static", me); sc.collection.objects.link(o); STATIC["mats"] = []
    return o

def box(loc, size, m, rot=(0, 0, 0), bevel=0):
    bpy.ops.mesh.primitive_cube_add(location=loc, rotation=rot)
    o = bpy.context.object; o.scale = (size[0] / 2, size[1] / 2, size[2] / 2); o.data.materials.append(m)
    if bevel: o.modifiers.new("b", "BEVEL").width = bevel
    return o
def cyl(loc, r, d, m, rot=(0, 0, 0), v=8):
    bpy.ops.mesh.primitive_cylinder_add(vertices=v, radius=r, depth=d, location=loc, rotation=rot)
    o = bpy.context.object; o.data.materials.append(m); return o
def sph(loc, r, m, scale=(1, 1, 1), seg=10):
    bpy.ops.mesh.primitive_uv_sphere_add(segments=seg, ring_count=max(4, seg // 2), radius=r, location=loc)
    o = bpy.context.object; o.scale = scale; o.data.materials.append(m); return o
def plight(loc, energy, col, r=0.3):
    bpy.ops.object.light_add(type='POINT', location=loc); l = bpy.context.object
    l.data.energy = energy; l.data.color = col; l.data.shadow_soft_size = r; return l
def spot(loc, rot, energy, col, size=80):
    bpy.ops.object.light_add(type='SPOT', location=loc, rotation=rot); l = bpy.context.object
    l.data.energy = energy; l.data.color = col; l.data.spot_size = math.radians(size); l.data.spot_blend = 0.6
    return l

def setup(res=(360, 640), samples=128, warm=1.0, haze=0.012):
    sc.render.engine = 'CYCLES'; sc.cycles.samples = samples; sc.cycles.use_denoising = False
    sc.cycles.max_bounces = 4; sc.cycles.volume_bounces = 0
    sc.render.resolution_x, sc.render.resolution_y = res
    sc.view_settings.view_transform = 'Standard'
    w = bpy.data.worlds.new("w"); sc.world = w; w.use_nodes = True
    nt = w.node_tree; bg = nt.nodes["Background"]
    bg.inputs[0].default_value = (0.010, 0.032, 0.042, 1); bg.inputs[1].default_value = 1.0
    sc["haze"] = haze
    if False:
        vs = nt.nodes.new("ShaderNodeVolumeScatter"); vs.inputs["Density"].default_value = haze
        vs.inputs["Color"].default_value = (0.7, 0.85, 0.9, 1)
        nt.links.new(vs.outputs[0], nt.nodes["World Output"].inputs["Volume"])
    bpy.ops.object.light_add(type='SUN', rotation=(math.radians(55), 0, math.radians(-25)))
    s = bpy.context.object; s.data.energy = 0.22; s.data.color = (0.55, 0.85, 1.0); s.data.angle = 0.05
    mats(warm)

def moon(loc=(-60, 220, 95), r=6):
    sph(loc, r, M['moon'], seg=16)

def lamp_post(x, y, side=1, on=True, warm=1.0):
    scyl((x, y, 3), 0.07, 6, M['pole'])
    sbox((x - side * 0.6, y, 6), (1.3, 0.1, 0.09), M['pole'])
    sbox((x - side * 1.2, y, 5.92), (0.5, 0.24, 0.12), M['lamp'] if on else M['pole'])
    sbox((x - side * 1.2, y, 6.02), (0.55, 0.3, 0.06), M['snow'])
    if on:
        spot((x - side * 1.2, y, 5.8), (0, 0, 0), 520 * warm, (1.0, 0.55, 0.2), 95)
    return

def facade(x, y, w_, d, h, face, warm_p=0.45, dark=False):
    """building box with framed windows, sills with snow, AC units, roof snow. face: -1 windows on -X side (building right of road), +1 on +X side."""
    sbox((x, y, h / 2), (w_, d, h), M['bld'] if R.random() < 0.6 else M['bld2'])
    sbox((x, y, h + 0.12), (w_ + 0.15, d + 0.15, 0.25), M['snow'])
    fx = x + face * (w_ / 2 + 0.03)
    for fz in range(2, int(h) - 1, 3):
        for fy in range(int(-d / 2) + 1, int(d / 2), 2):
            yy = y + fy
            r = R.random()
            m = M['windark'] if (dark or r > warm_p + 0.15) else (M['win'] if r < warm_p else M['winc'])
            sbox((fx, yy, fz), (0.04, 1.0, 1.25), m)
            sbox((fx + face * 0.03, yy, fz), (0.05, 1.12, 0.08), M['frame'])
            sbox((fx + face * 0.09, yy, fz - 0.68), (0.18, 1.15, 0.08), M['snow'])
            if R.random() < 0.12:
                sbox((fx + face * 0.25, yy + 0.3, fz - 0.4), (0.45, 0.6, 0.4), M['ac'])
    # front face (-Y) windows too
    fyf = y - d / 2 - 0.03
    for fz in range(2, int(h) - 1, 3):
        for fxx in range(int(-w_ / 2) + 1, int(w_ / 2), 2):
            r = R.random()
            m = M['windark'] if (dark or r > warm_p + 0.15) else (M['win'] if r < warm_p else M['winc'])
            sbox((x + fxx, fyf, fz), (1.0, 0.04, 1.25), m)

def city(y0=6, n=9, warm=1.0, lamps_on=True, dark_bld=False, warm_p=0.45, trees=True, notree=None):
    sbox((0, 80, -0.05), (500, 500, 0.1), M['snow'])
    sbox((0, 80, 0.0), (8, 500, 0.06), M['road'])
    for sx in (-1, 1):
        sbox((sx * 4.6, 80, 0.1), (1.2, 500, 0.2), M['snow'])          # sidewalk snowbank
    for tx in (-2.3, -1.5, 1.5, 2.3):
        sbox((tx + R.uniform(-0.05, 0.05), 80, 0.035), (0.32, 500, 0.02), M['track'])
    for i in range(12):
        lamp_post(5.2, y0 + i * 13, 1, lamps_on, warm); lamp_post(-5.2, y0 + 6 + i * 13, -1, lamps_on, warm)
    yy = y0
    while yy < y0 + n * 15:
        w_ = R.choice([9, 10, 12]); d = R.choice([10, 12, 14]); h = R.choice([12, 15, 21, 27, 36])
        facade(8 + w_ / 2 + R.uniform(0, 2), yy + d / 2, w_, d, h, -1, warm_p, dark_bld)
        yy += d + R.uniform(0.5, 2)
    yy = y0 + 3
    while yy < y0 + n * 15:
        w_ = R.choice([9, 10, 12]); d = R.choice([10, 12, 14]); h = R.choice([12, 15, 18, 24, 33])
        facade(-8 - w_ / 2 - R.uniform(0, 2), yy + d / 2, w_, d, h, 1, warm_p, dark_bld)
        yy += d + R.uniform(0.5, 2)
    for i in range(22 if trees else 0):
        side = R.choice((-1, 1)); x = side * R.uniform(6.2, 7.2); y = R.uniform(y0, y0 + 130)
        if notree and notree[0] < y < notree[1]: continue
        scyl((x, y, 0.7), 0.1, 1.4, M['pole'], v=5)
        for k, (rr, zz) in enumerate(((1.0, 1.9), (0.75, 2.6), (0.45, 3.2))):
            scyl((x, y, zz), rr, 1.2, M['snow'], v=7, r2=0.0)
    # far skyline
    for i in range(40):
        x = R.uniform(-120, 120); y = R.uniform(170, 230); h = R.uniform(20, 70)
        facade(x, y, R.uniform(8, 16), 8, h, 1 if x < 0 else -1, warm_p * 0.7, dark_bld)

def rooftop(x0=0, y0=-2, z0=12, wdt=9, dep=9):
    sbox((x0, y0, z0 / 2), (wdt, dep, z0), M['brick'])
    sbox((x0, y0, z0 + 0.06), (wdt + 0.1, dep + 0.1, 0.12), M['snow'])
    # parapet on the city side (+Y) and left side
    sbox((x0, y0 + dep / 2, z0 + 0.5), (wdt + 0.2, 0.35, 1.0), M['conc'])
    sbox((x0, y0 + dep / 2, z0 + 1.06), (wdt + 0.3, 0.45, 0.12), M['snow'])
    sbox((x0 - wdt / 2, y0, z0 + 0.5), (0.35, dep, 1.0), M['conc'])
    sbox((x0 - wdt / 2, y0, z0 + 1.06), (0.45, dep, 0.12), M['snow'])
    # water tank, vent, antenna
    scyl((x0 + 3, y0 - 2.5, z0 + 1.6), 0.9, 2.2, M['ac'], v=10); scyl((x0 + 3, y0 - 2.5, z0 + 2.75), 0.95, 0.1, M['snow'], v=10)
    sbox((x0 - 2.5, y0 - 3, z0 + 0.5), (1.2, 0.8, 1.0), M['conc'])
    scyl((x0 + 3.8, y0 + 2.8, z0 + 2.5), 0.03, 5, M['pole'], v=4)
    return z0 + 1.12   # ledge top height

def guitar_case(loc, rot=(0, 0, 0), m=None):
    m = m or M['hood']
    bpy.ops.object.empty_add(location=loc, rotation=rot); root = bpy.context.object
    parts = [sph((0, 0, -0.22), 0.19, m, (1, 0.32, 1.15), 14), sph((0, 0, 0.1), 0.14, m, (1, 0.32, 1.05), 14), box((0, 0, 0.45), (0.11, 0.07, 0.5), m)]
    for p in parts: p.parent = root
    return root

def guitar(loc, rot=(0, 0, 0)):
    bpy.ops.object.empty_add(location=loc, rotation=rot); root = bpy.context.object
    w = M['wood']
    ps = [cyl((0, 0, -0.18), 0.19, 0.09, w, (math.pi / 2, 0, 0), 16), cyl((0, 0, 0.08), 0.14, 0.09, w, (math.pi / 2, 0, 0), 16),
          cyl((0, -0.046, -0.05), 0.045, 0.005, M['frame'], (math.pi / 2, 0, 0), 12),
          box((0, -0.03, 0.42), (0.05, 0.025, 0.55), M['frame']), box((0, -0.03, 0.74), (0.07, 0.02, 0.14), M['frame'])]
    for p in ps: p.parent = root
    return root

def scarf(points, m=None, r=0.06):
    cu = bpy.data.curves.new("scarf", 'CURVE'); cu.dimensions = '3D'; cu.bevel_depth = r; cu.bevel_resolution = 1
    sp = cu.splines.new('POLY'); sp.points.add(len(points) - 1)
    for p, c in zip(sp.points, points): p.co = (*c, 1)
    o = bpy.data.objects.new("scarf", cu); sc.collection.objects.link(o); cu.materials.append(m or M['scarf'])
    o.scale = (1, 1, 1); return o

def letter(loc, rot=(0.3, 0.5, 0.2)):
    return box(loc, (0.4, 0.015, 0.28), M['paper'], rot)

def snow_near(cam_loc, look, n=500, dist=(1.0, 18.0), seed=3):
    """real geometric snowflakes in a cone in front of camera"""
    rr = random.Random(seed); c = Vector(cam_loc); f = (Vector(look) - c).normalized()
    up = Vector((0, 0, 1)); rt = f.cross(up).normalized(); up2 = rt.cross(f)
    me = bpy.data.meshes.new("flakes"); bm = bmesh.new()
    for i in range(n):
        d = rr.uniform(*dist); s = d * 0.55
        p = c + f * d + rt * rr.uniform(-s, s) + up2 * rr.uniform(-s * 1.6, s * 1.6)
        sz = rr.uniform(0.006, 0.016) * (1 + d * 0.06)
        bmesh.ops.create_icosphere(bm, subdivisions=0, radius=sz, matrix=__import__('mathutils').Matrix.Translation(p))
    bm.to_mesh(me); bm.free()
    o = bpy.data.objects.new("flakes", me); sc.collection.objects.link(o); me.materials.append(M['flake'])
    return o

def camera(loc, look, lens=28, roll=0):
    bpy.ops.object.camera_add(location=loc); c = bpy.context.object
    c.data.lens = lens; c.data.clip_end = 600
    d = Vector(look) - Vector(loc); e = d.to_track_quat('-Z', 'Y').to_euler(); e.rotate_axis('Z', math.radians(roll))
    c.rotation_euler = e; sc.camera = c; return c

EMO = {
    # additive feeling on top of the base pose (bone, axis, degrees) / aims
    'sad':   [('rot', 'spine1', 'X', 7), ('rot', 'chest', 'X', 5), ('rot', 'neck', 'X', 20), ('rot', 'head', 'X', 16),
              ('rot', 'shoulder_L', 'X', 10), ('rot', 'shoulder_R', 'X', 10), ('rot', 'hips', 'Y', 4)],
    'pockets': [('aim', 'upperarm_L', (0.12, -0.32, -1)), ('aim', 'forearm_L', (-0.75, -0.62, 0.05)),
                ('aim', 'upperarm_R', (-0.12, -0.32, -1)), ('aim', 'forearm_R', (0.75, -0.62, 0.05))],
    'lookup': [('rot', 'neck', 'X', -18), ('rot', 'head', 'X', -16)],
    'tilt':  [('rot', 'head', 'Y', 12), ('rot', 'neck', 'Y', 6)],
}
def _bake_action(arm, action, frame):
    act = bpy.data.actions.get(action + '_skeleton')
    arm.animation_data_create(); arm.animation_data.action = act
    sc.frame_set(int(frame)); bpy.context.view_layer.update()
    mats = {pb.name: pb.matrix.copy() for pb in arm.pose.bones}
    arm.animation_data.action = None
    for pb in arm.pose.bones: pb.matrix = mats[pb.name]; bpy.context.view_layer.update()

def lead(loc, face, pose='stand', case=True, action=None, frame=1, emo=(), rim=0, rimcol=(1.0, 0.6, 0.3)):
    root, arm = char.add_lead(sc, loc, face, pose if not action else 'none')
    if action: _bake_action(arm, action, frame)
    for e in emo:
        for op in EMO[e]:
            if op[0] == 'aim': char._aim(arm, op[1], op[2])
            else: char._rot_bone(arm, op[1], {'X': (1, 0, 0), 'Y': (0, 1, 0), 'Z': (0, 0, 1)}[op[2]], op[3])
    if case:
        bpy.context.view_layer.update()
        c = guitar_case((0, 0, 0))
        c.parent = arm; c.parent_type = 'BONE'; c.parent_bone = 'chest'
        bpy.context.view_layer.update()
        # walker native faces -Y, so its back is +Y in armature space
        c.matrix_world = arm.matrix_world @ Matrix.Translation((0.03, 0.2, 1.02)) @ Euler((math.radians(6), math.radians(-16), math.pi)).to_matrix().to_4x4()
    if rim:
        a = math.radians(face); fx, fy = -math.sin(a), math.cos(a)
        spot((loc[0] + fx * 2.5, loc[1] + fy * 2.5, loc[2] + 2.6), (0, 0, 0), 0, (1, 1, 1))
        l = bpy.context.object
        d = Vector((loc[0], loc[1], loc[2] + 1.3)) - l.location; l.rotation_euler = d.to_track_quat('-Z', 'Y').to_euler()
        l.data.energy = rim; l.data.color = rimcol; l.data.spot_size = math.radians(40)
    return root, arm

def finalize():
    """flush static geometry into one mesh; mist fog in compositor"""
    flush_static()
    vl = sc.view_layers[0]; vl.use_pass_mist = True
    sc.world.mist_settings.start = 8; sc.world.mist_settings.depth = 140; sc.world.mist_settings.falloff = 'QUADRATIC'
    sc.use_nodes = True; nt = sc.node_tree; nt.nodes.clear()
    rl = nt.nodes.new('CompositorNodeRLayers'); mix = nt.nodes.new('CompositorNodeMixRGB'); out = nt.nodes.new('CompositorNodeComposite')
    rgb = nt.nodes.new('CompositorNodeRGB'); rgb.outputs[0].default_value = (0.05, 0.11, 0.13, 1)
    mul = nt.nodes.new('CompositorNodeMath'); mul.operation = 'MULTIPLY'; mul.inputs[1].default_value = min(0.85, sc.get("haze", 0.012) * 55)
    nt.links.new(rl.outputs['Mist'], mul.inputs[0]); nt.links.new(mul.outputs[0], mix.inputs[0])
    nt.links.new(rl.outputs['Image'], mix.inputs[1]); nt.links.new(rgb.outputs[0], mix.inputs[2]); nt.links.new(mix.outputs[0], out.inputs[0])
