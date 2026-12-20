# Lead character: CC0 "Casual Walker" (tevy.dev) recoloured to a charcoal hoodie, hood up, face in shadow.
import bpy, bmesh, math, os
from mathutils import Vector, Matrix

HERE = os.path.dirname(os.path.abspath(__file__))
GLB = HERE + '/char/walker_nt.glb'
AIG = os.environ.get('LEADGLB')   # AI-made character (Hunyuan3D mesh rigged to the walker skeleton, mv6/char3d/fit_ai.py)

def _mat(name, rgb, rough=0.85, sheen=0.0):
    m = bpy.data.materials.get(name)
    if m: return m
    m = bpy.data.materials.new(name); m.use_nodes = True
    b = m.node_tree.nodes['Principled BSDF']
    b.inputs['Base Color'].default_value = (*rgb, 1); b.inputs['Roughness'].default_value = rough
    if sheen:
        try: b.inputs['Sheen Weight'].default_value = sheen
        except Exception: pass
    return m

def _rot_bone(arm, name, axis, deg):
    """rotate pose bone about an armature-space axis through its head"""
    pb = arm.pose.bones[name]
    bpy.context.view_layer.update()
    h = pb.head.copy()
    R = Matrix.Translation(h) @ Matrix.Rotation(math.radians(deg), 4, Vector(axis)) @ Matrix.Translation(-h)
    pb.matrix = R @ pb.matrix
    bpy.context.view_layer.update()

def _aim(arm, name, d):
    pb = arm.pose.bones[name]
    bpy.context.view_layer.update()
    cur = (pb.tail - pb.head).normalized()
    q = cur.rotation_difference(Vector(d).normalized())
    h = pb.head.copy()
    pb.matrix = Matrix.Translation(h) @ q.to_matrix().to_4x4() @ Matrix.Translation(-h) @ pb.matrix
    bpy.context.view_layer.update()

def _arms(ul, fl, mirror=True, ur=None, fr=None):
    ur = ur or (-ul[0], ul[1], ul[2]); fr = fr or (-fl[0], fl[1], fl[2])
    return [('aim', 'upperarm_L', ul), ('aim', 'forearm_L', fl), ('aim', 'upperarm_R', ur), ('aim', 'forearm_R', fr)]
DOWN = _arms((0.18, 0.02, -1), (0.12, -0.08, -1))
SIT = [('aim', 'thigh_L', (0.06, -1, -0.02)), ('aim', 'thigh_R', (-0.06, -1, -0.02)),
       ('aim', 'calf_L', (0, 0.05, -1)), ('aim', 'calf_R', (0, 0.05, -1))]
POSES = {
    'stand': DOWN,
    'headdown': DOWN + [('rot', 'spine1', 'X', 6), ('rot', 'neck', 'X', 30), ('rot', 'head', 'X', 22)],
    'write': SIT + [('rot', 'spine', 'X', 12), ('rot', 'spine1', 'X', 10), ('rot', 'neck', 'X', 20), ('rot', 'head', 'X', 14)]
             + _arms((0.2, -0.55, -0.8), (-0.25, -1, -0.12)),
    'sit': SIT + DOWN,
    'sitbed': SIT + [('rot', 'spine', 'X', 16), ('rot', 'spine1', 'X', 12), ('rot', 'neck', 'X', 26), ('rot', 'head', 'X', 16)]
              + _arms((0.15, -0.45, -0.88), (-0.05, -1, -0.35)),
    'rail': [('rot', 'spine1', 'X', 8), ('rot', 'neck', 'X', 12), ('rot', 'head', 'X', 8)]
            + _arms((0.3, -0.75, -0.6), (-0.2, -1, 0.05)),
    'phone': [('rot', 'neck', 'X', 18), ('rot', 'head', 'X', 10)]
             + _arms((0.18, 0.02, -1), (0.12, -0.08, -1), ur=(-0.45, -0.45, -0.5), fr=(0.55, 0.05, 0.85)),
    'smoke': [('rot', 'neck', 'X', 6)]
             + _arms((0.18, 0.02, -1), (0.12, -0.08, -1), ur=(-0.3, -0.25, -0.9), fr=(0.25, -0.5, 0.8)),
}

def add_lead(sc, loc, face_deg, pose='stand', action=None, act_frames=None, scale=1.0, name='lead'):
    """face_deg: direction the figure faces, degrees from +Y toward -X (0 = facing +Y, away from a camera behind at -Y)."""
    before = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=AIG or GLB)
    new = [o for o in bpy.data.objects if o not in before]
    arm = next(o for o in new if o.type == 'ARMATURE')
    body = next(o for o in new if o.type == 'MESH' and len(o.data.vertices) > 1000)
    for o in new:
        if o.type == 'MESH' and o is not body: bpy.data.objects.remove(o, do_unlink=True)
    root = bpy.data.objects.new(name, None); sc.collection.objects.link(root)
    arm.parent = root
    # ---- materials by rest-pose region
    M = [_mat('hoodie', (0.04, 0.04, 0.045), 0.92, 0.12), _mat('jeans', (0.035, 0.045, 0.07), 0.8),
         _mat('shoe', (0.18, 0.18, 0.18), 0.6), _mat('skin', (0.42, 0.29, 0.22), 0.6), _mat('shadowface', (0.012, 0.01, 0.01), 0.9)]
    body.data.materials.clear()
    for m in M: body.data.materials.append(m)
    vs = body.data.vertices
    for p in body.data.polygons:
        c = sum((vs[i].co for i in p.vertices), Vector()) / len(p.vertices)
        if c.z > 1.45 and c.y < 0.04 and abs(c.x) < 0.16: k = 4   # v7: whole front of the head in shadow
        elif abs(c.x) > 0.5 and c.z < 1.12: k = 3
        elif c.z > 0.84: k = 0
        elif c.z > 0.11: k = 1
        else: k = 2
        p.material_index = k
    if AIG:   # AI mesh: its own hood, gloves and boots; recolour by rest-pose region
        MA = [_mat('hoodie', (0.045, 0.034, 0.03), 0.92, 0.15), _mat('jeans', (0.03, 0.032, 0.042), 0.8),
              _mat('boot', (0.30, 0.21, 0.13), 0.75), _mat('aiglove', (0.02, 0.02, 0.022), 0.95), _mat('shadowface', (0.004, 0.004, 0.004), 1.0)]
        body.data.materials.clear()
        for m in MA: body.data.materials.append(m)
        hy = min((sum((vs[i].co for i in p.vertices), Vector()) / len(p.vertices)).y for p in body.data.polygons
                 if (sum((vs[i].co for i in p.vertices), Vector()) / len(p.vertices)).z > 1.5)
        hg = {g.index for g in body.vertex_groups if g.name.startswith(('hand_', 'thumb', 'index', 'middle', 'ring', 'pinky'))}
        vw = [sum(g.weight for g in v.groups if g.group in hg) for v in vs]
        handw = [sum(vw[i] for i in p.vertices) / len(p.vertices) for p in body.data.polygons]
        for p in body.data.polygons:
            c = sum((vs[i].co for i in p.vertices), Vector()) / len(p.vertices)
            if 1.46 < c.z < 1.74 and abs(c.x) < 0.105 and c.y > hy + 0.022: k = 4
            elif handw[p.index] > 0.5: k = 3
            elif c.z > 0.86: k = 0
            elif c.z > 0.13: k = 1
            else: k = 2
            p.material_index = k
    else:
        # ---- hood: open-front shell, parented to head bone
        # v7 hood: bigger, peaked at the back, folds, a drape that falls onto the shoulders, dark lining
        bm = bmesh.new(); bmesh.ops.create_uvsphere(bm, u_segments=36, v_segments=24, radius=1.0)
        for v in bm.verts:
            x, y, z = v.co
            sx, sy, sz = 0.138, 0.165, 0.172
            fl = 1.0 + max(0.0, -z - 0.35) * 1.1            # flare below the jaw
            px, py, pz = x * sx * fl, y * sy * fl - 0.006, z * sz * (1.12 if z < 0 else 1.0)
            py += 0.03 * max(0.0, y) * max(0.0, z) ** 1.5     # peak at back-top
            pz += 0.012 * max(0.0, y) * max(0.0, z)
            fold = 0.005 * math.sin(11 * math.atan2(x, z + 1e-6) + 6 * y) + 0.003 * math.sin(17 * y + 5 * x)
            n = Vector((px, py, pz)).normalized()
            v.co = Vector((px, py, pz)) + n * fold
        kill = [f for f in bm.faces if f.calc_center_median().y < -0.112 and f.calc_center_median().z > -0.115]
        bmesh.ops.delete(bm, geom=kill, context='FACES')
        kill = [f for f in bm.faces if f.calc_center_median().z < -0.205]
        bmesh.ops.delete(bm, geom=kill, context='FACES')
        me = bpy.data.meshes.new('hood'); bm.to_mesh(me); bm.free()
        hood = bpy.data.objects.new('hood', me); sc.collection.objects.link(hood)
        for pg in me.polygons: pg.use_smooth = True
        sol = hood.modifiers.new('s', 'SOLIDIFY'); sol.thickness = 0.022; sol.material_offset = 1; sol.material_offset_rim = 1
        hood.modifiers.new('ss', 'SUBSURF').levels = 1
        me.materials.append(M[0]); me.materials.append(_mat('hoodin', (0.004, 0.004, 0.005), 1.0))
        hood.parent = arm; hood.parent_type = 'BONE'; hood.parent_bone = 'head'
        bpy.context.view_layer.update()
        hb = arm.data.bones['head']
        # place in armature space around head centre, then keep relative to bone
        target = Matrix.Translation(Vector((0, 0.01, 1.665)))
        hood.matrix_world = arm.matrix_world @ target
    # ---- pose / action
    if arm.animation_data: arm.animation_data.action = None
    if action:
        act = bpy.data.actions.get(action + '_skeleton')
        arm.animation_data_create(); arm.animation_data.action = act
        if act_frames:
            # NLA strip retimed: play action from scene frame act_frames[0], repeat
            arm.animation_data.action = None
            tr = arm.animation_data.nla_tracks.new()
            st = tr.strips.new(action, int(act_frames[0]), act)
            st.repeat = max(1.0, (act_frames[1] - act_frames[0]) / max(1, act.frame_range[1] - act.frame_range[0]))
    else:
        for op in POSES.get(pose, []):
            if op[0] == 'aim': _aim(arm, op[1], op[2])
            else: _rot_bone(arm, op[1], {'X': (1, 0, 0), 'Y': (0, 1, 0), 'Z': (0, 0, 1)}[op[2]], op[3])
    # walker faces -Y natively; rotate so it faces +Y when face_deg = 0
    root.rotation_euler = (0, 0, math.radians(180 + face_deg))
    root.location = loc; root.scale = (scale,) * 3
    bpy.context.view_layer.update()
    return root, arm
