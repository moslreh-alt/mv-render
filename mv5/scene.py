# v4 rebuild: Blender "game level" lyric walk. Run:
#  blender -b --factory-startup -P scene.py -- still 9.8 12.0
#  blender -b --factory-startup -P scene.py -- anim F0 F1
import bpy, bmesh, json, math, os, sys
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import char
from mathutils import Vector, Matrix

ROOT = os.path.dirname(os.path.abspath(__file__))
A = ROOT + '/assets'
argv = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else []
SAMPLES = int(os.environ.get('SAMPLES', 8))
RX, RY = int(os.environ.get('RX', 480)), int(os.environ.get('RY', 854))
FPS, T0 = 24, 0.0
T_END = float(os.environ.get('T_END', 346.0))
NF = int(round((T_END - T0) * FPS)) + 1
def t2f(t): return int(round((t - T0) * FPS)) + 1

bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene
sc.render.engine = 'CYCLES'
sc.cycles.device = 'CPU'
sc.cycles.samples = SAMPLES
sc.cycles.use_denoising = os.environ.get('DENOISE') == '1'
if sc.cycles.use_denoising:
    sc.cycles.denoiser = 'OPENIMAGEDENOISE'; sc.cycles.denoising_input_passes = 'RGB_ALBEDO_NORMAL'
sc.cycles.max_bounces = 4; sc.cycles.diffuse_bounces = 3; sc.cycles.glossy_bounces = 2
sc.cycles.transmission_bounces = 2; sc.cycles.transparent_max_bounces = 4
sc.cycles.sample_clamp_indirect = 3.0
sc.cycles.use_adaptive_sampling = False
sc.render.resolution_x, sc.render.resolution_y = RX, RY
sc.render.fps = FPS
sc.render.use_motion_blur = True; sc.render.motion_blur_shutter = 0.25
sc.render.image_settings.file_format = 'PNG'
try: sc.view_settings.view_transform = 'AgX'; sc.view_settings.look = 'AgX - Medium High Contrast'
except Exception: pass
sc.view_settings.exposure = 0.35

world = bpy.data.worlds.new('W'); sc.world = world; world.use_nodes = True
world.node_tree.nodes['Background'].inputs[0].default_value = (0.02, 0.03, 0.06, 1)
world.node_tree.nodes['Background'].inputs[1].default_value = 0.6

# ---------------- materials ----------------
def tex_mat(name, tex, scale=0.5, tint=None, tint_low=None, split_z=None, rough=0.8, bump=0.25):
    m = bpy.data.materials.new(name); m.use_nodes = True
    nt = m.node_tree; N = nt.nodes; L = nt.links
    bsdf = N['Principled BSDF']
    tc = N.new('ShaderNodeNewGeometry'); mp = N.new('ShaderNodeMapping')   # v7: world-space mapping (no stretch on scaled boxes)
    mp.inputs['Scale'].default_value = (scale, scale, scale)
    L.new(tc.outputs['Position'], mp.inputs['Vector'])
    def img(fn, color=True):
        n = N.new('ShaderNodeTexImage'); n.image = bpy.data.images.load(f'{A}/t/{tex}/{fn}.jpg')
        if not color: n.image.colorspace_settings.name = 'Non-Color'
        n.projection = 'BOX'; n.projection_blend = 0.25
        L.new(mp.outputs['Vector'], n.inputs['Vector']); return n
    d = img('Diffuse')
    hs = N.new('ShaderNodeHueSaturation'); hs.inputs['Saturation'].default_value = 0.15
    L.new(d.outputs['Color'], hs.inputs['Color']); col = hs.outputs['Color']
    if tint is not None:
        mix = N.new('ShaderNodeMix'); mix.data_type = 'RGBA'; mix.blend_type = 'MULTIPLY'
        mix.inputs['Factor'].default_value = 1.0
        L.new(col, mix.inputs['A'])
        if split_z is not None:
            geo = N.new('ShaderNodeNewGeometry'); sep = N.new('ShaderNodeSeparateXYZ')
            gt = N.new('ShaderNodeMath'); gt.operation = 'GREATER_THAN'; gt.inputs[1].default_value = split_z
            L.new(geo.outputs['Position'], sep.inputs[0]); L.new(sep.outputs['Z'], gt.inputs[0])
            pick = N.new('ShaderNodeMix'); pick.data_type = 'RGBA'
            pick.inputs['A'].default_value = (*tint_low, 1); pick.inputs['B'].default_value = (*tint, 1)
            L.new(gt.outputs[0], pick.inputs['Factor'])
            L.new(pick.outputs['Result'], mix.inputs['B'])
        else:
            mix.inputs['B'].default_value = (*tint, 1)
        col = mix.outputs['Result']
    L.new(col, bsdf.inputs['Base Color'])
    r = img('Rough', False)
    rm = N.new('ShaderNodeMath'); rm.operation = 'MULTIPLY'; rm.inputs[1].default_value = rough / 0.7
    L.new(r.outputs['Color'], rm.inputs[0]); L.new(rm.outputs[0], bsdf.inputs['Roughness'])
    nm = img('nor_gl', False); nn = N.new('ShaderNodeNormalMap'); nn.inputs['Strength'].default_value = bump
    L.new(nm.outputs['Color'], nn.inputs['Color']); L.new(nn.outputs['Normal'], bsdf.inputs['Normal'])
    return m

def flat_mat(name, rgb, rough=0.5, emit=0.0, ecol=None):
    m = bpy.data.materials.new(name); m.use_nodes = True
    b = m.node_tree.nodes['Principled BSDF']
    b.inputs['Base Color'].default_value = (*rgb, 1); b.inputs['Roughness'].default_value = rough
    if emit:
        b.inputs['Emission Color'].default_value = (*(ecol or rgb), 1); b.inputs['Emission Strength'].default_value = emit
    return m

def emit_mat(name, rgb, strength, image=None):
    m = bpy.data.materials.new(name); m.use_nodes = True
    N = m.node_tree.nodes; L = m.node_tree.links
    for n in list(N): N.remove(n)
    out = N.new('ShaderNodeOutputMaterial'); em = N.new('ShaderNodeEmission')
    em.inputs['Strength'].default_value = strength; em.inputs['Color'].default_value = (*rgb, 1)
    if image:
        it = N.new('ShaderNodeTexImage'); it.image = bpy.data.images.load(image)
        L.new(it.outputs['Color'], em.inputs['Color'])
    L.new(em.outputs[0], out.inputs[0]); return m

M_WALL = tex_mat('wall', 'peeling_painted_wall', 0.6, (0.92, 0.88, 0.76), (0.50, 0.68, 0.56), 1.15, bump=0.4)
M_RWALL = tex_mat('rwall', 'painted_plaster_wall', 0.6, (0.90, 0.84, 0.74), (0.46, 0.58, 0.66), 1.05, bump=0.4)
M_FLOOR = tex_mat('terrazzo', 'terrazzo_tiles', 0.7, (0.80, 0.76, 0.68), rough=0.75)
M_WOOD = tex_mat('wood', 'old_wood_floor', 0.5, (0.8, 0.7, 0.6), rough=0.7)
M_CEIL = tex_mat('ceil', 'white_plaster_rough_01', 0.6, (0.82, 0.8, 0.74))
M_FRAME = flat_mat('frame', (0.55, 0.42, 0.28), 0.5)
M_TXT = flat_mat('txt', (0.93, 0.89, 0.80), 0.5, emit=0.12)
M_RED = flat_mat('red', (0.92, 0.26, 0.22), 0.5, emit=0.2)
M_CORD = flat_mat('cord', (0.03, 0.03, 0.03), 0.6)

# ---------------- geometry helpers ----------------
def quad(name, pts, mat):
    me = bpy.data.meshes.new(name); me.from_pydata([Vector(p) for p in pts], [], [(0, 1, 2, 3)])
    me.update(); ob = bpy.data.objects.new(name, me); sc.collection.objects.link(ob)
    me.materials.append(mat); return ob

def box(name, c, s, mat):
    bpy.ops.mesh.primitive_cube_add(size=1, location=c)
    ob = bpy.context.active_object; ob.name = name; ob.scale = s
    ob.data.materials.append(mat); return ob

def wall_y(y, x0, x1, z0, z1, mat, face_pos, holes=()):
    """wall at constant y spanning x0..x1, z0..z1; holes as (hx0,hx1,hz0,hz1). Face normal +y if face_pos."""
    xs = sorted({x0, x1, *[h[0] for h in holes], *[h[1] for h in holes]})
    zs = sorted({z0, z1, *[h[2] for h in holes], *[h[3] for h in holes]})
    for i in range(len(xs) - 1):
        for j in range(len(zs) - 1):
            cx, cz = (xs[i] + xs[i+1]) / 2, (zs[j] + zs[j+1]) / 2
            if any(h[0] < cx < h[1] and h[2] < cz < h[3] for h in holes): continue
            a, b, c_, d = (xs[i], y, zs[j]), (xs[i+1], y, zs[j]), (xs[i+1], y, zs[j+1]), (xs[i], y, zs[j+1])
            quad('w', [a, b, c_, d] if not face_pos else [a, d, c_, b], mat)

def wall_x(x, y0, y1, z0, z1, mat, face_pos):
    a, b, c, d = (x, y0, z0), (x, y1, z0), (x, y1, z1), (x, y0, z1)
    quad('w', [a, b, c, d] if face_pos else [a, d, c, b], mat)

def horiz(z, x0, x1, y0, y1, mat, up=True):
    a, b, c, d = (x0, y0, z), (x1, y0, z), (x1, y1, z), (x0, y1, z)
    quad('h', [a, b, c, d] if up else [a, d, c, b], mat)


# ======================================================================
# WORLD
# ======================================================================
M_BRICK = tex_mat('brick', 'yellow_bricks', 0.45, (0.95, 0.82, 0.62), rough=0.9, bump=0.5)
M_ASPH = tex_mat('asph', 'asphalt_02', 0.25, (0.55, 0.55, 0.58), rough=0.55, bump=0.3)
M_TILE = tex_mat('tile', 'long_white_tiles', 0.6, (0.86, 0.9, 0.86), rough=0.35, bump=0.3)
M_CONC = tex_mat('conc', 'concrete_floor_02', 0.3, (0.62, 0.6, 0.58), rough=0.85)
M_PLAST = tex_mat('plast', 'grey_plaster', 0.5, (0.85, 0.82, 0.76))
M_METAL = flat_mat('metal', (0.32, 0.33, 0.34), 0.35)
M_BAR = flat_mat('bar', (0.08, 0.08, 0.08), 0.4)
M_DARKGLASS = flat_mat('dglass', (0.01, 0.012, 0.016), 0.08)

def city_mat(name, wall_tex=True):
    """procedural lit windows over brick; emission keyed through node 'EMS'"""
    m = tex_mat(name, 'yellow_bricks', 0.35, (0.75, 0.66, 0.52), rough=0.9, bump=0.3) if wall_tex else flat_mat(name, (0.2, 0.19, 0.18), 0.9)
    nt = m.node_tree; N = nt.nodes; L = nt.links
    bsdf = N['Principled BSDF']
    geo = N.new('ShaderNodeNewGeometry'); sep = N.new('ShaderNodeSeparateXYZ'); L.new(geo.outputs['Position'], sep.inputs[0])
    oi = N.new('ShaderNodeObjectInfo')
    def math(op, a, b=None):
        n = N.new('ShaderNodeMath'); n.operation = op
        for i, v in enumerate([a, b]):
            if v is None: continue
            if isinstance(v, (int, float)): n.inputs[i].default_value = v
            else: L.new(v, n.inputs[i])
        return n.outputs[0]
    hx = math('DIVIDE', math('ADD', sep.outputs['X'], sep.outputs['Y']), 2.6)
    vz = math('DIVIDE', sep.outputs['Z'], 3.0)
    fh = math('FRACT', hx); fv = math('FRACT', vz)
    mh = math('MULTIPLY', math('GREATER_THAN', fh, 0.22), math('LESS_THAN', fh, 0.78))
    mv = math('MULTIPLY', math('GREATER_THAN', fv, 0.28), math('LESS_THAN', fv, 0.74))
    win = math('MULTIPLY', mh, mv)
    # wall-only mask (not roofs)
    sepn = N.new('ShaderNodeSeparateXYZ'); L.new(geo.outputs['Normal'], sepn.inputs[0])
    wall = math('LESS_THAN', math('ABSOLUTE', sepn.outputs['Z']), 0.5)
    win = math('MULTIPLY', win, wall)
    win = math('MULTIPLY', win, math('GREATER_THAN', sep.outputs['Z'], -5.6))
    cv = N.new('ShaderNodeCombineXYZ')
    L.new(math('FLOOR', hx), cv.inputs[0]); L.new(math('FLOOR', vz), cv.inputs[1]); L.new(oi.outputs['Random'], cv.inputs[2])
    wn = N.new('ShaderNodeTexWhiteNoise'); wn.noise_dimensions = '3D'; L.new(cv.outputs[0], wn.inputs['Vector'])
    lit = math('GREATER_THAN', wn.outputs['Value'], 0.6)
    ramp = N.new('ShaderNodeValToRGB'); L.new(wn.outputs['Value'], ramp.inputs[0])
    ramp.color_ramp.elements[0].position = 0.6; ramp.color_ramp.elements[0].color = (1.0, 0.45, 0.16, 1)
    ramp.color_ramp.elements[1].position = 1.0; ramp.color_ramp.elements[1].color = (1.0, 0.8, 0.5, 1)
    ems = N.new('ShaderNodeValue'); ems.name = 'EMS'; ems.outputs[0].default_value = 0.9
    var = math('ADD', 0.25, math('MULTIPLY', math('FRACT', math('MULTIPLY', wn.outputs['Value'], 7.31)), 0.9))
    strength = math('MULTIPLY', math('MULTIPLY', math('MULTIPLY', win, lit), ems.outputs[0]), var)
    # v7: curtains / blinds - break each lit window with soft vertical folds and a darker lower half
    nz = N.new('ShaderNodeTexNoise'); nz.inputs['Scale'].default_value = 2.2; nz.inputs['Detail'].default_value = 1.0
    sv = N.new('ShaderNodeCombineXYZ'); L.new(math('MULTIPLY', math('ADD', sep.outputs['X'], sep.outputs['Y']), 3.0), sv.inputs[0]); L.new(oi.outputs['Random'], sv.inputs[1]); L.new(math('MULTIPLY', vz, 0.3), sv.inputs[2])
    L.new(sv.outputs[0], nz.inputs['Vector'])
    curt = math('ADD', 0.25, math('MULTIPLY', nz.outputs['Fac'], 1.1))
    curt = math('MULTIPLY', curt, math('ADD', 0.55, math('MULTIPLY', fv, 0.75)))
    strength = math('MULTIPLY', strength, curt)
    # v7: some windows are TVs - cold blue light flickering per window over time
    tvt = N.new('ShaderNodeValue'); tvt.name = 'TVT'; tvt.outputs[0].default_value = 0.0
    cv2 = N.new('ShaderNodeVectorMath'); cv2.operation = 'SCALE'; L.new(cv.outputs[0], cv2.inputs[0]); cv2.inputs['Scale'].default_value = 1.37
    wn2 = N.new('ShaderNodeTexWhiteNoise'); wn2.noise_dimensions = '3D'; L.new(cv2.outputs[0], wn2.inputs['Vector'])
    tvsel = math('MULTIPLY', math('GREATER_THAN', wn2.outputs['Value'], 0.9), math('LESS_THAN', wn.outputs['Value'], 0.6))
    wn3 = N.new('ShaderNodeTexWhiteNoise'); wn3.noise_dimensions = '4D'; L.new(cv.outputs[0], wn3.inputs['Vector'])
    L.new(math('FLOOR', math('MULTIPLY', tvt.outputs[0], 5.0)), wn3.inputs['W'])
    flick = math('ADD', 0.35, math('MULTIPLY', wn3.outputs['Value'], 0.9))
    tvs = math('MULTIPLY', math('MULTIPLY', math('MULTIPLY', win, tvsel), flick), ems.outputs[0])
    strength = math('ADD', strength, tvs)
    mixe = N.new('ShaderNodeMix'); mixe.data_type = 'RGBA'; L.new(tvsel, mixe.inputs['Factor'])
    L.new(ramp.outputs['Color'], mixe.inputs['A']); mixe.inputs['B'].default_value = (0.35, 0.55, 1.0, 1)
    L.new(mixe.outputs['Result'], bsdf.inputs['Emission Color']); L.new(strength, bsdf.inputs['Emission Strength'])
    # dark glass in window cells
    mixc = N.new('ShaderNodeMix'); mixc.data_type = 'RGBA'
    L.new(win, mixc.inputs['Factor'])
    if bsdf.inputs['Base Color'].links: L.new(bsdf.inputs['Base Color'].links[0].from_socket, mixc.inputs['A'])
    else: mixc.inputs['A'].default_value = bsdf.inputs['Base Color'].default_value[:]
    mixc.inputs['B'].default_value = (0.015, 0.017, 0.02, 1)
    L.new(mixc.outputs['Result'], bsdf.inputs['Base Color'])
    return m

M_CITY = city_mat('city')
M_CITYFAR = city_mat('cityfar', wall_tex=False)

def bx(c, s, mat, name='b'):
    return box(name, c, s, mat)

def cyl(name, c, r, h, mat, verts=24):
    bpy.ops.mesh.primitive_cylinder_add(radius=r, depth=h, location=c, vertices=verts)
    o = bpy.context.active_object; o.name = name; o.data.materials.append(mat); return o

# ---------------- AREA 1: corridor + bedroom (from v4) ----------------
CW, CY0, CY1, CH = 1.0, -1.0, 6.0, 2.6
DOOR = (-0.45, 0.45, 0.0, 2.1)
horiz(0, -CW, CW, CY0, CY1, M_FLOOR, True)
horiz(CH, -CW, CW, CY0, CY1, M_CEIL, False)
wall_x(CW, CY0, CY1, 0, CH, M_WALL, False)
wall_x(-CW, CY0, CY1, 0, CH, M_WALL, True)
wall_y(CY0, -CW, CW, 0, CH, M_WALL, True)
wall_y(CY1, -CW, CW, 0, CH, M_WALL, False, [DOOR])
for sx in (-1, 1):
    box('jamb', (sx * 0.48, 6.0, 1.06), (0.06, 0.16, 2.12), M_FRAME)
box('head', (0, 6.0, 2.13), (1.02, 0.16, 0.07), M_FRAME)
RX0, RX1, RY0, RY1, RH = -2.4, 2.4, 6.0, 10.6, 2.8
BDOOR = (-1.7, -0.3, 0.0, 2.3)          # balcony door (was a window)
horiz(0, RX0, RX1, RY0, RY1, M_WOOD, True)
horiz(RH, RX0, RX1, RY0, RY1, M_CEIL, False)
wall_x(RX1, RY0, RY1, 0, RH, M_RWALL, False)
wall_x(RX0, RY0, RY1, 0, RH, M_RWALL, True)
wall_y(RY0 + 0.001, RX0, RX1, 0, RH, M_RWALL, True, [DOOR])
wall_y(RY1, RX0, RX1, 0, RH, M_RWALL, False, [BDOOR])
for x in (-1.7, -0.3):
    box('bdf', (x, RY1, 1.15), (0.06, 0.14, 2.3), M_FRAME)
box('bdf', (-1.0, RY1, 2.3), (1.46, 0.14, 0.06), M_FRAME)
# open door leaf, swung inward
box('leaf', (-1.66, RY1 - 0.35, 1.12), (0.04, 0.66, 2.2), M_FRAME)

RUGIMG = A + '/bijar_rug.jpg'
rm_ = bpy.data.materials.new('rug'); rm_.use_nodes = True
it = rm_.node_tree.nodes.new('ShaderNodeTexImage'); it.image = bpy.data.images.load(RUGIMG)
rm_.node_tree.links.new(it.outputs['Color'], rm_.node_tree.nodes['Principled BSDF'].inputs['Base Color'])
rm_.node_tree.nodes['Principled BSDF'].inputs['Roughness'].default_value = 0.95
iw, ih = it.image.size
def rug_at(cx, cy, Lr, rot90=False):
    rw = Lr * min(iw, ih) / max(iw, ih)
    hx, hy = (rw / 2, Lr / 2) if not rot90 else (Lr / 2, rw / 2)
    r = quad('rug', [(cx - hx, cy - hy, 0.008), (cx + hx, cy - hy, 0.008), (cx + hx, cy + hy, 0.008), (cx - hx, cy + hy, 0.008)], rm_)
    r.data.uv_layers.new(); uv = r.data.uv_layers[0].data
    corn = [(0, 0), (1, 0), (1, 1), (0, 1)] if (ih >= iw) != rot90 else [(1, 0), (1, 1), (0, 1), (0, 0)]
    for i, c in enumerate(corn): uv[i].uv = c
rug_at(-0.55, 8.35, 2.6)

# balcony
horiz(0.0, -2.3, 0.3, RY1, 12.0, M_CONC, True)
bx((-1.0, 11.3, -0.11), (2.6, 1.4, 0.2), M_CONC)
for x in np.arange(-2.25, 0.3, 0.12):
    cyl('rb', (x, 11.98, 0.5), 0.012, 1.0, M_BAR, 8)
for y in np.arange(10.7, 12.0, 0.12):
    cyl('rb', (-2.27, y, 0.5), 0.012, 1.0, M_BAR, 8); cyl('rb', (0.27, y, 0.5), 0.012, 1.0, M_BAR, 8)
bx((-1.0, 11.98, 1.0), (2.6, 0.05, 0.04), M_BAR); bx((-2.27, 11.3, 1.0), (0.05, 1.4, 0.04), M_BAR); bx((0.27, 11.3, 1.0), (0.05, 1.4, 0.04), M_BAR)

# ---------------- exterior: alley, tunnel, cage ----------------
Z0 = -9.0
AW = 4.0
# our building's facade (outside face of bedroom wall), with door hole region kept dark
wall_y(RY1 + 0.25, -AW, AW, Z0, 14, M_CITY, True, [(-2.4, 2.4, -0.3, RH + 0.3)])
horiz(Z0, -AW, AW, RY1, 60.0, M_ASPH, True)
wall_x(-AW, RY1, 60.0, Z0, 14, M_CITY, True)
wall_x(AW, RY1, 60.0, Z0, 14, M_CITY, False)
# sidewalk kerbs
bx((-AW + 0.6, 35.3, Z0 + 0.07), (1.2, 49.4, 0.14), M_CONC); bx((AW - 0.6, 35.3, Z0 + 0.07), (1.2, 49.4, 0.14), M_CONC)
# tunnel portal wall
TW, TH = 2.2, 3.0
wall_y(60.0, -AW, AW, Z0, 14, M_CITY, False, [(-TW, TW, Z0, Z0 + TH)])
horiz(Z0, -TW, TW, 60.0, 112.0, M_CONC, True)
horiz(Z0 + TH, -TW, TW, 60.0, 112.0, M_TILE, False)
wall_x(-TW, 60.0, 112.0, Z0, Z0 + TH, M_TILE, True)
wall_x(TW, 60.0, 112.0, Z0, Z0 + TH, M_TILE, False)
wall_y(112.0, -TW, TW, Z0, Z0 + TH, M_TILE, False)
# sky dome-ish backdrop above alley (so the slot of sky isn't pure world)
# cage
CAGE_C, CAGE_R = Vector((0, 108.4)), 1.55
for i in range(30):
    a = i / 30 * 2 * math.pi
    cyl('cage', (CAGE_C.x + CAGE_R * math.cos(a), CAGE_C.y + CAGE_R * math.sin(a), Z0 + TH / 2), 0.018, TH, M_BAR, 8)
for z in (Z0 + 0.05, Z0 + TH - 0.05, Z0 + 2.0):
    bpy.ops.mesh.primitive_torus_add(major_radius=CAGE_R, minor_radius=0.02, location=(CAGE_C.x, CAGE_C.y, z))
    bpy.context.active_object.data.materials.append(M_BAR)

# ---------------- AREA 2: penthouse room + rooftop + city (offset) ----------------
OX = 100.0
P0, P1, PY0, PY1, PH = OX - 2.4, OX + 2.4, 0.0, 4.6, 2.8
PDOOR = (OX - 1.6, OX - 0.7, 0.0, 2.1)
horiz(0, P0, P1, PY0, PY1, M_WOOD, True)
horiz(PH, P0, P1, PY0, PY1, M_CEIL, False)
wall_x(P1, PY0, PY1, 0, PH, M_RWALL, False)
wall_x(P0, PY0, PY1, 0, PH, M_RWALL, True)
wall_y(PY0, P0, P1, 0, PH, M_RWALL, True)
wall_y(PY1, P0, P1, 0, PH, M_RWALL, False, [PDOOR])
# exterior shell of the penthouse
bx((OX, PY1 + 0.13, PH / 2 + 0.1), (4.9, 0.25, PH + 0.2), M_BRICK)  # north outer wall (has door hole cut by boolean below)
# cut door through north outer wall
cut = bx((OX - 1.15, PY1 + 0.13, 1.05), (0.9, 0.6, 2.1), M_BRICK, 'cut')
for o in bpy.data.objects:
    if o.name.startswith('b') and abs(o.location.y - (PY1 + 0.13)) < 1e-3 and abs(o.location.x - OX) < 1e-3:
        mod = o.modifiers.new('cut', 'BOOLEAN'); mod.object = cut; mod.operation = 'DIFFERENCE'
cut.hide_render = True; cut.hide_viewport = True
bx((OX, PY0 - 0.13, PH / 2 + 0.1), (4.9, 0.25, PH + 0.2), M_BRICK)
bx((P0 - 0.13, (PY0 + PY1) / 2, PH / 2 + 0.1), (0.25, 4.85, PH + 0.2), M_BRICK)
bx((P1 + 0.13, (PY0 + PY1) / 2, PH / 2 + 0.1), (0.25, 4.85, PH + 0.2), M_BRICK)
bx((OX, (PY0 + PY1) / 2, PH + 0.17), (5.2, 5.2, 0.3), M_CONC)
rug_at(OX - 0.9, 2.0, 2.0, rot90=True)
# rooftop
RFX0, RFX1, RFY0, RFY1 = OX - 10, OX + 12, -6.0, 34.0
horiz(-0.001, RFX0, RFX1, RFY0, RFY1, M_CONC, True)
bx(((RFX0 + RFX1) / 2, (RFY0 + RFY1) / 2, -0.25), (RFX1 - RFX0, RFY1 - RFY0, 0.48), M_BRICK)
for (c, s) in [(((RFX0 + RFX1) / 2, RFY1, 0.5), (RFX1 - RFX0, 0.25, 1.0)), (((RFX0 + RFX1) / 2, RFY0, 0.5), (RFX1 - RFX0, 0.25, 1.0)),
               ((RFX0, (RFY0 + RFY1) / 2, 0.5), (0.25, RFY1 - RFY0, 1.0)), ((RFX1, (RFY0 + RFY1) / 2, 0.5), (0.25, RFY1 - RFY0, 1.0))]:
    bx(c, s, M_BRICK)
# water tanks, dishes, clothesline, junk
for (x, y) in [(OX - 6.5, 9.5), (OX - 6.5, 12.0)]:
    t = cyl('tank', (x, y, 1.05), 0.55, 1.5, M_METAL); bx((x, y, 0.15), (1.2, 1.2, 0.3), M_CONC)
for (x, y, rz) in [(RFX1 - 0.4, 15.0, 2.4), (RFX1 - 0.4, 21.0, 2.0), (RFX0 + 0.4, 25.0, -0.7)]:
    cyl('pole', (x, y, 1.3), 0.025, 1.0, M_METAL, 8)
    bpy.ops.mesh.primitive_uv_sphere_add(radius=0.42, location=(x, y, 1.75), segments=20, ring_count=10)
    d = bpy.context.active_object; d.scale = (1, 1, 0.25); d.rotation_euler = (1.1, 0, rz); d.data.materials.append(flat_mat('dish', (0.7, 0.7, 0.68), 0.4))
cyl('cl1', (OX + 6, 8, 0.9), 0.02, 1.8, M_METAL, 8); cyl('cl2', (OX + 6, 14, 0.9), 0.02, 1.8, M_METAL, 8)
bx((OX + 6, 11, 1.78), (0.01, 6.0, 0.01), M_BAR)
for i, col in enumerate([(0.5, 0.1, 0.1), (0.15, 0.2, 0.4), (0.8, 0.78, 0.7)]):
    bx((OX + 6, 9.5 + i * 1.3, 1.45), (0.01, 0.8, 0.65), flat_mat(f'cloth{i}', col, 0.9))

# city blocks around rooftop and along the fly path (procedural windows)
# v7: Tehran detail - balconies with railings and coolers on lane-facing facades, roof parapets,
# water tanks, evaporative coolers, dishes, antennas; power lines; a street with moving cars below the lane.
rngc = np.random.default_rng(3)
M_COOL = flat_mat('cooler', (0.55, 0.56, 0.55), 0.45)
M_TANKY = flat_mat('tank_y', (0.62, 0.55, 0.30), 0.5)
M_DISH = flat_mat('dish2', (0.72, 0.72, 0.70), 0.4)
M_SLAB = tex_mat('slab', 'concrete_floor_02', 0.4, (0.70, 0.66, 0.60), rough=0.85)
MERGE_MATS = [M_SLAB, M_BAR, M_COOL, M_TANKY, M_DISH, M_METAL]
class Merge:
    def __init__(s): s.bm = bmesh.new()
    def box(s, c, sz, mi):
        r = bmesh.ops.create_cube(s.bm, size=1.0, matrix=Matrix.Translation(Vector(c)) @ Matrix.Diagonal((*sz, 1.0)))
        for f in {f for v in r['verts'] for f in v.link_faces}: f.material_index = mi
    def cyl(s, c, r_, h, mi, seg=12, rot=None):
        M_ = Matrix.Translation(Vector(c)) @ (rot or Matrix.Identity(4))
        r = bmesh.ops.create_cone(s.bm, cap_ends=True, segments=seg, radius1=r_, radius2=r_, depth=h, matrix=M_)
        for f in {f for v in r['verts'] for f in v.link_faces}: f.material_index = mi
    def done(s, name):
        me = bpy.data.meshes.new(name); s.bm.to_mesh(me); s.bm.free()
        for m in MERGE_MATS: me.materials.append(m)
        ob = bpy.data.objects.new(name, me); sc.collection.objects.link(ob); return ob
MG = Merge()
BLD = []   # (cx, cy, sx, sy, top) for rooftop signs etc.
def roof_clutter(cx, cy, sx, sy, top, dense=1.0):
    # parapet
    for (c, s_) in [((cx, cy - sy / 2 + 0.1, top + 0.3), (sx, 0.2, 0.6)), ((cx, cy + sy / 2 - 0.1, top + 0.3), (sx, 0.2, 0.6)),
                    ((cx - sx / 2 + 0.1, cy, top + 0.3), (0.2, sy, 0.6)), ((cx + sx / 2 - 0.1, cy, top + 0.3), (0.2, sy, 0.6))]:
        MG.box(c, s_, 0)
    for _ in range(int(rngc.integers(1, 4) * dense)):
        x, y = cx + rngc.uniform(-sx / 2 + 1, sx / 2 - 1), cy + rngc.uniform(-sy / 2 + 1, sy / 2 - 1)
        k = rngc.random()
        if k < 0.4:   # evaporative cooler with duct
            MG.box((x, y, top + 0.5), (0.95, 0.95, 1.0), 2); MG.box((x, y + 0.75, top + 0.35), (0.45, 0.6, 0.45), 2)
        elif k < 0.75:  # water tank on stand
            MG.box((x, y, top + 0.2), (1.1, 1.1, 0.4), 0); MG.cyl((x, y, top + 1.05), 0.5, 1.3, 3)
        else:          # dish + antenna
            MG.cyl((x, y, top + 0.6), 0.03, 1.2, 5, 6)
            MG.cyl((x, y + 0.1, top + 1.25), 0.4, 0.06, 4, 16, Matrix.Rotation(1.1, 4, 'X'))
    if rngc.random() < 0.5:
        x, y = cx + rngc.uniform(-sx / 3, sx / 3), cy + rngc.uniform(-sy / 3, sy / 3)
        MG.cyl((x, y, top + 2.0), 0.025, 4.0, 5, 6)
        MG.box((x, y, top + 3.6), (0.02, 1.2, 0.02), 5); MG.box((x, y, top + 3.2), (0.02, 0.9, 0.02), 5)

def balconies(fx, nx, cy, sy, top):
    """balcony slabs + railings (+ some coolers) on a facade at x=fx with outward normal nx (+1/-1)"""
    for z0 in np.arange(math.floor((top - 15) / 3) * 3, top - 1.5, 3.0):
        n0 = math.ceil((cy - sy / 2 + fx) / 2.6 - 0.5); n1 = math.floor((cy + sy / 2 + fx) / 2.6 - 0.5)
        for n in range(n0, n1 + 1):
            yc = 2.6 * (n + 0.5) - fx
            if abs(yc - cy) > sy / 2 - 1.2 or rngc.random() > 0.38: continue
            z = z0 + 0.78
            MG.box((fx + nx * 0.45, yc, z), (0.9, 2.1, 0.12), 0)
            MG.box((fx + nx * 0.88, yc, z + 0.5), (0.03, 2.1, 0.9), 1)
            for sgn in (-1, 1): MG.box((fx + nx * 0.45, yc + sgn * 1.03, z + 0.5), (0.9, 0.03, 0.9), 1)
            if rngc.random() < 0.35: MG.box((fx + nx * 0.42, yc + 0.55, z + 0.45), (0.6, 0.6, 0.7), 2)

def building(cx, cy, sx, sy, top, mat=M_CITY, base=-45.0, face=0, clutter=True, cap=True):
    bx((cx, cy, (top + base) / 2), (sx, sy, top - base), mat, 'bld')
    if cap: MG.box((cx, cy, top + 0.03), (sx - 0.02, sy - 0.02, 0.06), 0)   # concrete roof, not brick
    BLD.append((cx, cy, sx, sy, top))
    if clutter: roof_clutter(cx, cy, sx, sy, top)
    if face: balconies(cx - face * sx / 2, -face, cy, sy, top)

# hero rows for the fly-over story (line, kind, y)
HPLAN = dict(zip(range(56, 75), ['F', 'L', 'F', 'SKY', 'R', 'F', 'L', 'SKY', 'F', 'F', 'R', 'SKY', 'F', 'L', 'F', 'R', 'SKY', 'F', 'SKY']))
HROWS = [(i, HPLAN[i], 58.0 + 12.0 * k) for k, i in enumerate(range(56, 75))]
def near_hero(side, y):
    return any(abs(y - hy) < 10.5 and ((kd == 'L' and side < 0) or (kd == 'R' and side > 0)) for _, kd, hy in HROWS)
# ring near rooftop (below parapet level)
for i in range(70):
    a = rngc.uniform(0, 2 * math.pi); r = rngc.uniform(22, 70)
    cx, cy = OX + 1 + r * math.cos(a), 14 + r * math.sin(a)
    if 92 < cx < 110 and cy > 30: continue  # keep fly corridor clear
    building(cx, cy, rngc.uniform(6, 14), rngc.uniform(6, 14), rngc.uniform(-14, -1.5))
# fly corridor: blocks on both sides, clear lane x in [95,107]
for y in np.arange(38, 380, 11):
    for side in (-1, 1):
        for k in range(3):
            cx = OX + 1 + side * (12 + k * 13 + rngc.uniform(-2, 2))
            yy = y + rngc.uniform(-2, 2); sx_, sy_ = rngc.uniform(8, 12), rngc.uniform(7, 10)
            top = rngc.uniform(-8, 12)
            if k == 0 and near_hero(side, yy):
                top = min(top, -9.0)        # keep the hero facade clear: this block becomes a low one
            building(cx, yy, sx_, sy_, top, face=(side if k == 0 else 0), clutter=(k < 2))
# landing roofs for final chorus (tops at z=-3)
LAND = [(101, 288), (99, 296), (103, 303), (100, 310), (102, 317), (100, 324), (102, 331), (101, 339)]
for (x, y) in [(101, 290), (101, 306), (101, 322), (101, 338)]:
    building(x, y, 9.5, 14.5, -3.0, clutter=False)
    for k, (dx, dy) in enumerate([(-4.5, 0), (4.5, 0)]):
        bx((x + dx, y + dy, -2.5), (0.25, 14.5, 1.0), M_BRICK)
    # clutter along the far end, away from the text lane
    MG.box((x - 3.2, y + 5.6, -2.5), (0.95, 0.95, 1.0), 2); MG.cyl((x + 3.0, y + 5.4, -1.95), 0.5, 1.3, 3)
    MG.box((x + 3.0, y + 5.4, -2.8), (1.1, 1.1, 0.4), 0)
# street with moving cars far below the lane + street lights
horiz(-14.0, OX - 5.0, OX + 7.0, 30.0, 395.0, M_ASPH, True)
bx((OX - 4.4, 212.0, -13.9), (1.2, 365.0, 0.2), M_CONC); bx((OX + 6.4, 212.0, -13.9), (1.2, 365.0, 0.2), M_CONC)
M_HEAD = emit_mat('headl', (1.0, 0.92, 0.8), 25.0); M_TAIL = emit_mat('taill', (1.0, 0.08, 0.05), 18.0)
M_CARB = flat_mat('carbody', (0.05, 0.05, 0.06), 0.3)
M_STL = emit_mat('stlamp', (1.0, 0.62, 0.3), 30.0)
for y in np.arange(34, 395, 13.0):
    sxl = OX - 4.2 if int(y) % 2 else OX + 6.2
    cyl('stpole', (sxl, y, -11.5), 0.06, 5.0, M_METAL, 8)
    bpy.ops.mesh.primitive_uv_sphere_add(radius=0.22, location=(sxl + (0.6 if sxl < OX else -0.6), y, -9.1), segments=12, ring_count=6)
    bpy.context.active_object.data.materials.append(M_STL)
for y in np.arange(40, 395, 39.0):
    L_ = bpy.data.lights.new('stl', 'POINT'); L_.energy = 600; L_.color = (1.0, 0.62, 0.32); L_.shadow_soft_size = 0.3
    o_ = bpy.data.objects.new('stl', L_); o_.location = (OX + 1.0, y, -9.5); sc.collection.objects.link(o_)
CARS = []
SPAN, PER = 380.0, 32.0 * FPS
for c in range(34):
    dirn = 1 if c % 2 == 0 else -1
    lane_x = OX + (2.6 if dirn > 0 else -0.6)
    car = bx((lane_x, 0, -13.3), (1.8, 4.2, 1.1), M_CARB, 'car')
    for sx_ in (-0.6, 0.6):
        f_ = bx((lane_x + sx_, 2.11 * dirn, -13.3), (0.32, 0.02, 0.14), M_HEAD, 'hl'); f_.parent = car; f_.location = (sx_ / 1.8, 0.502 * dirn, 0.05)
        f_.scale = (0.32 / 1.8, 0.02 / 4.2, 0.14 / 1.1)
        b_ = bx((lane_x + sx_, -2.11 * dirn, -13.3), (0.3, 0.02, 0.12), M_TAIL, 'tl'); b_.parent = car; b_.location = (sx_ / 1.8, -0.502 * dirn, 0.1)
        b_.scale = (0.3 / 1.8, 0.02 / 4.2, 0.12 / 1.1)
    ph_ = rngc.uniform(0, 1) * PER
    y0, y1 = (25.0, 25.0 + SPAN) if dirn > 0 else (25.0 + SPAN, 25.0)
    car.location.y = y0; car.keyframe_insert('location', index=1, frame=int(1 - ph_))
    car.location.y = y1; car.keyframe_insert('location', index=1, frame=int(1 - ph_ + PER))
    fc = car.animation_data.action.fcurves.find('location', index=1)
    for kp in fc.keyframe_points: kp.interpolation = 'LINEAR'
    fc.modifiers.new('CYCLES')
# power lines sagging across the lane
M_WIRE = flat_mat('wire', (0.01, 0.01, 0.01), 0.6)
for y in np.arange(47, 380, 23.0):
    for zz, dy in [(-7.0, 0.0), (-7.4, 0.5)]:
        cu = bpy.data.curves.new('wire', 'CURVE'); cu.dimensions = '3D'; cu.bevel_depth = 0.018; cu.bevel_resolution = 1
        sp_ = cu.splines.new('POLY'); xs_ = np.linspace(OX - 8, OX + 10, 13); sp_.points.add(len(xs_) - 1)
        for j_, x_ in enumerate(xs_):
            u_ = (x_ - (OX + 1)) / 9.0
            sp_.points[j_].co = (x_, y + dy + 0.6 * u_, zz - 1.1 * (1 - u_ * u_), 1)
        w_ = bpy.data.objects.new('wire', cu); sc.collection.objects.link(w_); cu.materials.append(M_WIRE)
MG.done('citydetail')
# far skyline ring + Milad tower + Alborz silhouette
for i in range(160):
    a = rngc.uniform(0, 2 * math.pi); r = rngc.uniform(180, 320)
    building(OX + r * math.cos(a), 120 + r * math.sin(a), rngc.uniform(10, 25), rngc.uniform(10, 25), rngc.uniform(-20, 25), M_CITYFAR, -60, clutter=False, cap=False)
MT = (OX + 70, 460.0)
cyl('milad_shaft', (MT[0], MT[1], 40), 3.0, 170, flat_mat('mil', (0.25, 0.25, 0.27), 0.5))
bpy.ops.mesh.primitive_uv_sphere_add(radius=14, location=(MT[0], MT[1], 105), segments=32, ring_count=16)
pod = bpy.context.active_object; pod.scale = (1, 1, 0.55); pod.data.materials.append(emit_mat('milpod', (0.95, 0.75, 0.5), 2.5))
cyl('milad_ant', (MT[0], MT[1], 150), 0.8, 60, emit_mat('milant', (1.0, 0.25, 0.2), 4.0), 12)
mt_v = [(-600, 900, -60), (600, 900, -60)]
ridge = [(-600 + i * 40, 900, 60 + 50 * math.sin(i * 0.7) + 35 * math.sin(i * 1.9) + rngc.uniform(0, 30)) for i in range(31)]
me = bpy.data.meshes.new('alborz'); verts = [(x + OX, y, z) for x, y, z in ridge] + [(x + OX, y, -60) for x, y, z in reversed(ridge)]
me.from_pydata(verts, [], [list(range(len(verts)))]); me.update()
ab = bpy.data.objects.new('alborz', me); sc.collection.objects.link(ab); me.materials.append(flat_mat('alb', (0.02, 0.025, 0.04), 1.0))
# ---------------- props ----------------
def load_model(name, center, rotz=0.0, length=None, height=None, zfloor=0.0):
    before = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=f'{A}/m/{name}/{name}.gltf')
    new = [o for o in bpy.data.objects if o not in before]
    root = bpy.data.objects.new(name + '_root', None); sc.collection.objects.link(root)
    for o in new:
        if o.parent is None: o.parent = root
    bpy.context.view_layer.update()
    def bb():
        pts = [o.matrix_world @ Vector(c) for o in new if o.type == 'MESH' for c in o.bound_box]
        return Vector([min(p[i] for p in pts) for i in range(3)]), Vector([max(p[i] for p in pts) for i in range(3)])
    lo, hi = bb(); dim = hi - lo
    s = 1.0
    if length: s = length / max(dim.x, dim.y)
    if height: s = height / dim.z
    root.scale = (s, s, s); root.rotation_euler = (0, 0, rotz)
    bpy.context.view_layer.update(); lo, hi = bb()
    root.location += Vector((center[0] - (lo.x + hi.x) / 2, center[1] - (lo.y + hi.y) / 2, zfloor - lo.z))
    bpy.context.view_layer.update(); return root, bb()

def dims(name):
    r, (lo, hi) = load_model(name, (50, 50))
    d = hi - lo
    for o in [r] + list(r.children_recursive): bpy.data.objects.remove(o, do_unlink=True)
    return d

# ---- camera framing helpers (moved from body_cam for v7 fit check)
def clampb(p, b):
    return Vector((min(max(p.x, b[0]), b[1]), min(max(p.y, b[2]), b[3]), min(max(p.z, b[4]), b[5])))

def cam_for(centre, nrm, width, hgt, bnd, kind):
    d = min(max(1.05 * max(width, hgt * 1.7) + 0.35, 1.25), 11.0)
    c = Vector(centre)
    if kind in ('F', 'BF'):
        if kind == 'BF':
            p = c + Vector((-1.05, -0.1, 1.25))
        else:
            back = max(1.2, 0.72 * width); up = min(max(0.85 * width, 1.45), 3.6)
            p = c + Vector((0, -back, up))
        tg = c + Vector((0, 0.15, 0)) if kind == 'F' else c
        return clampb(p, bnd), tg
    if kind == 'C':
        return clampb(c + Vector((0, -0.55 * width - 0.2, -1.45)), bnd), c
    if kind in ('L', 'R'):
        s = 1 if kind == 'L' else -1
        p = c + Vector((s * d, -0.3 * d, -0.05))
        q = clampb(p, bnd)
        lost = abs(p.x - q.x)
        q.y -= lost * 0.9
        return clampb(q, bnd), c
    if kind in ('A', 'S', 'SKY'):
        p = c + Vector((0, -d, 0.25 if kind != 'SKY' else 0.35))
        return clampb(p, bnd), c
    if kind == 'B':
        return clampb(c + Vector((0, d, 0)), bnd), c
    if kind == 'SX':
        return clampb(c + Vector((-d, 0, 0.5)), bnd), c
    return clampb(c - Vector(nrm) * -d, bnd), c


# ======================================================================
# PROPS
# ======================================================================
bd = dims('GothicBed_01')
bed_rot = 0.0 if bd.y >= bd.x else math.pi / 2
bed, (blo, bhi) = load_model('GothicBed_01', (1.6, 9.55), bed_rot, length=2.1)
table, (tlo, thi) = load_model('WoodenTable_01', (1.85, 6.95), math.pi / 2, length=1.1)
chair, _ = load_model('WoodenChair_01', (1.2, 7.0), -math.pi / 2, height=0.95)
lamp, _ = load_model('desk_lamp_arm_01', (2.05, 7.25), math.pi, height=0.45, zfloor=thi.z)
note, _ = load_model('binder_notebook', (1.75, 6.85), 0.3, length=0.3, zfloor=thi.z)
night, (nlo, nhi) = load_model('ClassicNightstand_01', (0.45, 10.32), math.pi, height=0.6)
# area 2
bed2, (b2lo, b2hi) = load_model('GothicBed_01', (OX + 1.6, 2.9), bed_rot, length=2.1)
night2, (n2lo, n2hi) = load_model('ClassicNightstand_01', (OX + 0.35, 4.28), math.pi, height=0.6)
table2, (t2lo, t2hi) = load_model('WoodenTable_01', (OX - 1.95, 1.3), math.pi / 2, length=1.1)
chair2, _ = load_model('WoodenChair_01', (OX - 1.25, 1.35), -math.pi / 2 + 0.3, height=0.95)
load_model('cigarette_pack', (OX - 1.85, 1.0), 0.4, length=0.09, zfloor=t2hi.z)
load_model('vintage_lighter', (OX - 1.75, 1.15), 1.2, length=0.06, zfloor=t2hi.z)
# pills + bottle
cyl('pillbottle', (OX - 2.1, 1.65, t2hi.z + 0.05), 0.022, 0.1, flat_mat('amber', (0.55, 0.22, 0.03), 0.2), 16)
for k in range(6):
    cyl('pill', (OX - 1.98 + 0.03 * k, 1.5 + 0.02 * (k % 2), t2hi.z + 0.004), 0.008, 0.006, flat_mat('pillw', (0.9, 0.9, 0.88), 0.4), 12)
# phone (screen glows) + ashtray on nightstand
ph = bx((OX + 0.25, 4.25, n2hi.z + 0.005), (0.075, 0.155, 0.009), flat_mat('phone', (0.02, 0.02, 0.02), 0.2), 'phone')
quad('screen', [(OX + 0.218, 4.18, n2hi.z + 0.0101), (OX + 0.282, 4.18, n2hi.z + 0.0101), (OX + 0.282, 4.32, n2hi.z + 0.0101), (OX + 0.218, 4.32, n2hi.z + 0.0101)],
     emit_mat('scr', (0.55, 0.7, 1.0), 1.1))
cyl('ashtray', (OX + 0.5, 4.2, n2hi.z + 0.015), 0.065, 0.03, flat_mat('ash', (0.1, 0.11, 0.12), 0.15), 24)
for k in range(4):
    b_ = cyl('butt', (OX + 0.48 + 0.02 * k, 4.19 + 0.012 * (k % 2), n2hi.z + 0.035), 0.0045, 0.03, flat_mat('buttw', (0.85, 0.8, 0.7), 0.6), 8)
    b_.rotation_euler = (1.3, 0, k * 0.9)
# alley + tunnel + roof props
for i, y in enumerate([18.0, 30.0, 42.0, 54.0]):
    sx = -1 if i % 2 == 0 else 1
    load_model('street_lamp_01', (sx * (AW - 0.5), y), 0 if sx < 0 else math.pi, height=4.6, zfloor=Z0 + 0.14)
load_model('painted_wooden_bench', (AW - 0.75, 30.0), math.pi / 2, length=1.6, zfloor=Z0 + 0.14)
load_model('metal_trash_can', (-AW + 0.45, 26.0), 0, height=0.9, zfloor=Z0 + 0.14)
load_model('utility_box_01', (AW - 0.35, 37.5), math.pi / 2, height=1.3, zfloor=Z0 + 0.14)
load_model('metal_trash_can', (AW - 0.45, 49.0), 1.0, height=0.9, zfloor=Z0 + 0.14)
TUBES = []
for y in np.arange(63.0, 111.0, 6.0):
    TUBES.append(y)
    load_model('mounted_fluorescent_lights', (0, y), math.pi / 2, length=1.3, zfloor=Z0 + TH - 0.12)
load_model('small_lpg_tank', (OX + 9.5, 3.0), 0, height=0.9)
load_model('plastic_crate_01', (OX - 8.5, 18.0), 0.3, length=0.55)
load_model('plastic_crate_01', (OX - 8.4, 18.1), 0.9, length=0.55, zfloor=0.32)
load_model('potted_plant_02', (OX - 3.2, 5.6), 0, height=0.8)

bpy.context.view_layer.update()
dg = bpy.context.evaluated_depsgraph_get()
def top_at(x, y, z=3.0):
    hit, loc, *_ = sc.ray_cast(dg, Vector((x, y, z)), Vector((0, 0, -1)))
    return loc.z if hit else 0.6
BED_TOP = top_at(1.6, 9.4, 1.2)
BED_TOP2 = top_at(OX + 1.6, 2.9, 1.2)
print('BED_TOP', BED_TOP, BED_TOP2)

# ======================================================================
# LIGHTS
# ======================================================================
def bulb(name, pos, energy, color=(1.0, 0.78, 0.5), cord_top=None, glow=6.0):
    L = bpy.data.lights.new(name, 'POINT'); L.energy = energy; L.color = color; L.shadow_soft_size = 0.06
    ob = bpy.data.objects.new(name, L); ob.location = pos; sc.collection.objects.link(ob)
    bpy.ops.mesh.primitive_uv_sphere_add(radius=0.045, location=pos, segments=16, ring_count=8)
    g = bpy.context.active_object; g.data.materials.append(emit_mat(name + 'g', color, glow))
    g.visible_shadow = False
    if cord_top:
        h = cord_top - pos[2]
        box('cord', (pos[0], pos[1], pos[2] + h / 2 + 0.04), (0.008, 0.008, h), M_CORD)
    return ob, g
b1, g1 = bulb('b1', (0, 2.6, 2.05), 55, cord_top=CH)
b2, g2 = bulb('b2', (0, 5.2, 2.1), 35, cord_top=CH)
b3, g3 = bulb('b3', (0.2, 8.3, 2.25), 45, color=(1.0, 0.72, 0.45), cord_top=RH)
sp = bpy.data.lights.new('desk', 'SPOT'); sp.energy = 60; sp.spot_size = 1.1; sp.color = (1, 0.8, 0.55)
spo = bpy.data.objects.new('desk', sp); spo.location = (2.0, 7.15, thi.z + 0.45); sc.collection.objects.link(spo)
spo.rotation_euler = (math.radians(20), 0, math.radians(30))
fill = bpy.data.lights.new('fill', 'AREA'); fill.energy = 25; fill.size = 3; fill.color = (0.7, 0.75, 0.9)
fo = bpy.data.objects.new('fill', fill); fo.location = (0, 1.0, 2.5); sc.collection.objects.link(fo)
moon = bpy.data.lights.new('moon', 'SUN'); moon.energy = 0.09; moon.color = (0.6, 0.72, 1.0); moon.angle = 0.02
mo = bpy.data.objects.new('moon', moon); sc.collection.objects.link(mo); mo.rotation_euler = (math.radians(55), 0, math.radians(200))
world.node_tree.nodes['Background'].inputs[0].default_value = (0.012, 0.018, 0.04, 1)
world.node_tree.nodes['Background'].inputs[1].default_value = 1.0
for f in range(1, NF + 1, 2):
    t = T0 + (f - 1) / FPS
    if t > 40: break
    k = 1.0 if (math.sin(t * 7.3) + math.sin(t * 13.1)) > -1.4 else 0.25
    b2.data.energy = 35 * k; b2.data.keyframe_insert('energy', frame=f)
# street lamps
for i, y in enumerate([18.0, 30.0, 42.0, 54.0]):
    sx = -1 if i % 2 == 0 else 1
    L = bpy.data.lights.new('sl', 'POINT'); L.energy = 420; L.color = (1.0, 0.66, 0.35); L.shadow_soft_size = 0.15
    o = bpy.data.objects.new('sl', L); o.location = (sx * (AW - 1.3), y, Z0 + 4.35); sc.collection.objects.link(o)
# tunnel tubes: area lights, cut at "خاموش شده چراغه"
T_OFF = 95.5
for j, y in enumerate(TUBES):
    L = bpy.data.lights.new('tube', 'AREA'); L.shape = 'RECTANGLE'; L.size = 1.2; L.size_y = 0.15; L.energy = 70; L.color = (0.85, 0.95, 1.0)
    o = bpy.data.objects.new('tube', L); o.location = (0, y, Z0 + TH - 0.2); sc.collection.objects.link(o)
    toff = T_OFF + 0.12 * j
    for (t, e) in [(0, 70), (toff - 0.05, 70), (toff, 0)]:
        L.energy = e; L.keyframe_insert('energy', frame=max(1, int(round((t - T0) * FPS)) + 1))
    if j % 2 == 1:   # half come back weak and flickering
        for t in np.arange(toff + 1.5, 142, 0.25):
            L.energy = 38 if math.sin(t * 9.1 + j * 1.7) > -0.4 else 6
            L.keyframe_insert('energy', frame=int(round((t - T0) * FPS)) + 1)
red = bpy.data.lights.new('emerg', 'POINT'); red.energy = 0; red.color = (1.0, 0.12, 0.08); red.shadow_soft_size = 0.1
ro = bpy.data.objects.new('emerg', red); ro.location = (0, 110.8, Z0 + 2.6); sc.collection.objects.link(ro)
for (t, e) in [(0, 0), (T_OFF + 0.6, 0), (T_OFF + 1.0, 140)]:
    red.energy = e; red.keyframe_insert('energy', frame=max(1, int(round((t - T0) * FPS)) + 1))
# area 2 lights
b4, g4 = bulb('b4', (OX, 2.3, 2.3), 48, color=(1.0, 0.7, 0.42), cord_top=PH)
pl = bpy.data.lights.new('phonel', 'POINT'); pl.energy = 3; pl.color = (0.7, 0.8, 1.0); pl.shadow_soft_size = 0.05
plo = bpy.data.objects.new('phonel', pl); plo.location = (OX + 0.25, 4.25, n2hi.z + 0.08); sc.collection.objects.link(plo)
b5, g5 = bulb('b5', (OX - 1.15, PY1 + 0.45, 2.35), 45, color=(1.0, 0.75, 0.45))
f2 = bpy.data.lights.new('fill2', 'AREA'); f2.energy = 22; f2.size = 2.5; f2.color = (0.65, 0.72, 0.95)
f2o = bpy.data.objects.new('fill2', f2); f2o.location = (OX - 1.15, PY1 - 0.4, 2.2); sc.collection.objects.link(f2o); f2o.rotation_euler = (math.radians(-60), 0, 0)
bm_ = bpy.data.lights.new('balfill', 'AREA'); bm_.energy = 45; bm_.size = 1.4; bm_.color = (0.55, 0.68, 1.0)
bmo = bpy.data.objects.new('balfill', bm_); bmo.location = (-1.0, RY1 + 0.6, 2.0); sc.collection.objects.link(bmo); bmo.rotation_euler = (math.radians(-70), 0, 0)
# city windows fade out at "سیاهی ریشه کرده"
for m in (M_CITY, M_CITYFAR):
    v = m.node_tree.nodes['EMS'].outputs[0]
    for (t, e) in [(0, 0.62), (292.0, 0.62), (297.5, 0.2)]:
        v.default_value = e; v.keyframe_insert('default_value', frame=int(round((t - T0) * FPS)) + 1)

for m in (M_CITY, M_CITYFAR):
    v = m.node_tree.nodes['TVT'].outputs[0]
    for f_ in (1, NF):
        v.default_value = (f_ - 1) / FPS; v.keyframe_insert('default_value', frame=f_)
    for fc in m.node_tree.animation_data.action.fcurves:
        if 'TVT' in fc.data_path:
            for kp in fc.keyframe_points: kp.interpolation = 'LINEAR'
for (x, y) in [(101, 290), (101, 306), (101, 322), (101, 338)]:
    L_ = bpy.data.lights.new('landl', 'AREA'); L_.size = 6.0; L_.energy = 0; L_.color = (1.0, 0.72, 0.5)
    o_ = bpy.data.objects.new('landl', L_); o_.location = (x, y - 2.0, 2.5); sc.collection.objects.link(o_)
    # v7: a motivated bare bulb on a pole at each landing roof
    cyl('lpole', (x - 3.9, y - 4.0, -1.8), 0.035, 2.4, M_METAL, 8)
    _b, _g = bulb('lbulb', (x - 3.6, y - 4.0, -0.62), 0, color=(1.0, 0.66, 0.38), glow=9.0)
    for (t, e) in [(0, 0), (286.0, 0), (288.5, 160)]:
        _b.data.energy = e; _b.data.keyframe_insert('energy', frame=int(round((t - T0) * FPS)) + 1)
    for (t, e) in [(0, 0), (286.0, 0), (290.0, 380)]:
        L_.energy = e; L_.keyframe_insert('energy', frame=int(round((t - T0) * FPS)) + 1)
for (t, e) in [(0, 0.09), (286.0, 0.09), (296.0, 0.32)]:
    moon.energy = e; moon.keyframe_insert('energy', frame=int(round((t - T0) * FPS)) + 1)
# ======================================================================
# LEAD CHARACTER
# ======================================================================
def lead(loc, face, pose, t0, t1, name):
    root, arm = char.add_lead(sc, loc, face, pose, name=name)
    meshes = [o for o in root.children_recursive if o.type == 'MESH']
    for o in meshes:
        for (t, h) in [(-1, True), (t0, False), (t1, True)]:
            o.hide_render = h; o.keyframe_insert('hide_render', frame=max(1, int(round((t - T0) * FPS)) + 1))
        if o.animation_data:
            for fc in o.animation_data.action.fcurves:
                for kp in fc.keyframe_points: kp.interpolation = 'CONSTANT'
    return root
lead((1.12, 7.0, -0.33), -90, 'write', -1, 30.0, 'lead_desk')
lead((-0.95, 11.62, 0.0), 0, 'rail', 30.0, 53.0, 'lead_balc')
lead((AW - 0.78, 29.75, Z0 + 0.14 - 0.36), 90, 'sit', 50.0, 81.0, 'lead_bench')
for k, (x, y) in enumerate([(-1.0, 100.6), (0.95, 101.6), (0.0, 103.2)]):
    lead((x, y, Z0), 180, 'stand', 108.0, 125.5, f'shadow{k}')
lead((-0.75, 109.55, Z0), 0, 'headdown', 125.5, 142.0, 'lead_cage')
lead((OX + 0.92, 2.55, BED_TOP2 - 0.8), 90, 'sitbed', 142.0, 188.5, 'lead_bed')
lead((OX + 3.2, 24.8, 0.0), 0, 'smoke', 188.5, 214.0, 'lead_roof')
for _p, _e, _c in [((OX + 3.4, 26.4, 2.3), 160, (0.55, 0.7, 1.0)), ((OX + 5.2, 24.2, 1.2), 25, (1.0, 0.6, 0.35))]:
    _L = bpy.data.lights.new('roofrim', 'POINT'); _L.energy = _e; _L.color = _c; _L.shadow_soft_size = 0.2
    _o = bpy.data.objects.new('roofrim', _L); _o.location = _p; sc.collection.objects.link(_o)
lead((OX + 3.1, 33.35, 0.0), 0, 'rail', 214.0, 300.0, 'lead_parapet')
lead((101.9, 337.4, -3.0), 0, 'stand', 326.0, 400.0, 'lead_end')

# ======================================================================
# LYRICS
# ======================================================================
M_TXT.node_tree.nodes['Principled BSDF'].inputs['Emission Strength'].default_value = 0.45
M_RED.node_tree.nodes['Principled BSDF'].inputs['Emission Strength'].default_value = 0.75
G = json.load(open(ROOT + '/glyphs.json', encoding='utf-8'))
WORDS = []
SIGNS = []
# v7: chorus hook words glow like a buzzing warm neon tube, pulsing on the beat
M_NEON = flat_mat('neon', (1.0, 0.86, 0.72), 0.4, emit=1.1, ecol=(1.0, 0.78, 0.6))
CHORUS_LINES = set(range(9, 18)) | set(range(48, 56)) | set(range(75, 83))
HOOK = ('شب', 'که', 'میشه')
def phrase(lines, times, origin, right, up, em, reds=(), gap=0.28, depth=0.13, lh=1.02, allred=False, offs=1.0, mat=None, register=True, neon=()):
    right, up = Vector(right).normalized(), Vector(up).normalized()
    nrm = right.cross(up)
    rot = Matrix((right, up, nrm)).transposed().to_4x4()
    ti = iter(times)
    for li, words in enumerate(lines):
        ws = [G[w]['w'] for w in words]
        W = sum(ws) + gap * (len(ws) - 1)
        cur = W / 2
        base = Vector(origin) - up * (li * lh * em)
        for w, wd in zip(words, ws):
            t = next(ti)
            cx = cur - wd / 2; cur -= wd + gap
            cu = bpy.data.curves.new('L_' + w, 'CURVE'); cu.dimensions = '2D'; cu.fill_mode = 'BOTH'
            d = depth * em
            cu.extrude = d / 2; cu.bevel_depth = 0.01 * em; cu.bevel_resolution = 1
            for p in G[w]['polys']:
                for ring in [p['ext']] + p['holes']:
                    s_ = cu.splines.new('POLY'); s_.points.add(len(ring) - 1)
                    for i, (x, y) in enumerate(ring):
                        s_.points[i].co = ((x - wd / 2) * em, (y - 0.25) * em, 0, 1)
                    s_.use_cyclic_u = True
            ob = bpy.data.objects.new('L_' + w, cu); sc.collection.objects.link(ob)
            ob.data.materials.append(mat if mat is not None else (M_RED if (allred or w in reds) else (M_NEON if w in neon else M_TXT)))
            M = rot.copy(); M.translation = base + right * (cx * em) + up * (0.25 * em) + nrm * offs * (d / 2 + 0.012)
            ob.matrix_world = M
            if register: WORDS.append((ob, t))
            else: SIGNS.append(ob)

X, Y, Z = (1, 0, 0), (0, 1, 0), (0, 0, 1)
NX, NY, NZ = (-1, 0, 0), (0, -1, 0), (0, 0, -1)
# lines 1-5: hand-placed (v4)
phrase([['شب', 'که'], ['میشه']], [8.93, 9.21, 9.37], (0, 2.55, 0.0), X, Y, 0.62)
phrase([['من'], ['مینویسم']], [11.24, 11.46], (CW, 3.75, 1.75), NY, Z, 0.55)
phrase([['تو', 'بگیر'], ['بخواب،']], [12.78, 12.9, 13.19], (-CW, 4.55, 1.75), Y, Z, 0.52)
phrase([['گفتم', 'که']], [15.01, 15.5], (0, 5.35, 0.0), X, Y, 0.62, reds=('گفتم', 'که'))
phrase([['من', 'مالِ'], ['خواب', 'نیستم']], [16.32, 16.53, 16.85, 17.15], (1.6, 9.75, 1.2 + 1.02 * 0.42), X, Z, 0.42, reds=('خواب',))
phrase([['شماره', 'یک'], ['بیداره']], [18.67, 19.05, 19.19], (RX1, 7.95, 2.2), NY, Z, 0.46, reds=('بیداره',))
phrase([['شب', 'که', 'میشه'], ['بگو،']], [20.78, 21.27, 21.47, 22.23], (RX0, 8.6, 1.95), Y, Z, 0.52)
phrase([['با', 'کی'], ['بخوابم؟']], [23.37, 23.63, 23.97], (-0.55, 8.75, 0.012), X, Y, 0.6, reds=('کی', 'بخوابم؟'))

for _ob, _t in WORDS:
    if 16.0 < _t < 17.5:
        f1 = int(round((25.6 - T0) * FPS)) + 1
        for _f, _s in [(f1, 1.0), (f1 + 5, 0.0)]:
            pass
BEDW = [o for o, t in WORDS if 16.0 < t < 17.5]
LINES = {l['i']: l for l in json.load(open(ROOT + '/lines.json', encoding='utf-8'))}
# kind: F floor, C ceiling, L wall facing +X, R wall facing -X, A wall facing -Y, B wall facing +Y,
#       S standing on floor facing -Y, SX standing facing -X, SKY floating facing -Y, BF flat on bed (reads from -X)
# bounds: camera box (x0,x1,y0,y1,z0,z1)
BA1 = (-2.1, 2.1, 6.3, 10.3, 0.9, 2.5)
BAL = (-3.6, 3.6, 11.0, 59.0, Z0 + 1.2, 6.0)
BTU = (-1.8, 1.8, 60.5, 111.6, Z0 + 0.9, Z0 + TH - 0.35)
BP = (P0 + 0.35, P1 - 0.35, PY0 + 0.35, PY1 - 0.3, 0.9, 2.45)
BR = (RFX0 + 0.6, RFX1 - 0.6, RFY0 + 0.6, RFY1 - 0.6, 1.1, 8.0)
BFLY = (60, 140, 30, 360, -2.0, 12.0)
# ---- v7: fly-over is a chain of set pieces; the lead is in every one of them
MG = Merge()
FLY = {}
REDS7 = {57: ['خل'], 58: ['نبینم'], 59: ['نگاتم'], 61: ['تکست'], 62: ['بالکنی'], 63: ['تنها'], 64: ['ده'],
         65: ['مینویسم'], 66: ['خطریه'], 67: ['بخیه'], 68: ['دلخوره'], 69: ['دلهره'], 70: ['بی', 'تو'], 71: ['ول'],
         72: ['فاصله'], 73: ['بری'], 74: ['سیاهی']}
M_WINE = emit_mat('winq', (1.0, 0.68, 0.4), 2.2); M_WINC = emit_mat('winqc', (0.6, 0.72, 1.0), 1.6)
M_WIND = flat_mat('wind', (0.015, 0.017, 0.02), 0.1)
M_MURAL = tex_mat('mural', 'painted_plaster_wall', 0.35, (0.36, 0.33, 0.36), rough=0.9, bump=0.3)
def win_grid(fx, nx, y, skip):
    """window quads on a hero facade at x=fx (normal nx), leaving the lyric panel 'skip'=(dy,z0,z1) clear"""
    for z in np.arange(-11.0, 5.0, 3.0):
        for dy in np.arange(-3.9, 4.0, 2.6):
            if abs(dy) < skip[0] and skip[1] < z + 1.0 and z < skip[2]: continue
            m_ = M_WINE if rngc.random() < 0.45 else (M_WINC if rngc.random() < 0.25 else M_WIND)
            x_ = fx + nx * 0.02; y0_, y1_ = y + dy - 0.55, y + dy + 0.55
            pts = [(x_, y0_, z), (x_, y1_, z), (x_, y1_, z + 1.4), (x_, y0_, z + 1.4)]
            quad('hwin', pts if nx < 0 else pts[::-1], m_)
def lwin(i):
    a = LINES[i]['times'][0] - 1.3
    b = LINES[i + 1]['times'][0] - 0.45 if i + 1 in LINES else a + 6
    return a, b
def rim(pos, e=220, col=(0.55, 0.7, 1.0), r=0.25):
    L_ = bpy.data.lights.new('rim', 'POINT'); L_.energy = e; L_.color = col; L_.shadow_soft_size = r
    o_ = bpy.data.objects.new('rim', L_); o_.location = pos; sc.collection.objects.link(o_)
for i, kd, y in HROWS:
    reds = REDS7.get(i, [])
    ta, tb = lwin(i)
    if kd == 'F':
        RZ = -4.0
        bx((OX + 1.0, y, -25.0), (10.0, 10.0, 42.0), M_CONC, 'hero')
        for dx in (-4.9, 4.9): bx((OX + 1.0 + dx, y, RZ + 0.5), (0.25, 10.0, 1.0), M_BRICK)
        bx((OX + 1.0, y + 4.9, RZ + 0.5), (10.0, 0.25, 1.0), M_BRICK)
        MG.box((OX - 2.6, y + 3.6, RZ + 0.5), (0.95, 0.95, 1.0), 2); MG.box((OX - 2.6, y + 2.85, RZ + 0.35), (0.45, 0.6, 0.45), 2)
        MG.box((OX + 4.4, y + 3.6, RZ + 0.2), (1.1, 1.1, 0.4), 0); MG.cyl((OX + 4.4, y + 3.6, RZ + 1.05), 0.5, 1.3, 3)
        MG.cyl((OX + 4.7, y - 3.8, RZ + 0.6), 0.03, 1.2, 5, 6); MG.cyl((OX + 4.7, y - 3.7, RZ + 1.25), 0.4, 0.06, 4, 16, Matrix.Rotation(1.1, 4, 'X'))
        L_ = bpy.data.lights.new('herol', 'POINT'); L_.energy = 650; L_.color = (1.0, 0.7, 0.45); L_.shadow_soft_size = 0.4
        o_ = bpy.data.objects.new('herol', L_); o_.location = (OX + 3.5, y - 3.0, RZ + 2.4); sc.collection.objects.link(o_)
        FLY[i] = ('F', (OX + 0.6, y - 0.7, RZ + 0.02), 4.8, 1.0, reds, BFLY)
        lx, ly = OX + 1.9, y + 1.5
        rim((lx + 0.3, ly + 2.2, RZ + 2.3), 260)
        if i == 58:   # a bed alone on the roof - "I want to sleep and not see"
            load_model('GothicBed_01', (OX + 2.6, y + 2.6), bed_rot, length=2.1, zfloor=RZ)
            bpy.context.view_layer.update(); dg = bpy.context.evaluated_depsgraph_get()
            btop = top_at(OX + 2.6, y + 2.5, RZ + 2.0)
            lead((OX + 1.95, y + 2.3, btop - 0.8), 90, 'sitbed', ta, tb, f'lead_f{i}')
        elif i == 65:  # writing at a desk on the roof
            load_model('WoodenTable_01', (lx + 0.73, ly), math.pi / 2, length=1.1, zfloor=RZ)
            load_model('WoodenChair_01', (lx + 0.08, ly), -math.pi / 2, height=0.95, zfloor=RZ)
            load_model('binder_notebook', (lx + 0.63, ly - 0.1), 0.3, length=0.3, zfloor=RZ + (thi.z - tlo.z))
            lead((lx, ly, RZ - 0.33), -90, 'write', ta, tb, f'lead_f{i}')
            sp_ = bpy.data.lights.new('rdesk', 'SPOT'); sp_.energy = 80; sp_.spot_size = 1.2; sp_.color = (1, 0.8, 0.55)
            so_ = bpy.data.objects.new('rdesk', sp_); so_.location = (lx + 0.9, ly + 0.3, RZ + 1.4); sc.collection.objects.link(so_)
            so_.rotation_euler = (math.radians(25), 0, math.radians(40))
        elif i == 61:  # phone in hand, cold screen light on the hood
            lead((lx, ly, RZ), 0, 'phone', ta, tb, f'lead_f{i}')
            pl_ = bpy.data.lights.new('phl', 'POINT'); pl_.energy = 18; pl_.color = (0.6, 0.75, 1.0); pl_.shadow_soft_size = 0.05
            po_ = bpy.data.objects.new('phl', pl_); po_.location = (lx - 0.15, ly + 0.4, RZ + 1.35); sc.collection.objects.link(po_)
        elif i == 70:
            lead((lx, ly, RZ), 20, 'smoke', ta, tb, f'lead_f{i}')
        else:
            lead((lx, ly, RZ), 0 if i != 68 else 30, 'headdown' if i in (68, 73) else 'stand', ta, tb, f'lead_f{i}')
    elif kd in ('L', 'R'):
        s_ = 1 if kd == 'L' else -1
        fx = OX + 1.0 - 6.0 * s_          # facade x (95 / 107)
        bx((fx - s_ * 4.0, y, -20.0), (8.0, 9.0, 50.0), M_BRICK, 'hero')
        if False: quad('mural', [(fx + s_ * 0.01, y - 3.3, -0.9), (fx + s_ * 0.01, y + 3.3, -0.9), (fx + s_ * 0.01, y + 3.3, 3.6), (fx + s_ * 0.01, y - 3.3, 3.6)][::(1 if s_ < 0 else -1)], M_MURAL)
        win_grid(fx, s_, y, (3.4, -2.6, 3.8))
        roof_clutter(fx - s_ * 4.0, y, 8.0, 9.0, 5.0)
        FLY[i] = (kd, (fx, y, 1.6), 5.0, 0.8, reds, BFLY)
        # balcony right under the lyric, the lead leaning on its rail
        zb = -1.75
        MG.box((fx + s_ * 0.6, y, zb), (1.2, 2.4, 0.14), 0)
        MG.box((fx + s_ * 1.18, y, zb + 0.95), (0.05, 2.4, 0.05), 1)
        for yy_ in np.arange(-1.15, 1.2, 0.13): MG.box((fx + s_ * 1.18, y + yy_, zb + 0.5), (0.02, 0.02, 0.9), 1)
        for sg in (-1, 1):
            MG.box((fx + s_ * 0.6, y + sg * 1.18, zb + 0.95), (1.2, 0.05, 0.05), 1)
            for xx_ in np.arange(0.1, 1.2, 0.13): MG.box((fx + s_ * xx_, y + sg * 1.18, zb + 0.5), (0.02, 0.02, 0.9), 1)
        MG.box((fx + s_ * 0.45, y - 0.85, zb + 0.4), (0.6, 0.6, 0.7), 2)
        lead((fx + s_ * 0.62, y + 0.35, zb + 0.07), -90 * s_, 'rail', ta, tb, f'lead_{kd}{i}')
        rim((fx + s_ * 0.25, y + 1.1, zb + 2.4), 140, (1.0, 0.7, 0.45))
        A_ = bpy.data.lights.new('facl', 'AREA'); A_.energy = 260; A_.size = 3.0; A_.color = (1.0, 0.72, 0.48)
        ao_ = bpy.data.objects.new('facl', A_); ao_.location = (fx + s_ * 3.2, y - 1.0, 2.2); sc.collection.objects.link(ao_)
        ao_.rotation_euler = (0, math.radians(-90 * s_ + 0), 0)
        ao_.rotation_euler = Vector((-s_, 0.25, -0.2)).to_track_quat('-Z', 'Y').to_euler()
    else:   # SKY = rooftop billboard
        RZ = -3.0; big = (i == 74)
        bx((OX + 1.0, y + 1.0, -24.0), (10.0, 8.0, 42.0), M_CONC, 'hero')
        for dx in (-4.9, 4.9): bx((OX + 1.0 + dx, y + 1.0, RZ + 0.5), (0.25, 8.0, 1.0), M_BRICK)
        cz = RZ + (3.2 if big else 2.7)
        pw = 6.6 if big else 5.6; ph = 2.6 if big else 2.1
        MG.box((OX + 1.0, y + 0.2, cz), (pw, 0.12, ph), 1)
        for dx in (-pw / 2 + 0.4, pw / 2 - 0.4):
            MG.box((OX + 1.0 + dx, y + 0.35, (RZ + cz - ph / 2) / 2), (0.12, 0.12, cz - ph / 2 - RZ), 5)
            MG.box((OX + 1.0 + dx, y + 0.9, (RZ + cz) / 2), (0.1, 0.1, cz - RZ), 5)
        MG.box((OX + 1.0, y + 0.35, cz - ph / 2 - 0.05), (pw, 0.5, 0.06), 5)
        for dx in (-1.8, 1.8):
            sp_ = bpy.data.lights.new('bbl', 'SPOT'); sp_.energy = 170; sp_.spot_size = 1.3; sp_.color = (1.0, 0.75, 0.5); sp_.shadow_soft_size = 0.1
            so_ = bpy.data.objects.new('bbl', sp_); so_.location = (OX + 1.0 + dx, y - 0.9, cz - ph / 2 - 0.1); sc.collection.objects.link(so_)
            so_.rotation_euler = Vector((0, 0.45, 1)).to_track_quat('-Z', 'Y').to_euler()
        FLY[i] = ('SKY', (OX + 1.0, y + 0.05, cz), pw - 0.6, 0.9 if big else 0.72, reds, BFLY)
        rim((OX + 1.0 - pw / 2 + 1.3, y - 0.3, RZ + 2.2), 200)
        lead((OX + 1.0 - pw / 2 + 1.1, y - 1.3, RZ), 0, 'headdown' if i in (63, 67) else 'stand', ta, tb, f'lead_b{i}')
MG.done('herodetail')
# rooftop neon signs over the corridor (Persian shop/brand words), some buzzing
SIGNW = ['داروخانه', 'نانوایی', 'سوپرمارکت', 'کبابی', 'آژانس', 'هتل', 'کافه', 'بیمه', 'خیاطی', 'آرایشگاه', 'پیتزا', 'لبنیات', 'تعمیرات', 'موبایل']
NEONC = [(1.0, 0.15, 0.2), (0.2, 0.9, 1.0), (0.3, 1.0, 0.45), (1.0, 0.55, 0.15), (0.85, 0.3, 1.0)]
NEONM = [emit_mat(f'neonsign{k}', c, 6.0) for k, c in enumerate(NEONC)]
cand = [b for b in BLD if 92 - 14 < b[0] < 110 + 14 and 40 < b[1] < 330 and -8 < b[4] < 8 and abs(b[0] - (OX + 1)) > 10]
rngs = np.random.default_rng(11)
for k, (cx, cy, sx_, sy_, top) in enumerate(cand[::3][:26]):
    w = SIGNW[k % len(SIGNW)]
    em_ = 1.1; wd = G[w]['w'] * em_
    side = 1 if cx < OX + 1 else -1           # face the lane
    fx = cx + side * (sx_ / 2 - 0.6)
    z0 = top + 0.9
    for dy in (-wd / 2 + 0.2, wd / 2 - 0.2):
        cyl('spost', (fx, cy + dy, top + 0.5), 0.04, 1.0 + em_ * 0.9, M_METAL, 6)
    mat_ = NEONM[int(rngs.integers(0, len(NEONM)))]
    phrase([[w]], [0.0], (fx + side * 0.05, cy, z0 + 0.25 * em_), (0, -side, 0), Z, em_, mat=mat_, register=False, depth=0.06)
    if rngs.random() < 0.4:   # this one buzzes: its own copy of the material flickers
        m2 = mat_.copy(); SIGNS[-1].data.materials[0] = m2
        em_node = [n for n in m2.node_tree.nodes if n.type == 'EMISSION'][0]
        for f_ in range(1, NF + 1, 3):
            tt_ = (f_ - 1) / FPS
            v_ = 6.0 if (math.sin(tt_ * 3.1 + k) + math.sin(tt_ * 11.7 + 2 * k)) > -1.35 else 0.4
            em_node.inputs['Strength'].default_value = v_; em_node.inputs['Strength'].keyframe_insert('default_value', frame=f_)
    pl_ = bpy.data.lights.new('nl', 'POINT'); pl_.energy = 120; pl_.color = NEONC[0] if False else mat_.node_tree.nodes['Emission'].inputs['Color'].default_value[:3]
    po_ = bpy.data.objects.new('nl', pl_); po_.location = (fx + side * 0.8, cy, z0 + 0.4); sc.collection.objects.link(po_)
LAY = {
    6: ('C', (1.2, 9.25, RH), 1.8, 0.34, ['جهنم'], BA1),
    7: ('C', (-1.0, 7.9, RH), 1.9, 0.36, ['سقفمون'], BA1),
    8: ('F', (-1.0, 11.4, 0.0), 2.0, 0.40, [], (-2.0, 1.5, 9.0, 11.8, 0.9, 2.5)),
    9: ('SKY', (0.0, 24.0, -0.2), 7.4, 2.1, ['دور'], BAL, (-0.95, 11.55, 1.62)),
    10: ('L', (-AW, 16.5, -2.2), 5.0, 0.75, ['زور'], (-3.6, 3.6, 11.0, 59.0, -6, 6)),
    11: ('F', (0, 17.5, Z0), 6.0, 1.0, ['لعنتی'], BAL),
    12: ('L', (-AW, 21.5, Z0 + 2.3), 4.5, 0.7, ['اشک'], BAL),
    13: ('R', (AW, 25.5, Z0 + 2.2), 4.5, 0.75, [], BAL),
    14: ('R', (AW, 30.0, Z0 + 2.7), 4.0, 0.6, ['یکی'], BAL),
    15: ('F', (0, 35.5, Z0), 6.0, 1.0, ['عوضی'], BAL),
    16: ('L', (-AW, 40.0, Z0 + 2.3), 4.5, 0.7, ['اشک'], BAL),
    17: ('R', (AW, 44.5, Z0 + 2.2), 4.5, 0.75, [], BAL),
    18: ('A', (0, 59.98, Z0 + 4.7), 7.0, 0.85, ['یکی'], BAL),
    19: ('S', (-0.35, 65.5, Z0), 2.9, 0.48, ['معما'], BTU),
    20: ('S', (0.35, 70.0, Z0), 2.9, 0.48, ['کجایی'], BTU),
    21: ('F', (0, 74.0, Z0), 3.6, 0.5, ['چرائه'], BTU),
    22: ('C', (0, 78.0, Z0 + TH), 2.0, 0.42, ['خاموش'], BTU),
    23: ('S', (-0.35, 82.0, Z0), 2.9, 0.48, [], BTU),
    24: ('S', (0.35, 86.0, Z0), 2.9, 0.48, ['هفته'], BTU),
    25: ('F', (0, 89.5, Z0), 3.6, 0.5, ['لعنتی', 'پلیدی'], BTU),
    26: ('S', (-0.35, 93.0, Z0), 2.9, 0.48, [], BTU),
    27: ('S', (0.35, 96.5, Z0), 2.9, 0.48, ['تَوهم'], BTU),
    28: ('F', (0, 98.8, Z0), 3.6, 0.5, ['سایه'], BTU),
    29: ('L', (-TW, 102.0, Z0 + 1.7), 3.2, 0.52, ['فحش'], BTU),
    30: ('R', (TW, 104.0, Z0 + 1.7), 3.2, 0.52, [], BTU),
    31: ('L', (-TW, 106.3, Z0 + 1.7), 3.0, 0.5, ['خدا'], BTU),
    32: ('F', (0, 105.6, Z0), 3.0, 0.55, 'ALL', BTU),
    33: ('A', (0, 111.98, Z0 + 1.55), 3.6, 0.5, ['اطمینان'], BTU, (0, 107.6, Z0 + 1.55)),
    34: ('F', (0, 109.0, Z0), 2.6, 0.46, ['قفس'], BTU, (0.0, 107.2, Z0 + 2.45)),
    35: ('F', (OX - 0.6, 1.5, 0), 2.2, 0.55, [], BP),
    36: ('L', (P0, 3.2, 1.75), 2.0, 0.36, ['خستگی'], BP),
    37: ('C', (OX - 0.3, 3.4, PH), 1.8, 0.34, [], BP),
    38: ('A', (OX + 0.4, PY1 - 0.02, 1.6), 1.8, 0.34, ['زنگ'], BP),
    39: ('SX', (OX + 1.75, 2.9, 1.42), 1.6, 0.34, [], BP),
    40: ('B', (OX - 1.0, PY0 + 0.02, 1.65), 2.2, 0.34, ['دود'], BP),
    41: ('R', (P1, 1.15, 1.9), 1.7, 0.32, ['دیوونه'], BP),
    42: ('F', (OX - 0.7, 3.4, 0), 1.9, 0.36, ['خفه'], BP),
    43: ('BF', (OX + 1.75, 2.9, BED_TOP2 + 0.012), 1.5, 0.26, ['خون'], BP, (OX + 0.85, 3.45, BED_TOP2 + 1.55)),
    44: ('B', (OX + 1.3, PY0 + 0.02, 1.7), 1.6, 0.30, ['بمون'], BP),
    45: ('C', (OX - 0.3, 1.6, PH), 1.8, 0.30, ['گناهِ'], BP),
    46: ('L', (P0, 1.1, 1.65), 1.4, 0.28, ['قرص'], BP),
    47: ('A', (OX + 1.75, PY1 - 0.02, 2.0), 1.1, 0.26, [], BP),
    48: ('F', (OX - 1.0, 7.5, 0), 3.0, 0.75, [], BR),
    49: ('S', (OX - 2.5, 11.5, 0), 3.4, 0.55, ['اشک'], BR),
    50: ('F', (OX + 2.5, 13.5, 0), 3.4, 0.70, [], BR),
    51: ('S', (OX + 2.5, 17.5, 0), 3.4, 0.50, ['یکی'], BR),
    52: ('F', (OX - 1.0, 20.0, 0), 3.4, 0.80, ['عوضی'], BR),
    53: ('S', (OX - 3.0, 23.5, 0), 3.4, 0.55, ['اشک'], BR),
    54: ('F', (OX + 1.0, 26.5, 0), 3.4, 0.75, [], BR),
    55: ('SKY', (OX + 1.0, 46.0, 4.0), 10.0, 1.4, ['یکی'], BR, (OX + 1.0, 31.0, 1.9)),
}
LAY.update(FLY)
for k, i in enumerate(range(75, 83)):
    x, y = LAND[k]
    LAY[i] = ('F', (x, y, -3.0), 6.5, 1.05, ['اشک', 'یکی', 'عوضی'] if i in (76, 78, 79, 80, 82) else [], BFLY)

KIND = {  # right, up
    'F': (X, Y), 'C': (X, NY), 'L': (Y, Z), 'R': (NY, Z), 'A': (X, Z), 'B': (NX, Z),
    'S': (X, Z), 'SX': (NY, Z), 'SKY': (X, Z), 'BF': (NY, X)}
NORM = {'F': Z, 'C': NZ, 'L': X, 'R': NX, 'A': NY, 'B': Y, 'S': NY, 'SX': NX, 'SKY': NY, 'BF': Z}

def wrap(words, em, wmax, gap=0.28):
    lines, cur, w = [], [], 0
    for wd in words:
        ww = G[wd]['w'] * em
        add = ww + (gap * em if cur else 0)
        if cur and w + add > wmax: lines.append(cur); cur, w = [wd], ww
        else: cur.append(wd); w += add
    if cur: lines.append(cur)
    # balance: avoid a lone short last line
    if len(lines) >= 2 and len(lines[-1]) == 1 and len(lines[-2]) > 2:
        lines[-1].insert(0, lines[-2].pop())
    width = max(sum(G[x]['w'] * em for x in l) + gap * em * (len(l) - 1) for l in lines)
    return lines, width

LINEOBJ = {}
SHOTS = []  # (line, anchor centre, normal, width, height, bounds, cam override)
for i in range(6, 83):
    l = LINES[i]; spec = LAY[i]
    kind, anc, wmax, em, reds, bnd = spec[:6]
    camo = spec[6] if len(spec) > 6 else None
    words = [w for w in l['words'] if w in G]
    times = [t - 0.08 for t in l['times']][:len(words)]
    right, up = KIND[kind]
    # v7: shrink the lyric until the (wall-clamped) camera can frame it with a margin
    for _it in range(4):
        lines, width = wrap(words, em, wmax)
        n = len(lines); lh = 1.02
        hgt = (n - 1) * lh * em + em
        if camo is not None or kind in ('F', 'BF', 'C'): break
        cen_ = Vector(anc) + (Vector((0, 0, hgt / 2 + 0.06)) if kind in ('S', 'SX') else Vector())
        p_, tg_ = cam_for(cen_, Vector(NORM[kind]), width, hgt, bnd, kind)
        dist = abs((cen_ - p_).dot(Vector(NORM[kind])))
        vis = 1.19 * dist
        if width * 1.15 <= vis or em < 0.2: break
        f_ = max(0.6, vis / (width * 1.15)); em *= f_; wmax *= f_
    if i in CHORUS_LINES: pass
    upv = Vector(up)
    centre = Vector(anc)
    if kind in ('S', 'SX'):
        centre = centre + Vector((0, 0, hgt / 2 + 0.06))
    origin = centre + upv * ((n - 1) * lh * em / 2) - upv * (0.25 * em) + upv * (0.25 * em) - upv * 0.0
    origin = centre + upv * ((n - 1) * lh * em / 2 - 0.25 * em)
    _n0 = len(WORDS)
    phrase(lines, times, origin, right, up, em, reds=() if reds == 'ALL' else tuple(reds), allred=(reds == 'ALL'), offs=1.0, neon=(HOOK if i in CHORUS_LINES else ()))
    LINEOBJ[i] = (kind, [w for w, _ in WORDS[_n0:]], centre)
    SHOTS.append((i, centre, Vector(NORM[kind]), width, hgt, bnd, camo, kind, times))

for ob, t in WORDS:
    f0 = int(round((t - T0) * FPS)) + 1
    for f, s in [(max(1, f0 - 3), 0.0), (f0 + 2, 1.12), (f0 + 5, 1.0)]:
        ob.scale = (s, s, s); ob.keyframe_insert('scale', frame=f)
    if f0 - 3 > 1:
        ob.scale = (0, 0, 0); ob.keyframe_insert('scale', frame=1)

# ---- v6: hide free-standing words once their shot is over (camera flies through them otherwise)
HIDE = {}
for i, (kind, obs, centre) in LINEOBJ.items():
    if kind in ('S', 'SKY', 'SX') and i + 1 in LINES and i not in (55, 74):
        tn = LINES[i + 1]['times'][0]
        HIDE[i] = tn - 0.75
        f1 = int(round((tn - 0.85 - T0) * FPS)) + 1; f2 = f1 + 6
        for ob in obs:
            ob.scale = (1, 1, 1); ob.keyframe_insert('scale', frame=f1)
            ob.scale = (0, 0, 0); ob.keyframe_insert('scale', frame=f2)
# ---- v6: lead stands in front of each tunnel sign, looking at it
for i in (19, 20, 23, 24, 26, 27):
    kind, obs, c = LINEOBJ[i]
    ta = LINES[i]['times'][0] - 0.6; tb = LINES[i + 1]['times'][0] - 0.7
    lead((-0.95 if c.x > 0 else 0.95, c.y - 1.2, Z0), 0, 'stand', ta, tb, f'lead_tun{i}')
# ---- v6: last line drops away, title lands on the final roof
for ob in LINEOBJ[82][1]:
    f1 = int(round((331.0 - T0) * FPS)) + 1
    ob.scale = (1, 1, 1); ob.keyframe_insert('scale', frame=f1)
    ob.scale = (0, 0, 0); ob.keyframe_insert('scale', frame=f1 + 10)
_n0 = len(WORDS)
phrase([['شب', 'که', 'میشه']], [333.2, 333.6, 334.0], (101.2, 341.2, -3.0 + 0.02), X, Y, 1.35, allred=True)
for ob, t in WORDS[_n0:]:
    f0 = int(round((t - T0) * FPS)) + 1
    for f, sc_ in [(1, 0.0), (f0 - 3, 0.0), (f0 + 3, 1.12), (f0 + 7, 1.0)]:
        ob.scale = (sc_, sc_, sc_); ob.keyframe_insert('scale', frame=max(1, f))
# ---- v7: lyrics breathe with the kick; the hook neon flares hardest in the choruses
BEATS = json.load(open(ROOT + '/beats.json'))
CHW = [(26.0, 56.0), (188.5, 216.0), (297.0, 326.0)]
for m_, base, amp in [(M_TXT, 0.45, 0.35), (M_RED, 0.75, 0.5), (M_NEON, 1.1, 1.6)]:
    sock = m_.node_tree.nodes['Principled BSDF'].inputs['Emission Strength']
    lastf = -10
    for bt, st in zip(BEATS['beats'], BEATS['strength']):
        f0 = int(round((bt - T0) * FPS)) + 1
        if f0 <= lastf + 3: continue
        ch = any(a <= bt <= b for a, b in CHW)
        a_ = amp * (1.0 if ch else 0.3) * min(1.0, 0.4 + st)
        for f_, v_ in [(f0 - 1, base), (f0, base + a_), (f0 + 6, base)]:
            sock.default_value = v_; sock.keyframe_insert('default_value', frame=max(1, f_))
        lastf = f0
    sock.default_value = base

# v7: bed lyric leaves after the room shots (it sat cropped at the frame edge)
for ob in BEDW:
    f1 = int(round((25.6 - T0) * FPS)) + 1
    ob.scale = (1, 1, 1); ob.keyframe_insert('scale', frame=f1)
    ob.scale = (0, 0, 0); ob.keyframe_insert('scale', frame=f1 + 5)

# ======================================================================
# CAMERA
# ======================================================================
# segment list: (t, pos, target, mode) ; mode of the segment ENDING at this key: 'hold' linear, 'move' eased, 'cut'
K = [
    (0.0,  (0.0, -0.92, 1.5), (0.0, 6.0, 1.25), 'hold'),
    (5.0,  (0.0, -0.75, 1.55), (0.0, 6.0, 1.2), 'hold'),
    (6.0,  (0.0, -0.65, 1.55), (0.0, 6.0, 1.2), 'hold'),
    (7.8,  (0.0, -0.2, 1.55), (0.0, 2.8, 0.3), 'move'),
    (8.7,  (0.0, 0.25, 1.55), (0.0, 2.35, 0.0), 'move'),
    (9.8,  (0.0, 0.75, 1.5), (0.0, 2.3, 0.0), 'hold'),
    (10.4, (-0.45, 1.3, 1.55), (CW, 3.75, 1.5), 'move'),
    (11.4, (-0.55, 1.6, 1.55), (CW, 3.75, 1.5), 'hold'),
    (12.3, (0.45, 2.9, 1.55), (-CW, 4.55, 1.5), 'move'),
    (13.9, (0.55, 3.15, 1.55), (-CW, 4.55, 1.5), 'hold'),
    (14.6, (0.0, 3.5, 1.55), (0.0, 5.25, 0.0), 'move'),
    (15.6, (0.0, 3.95, 1.55), (0.0, 5.3, 0.0), 'hold'),
    (16.3, (0.1, 5.4, 1.6), (0.9, 8.6, 1.0), 'move'),
    (17.0, (0.3, 6.45, 1.75), (1.6, 9.75, 1.25), 'move'),
    (17.8, (0.4, 6.8, 1.75), (1.6, 9.75, 1.25), 'hold'),
    (18.5, (0.2, 7.0, 1.65), (RX1, 7.95, 1.75), 'move'),
    (19.9, (0.1, 7.2, 1.65), (RX1, 7.95, 1.75), 'hold'),
    (20.6, (0.4, 7.9, 1.6), (RX0, 8.6, 1.65), 'move'),
    (22.6, (0.3, 8.1, 1.6), (RX0, 8.6, 1.65), 'hold'),
    (23.3, (-0.4, 6.95, 1.7), (-0.55, 8.55, 0.0), 'move'),
    (25.2, (-0.45, 6.8, 1.75), (-0.55, 8.55, 0.0), 'hold'),
]
VIA = {  # extra keys inserted before the shot of line i: list of (dt before shot start, pos, target)
    9: [(0.9, (-0.9, 10.2, 1.6), (-0.9, 20.0, 1.4))],
    10: [(1.2, (-0.85, 12.5, 1.75), (-3.0, 16.5, -1.0))],
    48: [(1.4, (OX - 1.15, 3.9, 1.6), (OX - 1.15, 8.0, 1.2)), (0.7, (OX - 1.15, 5.6, 1.65), (OX - 1.0, 9.0, 0.3))],
    56: [(1.0, (OX + 1.0, 33.0, 2.6), (OX + 1.0, 44.0, 2.4))],
    75: [(1.2, (101.0, 280.0, 4.5), (101.0, 290.0, -3.0))],
}
CUTS = {35}  # shot starts with a hard cut (hidden by a dip to black in post)

TT = []
for idx, (i, centre, nrm, width, hgt, bnd, camo, kind, times) in enumerate(SHOTS):
    nxt = SHOTS[idx + 1][8][0] if idx + 1 < len(SHOTS) else T_END + 1
    tA = times[0] - 0.55
    if i == 6: tA = max(tA, 26.0)
    tB = min(max(times[-1] + 0.3, nxt - 0.95), nxt - 0.4)
    if i == 82: tB = T_END + 1
    TT.append([tA, max(tB, tA + 0.4)])
for idx, sh in enumerate(SHOTS):
    i = sh[0]
    if i in VIA and idx > 0:
        need = max(dt for dt, _, _ in VIA[i]) + 0.45
        TT[idx - 1][1] = min(TT[idx - 1][1], TT[idx][0] - need)
        TT[idx - 1][1] = max(TT[idx - 1][1], TT[idx - 1][0] + 0.3)
last = K[-1][0]
for idx, (i, centre, nrm, width, hgt, bnd, camo, kind, times) in enumerate(SHOTS):
    tA, tB = TT[idx]
    tA = max(tA, last + 0.3); tB = max(tB, tA + 0.3)
    p, tg = cam_for(centre, nrm, width, hgt, bnd, kind)
    if camo is not None: p = Vector(camo)
    vias = VIA.get(i, [])
    prev_t = last
    for n_, (dt, vp, vt) in enumerate(vias):
        tv = tA - dt
        if tv <= prev_t + 0.2:
            tv = prev_t + (tA - prev_t) * (n_ + 1) / (len(vias) + 1)
        K.append((tv, vp, vt, 'move')); prev_t = tv
    mode = 'cut' if i in CUTS else 'move'
    K.append((tA, tuple(p), tuple(tg), mode))
    p2 = p + (tg - p) * (0.10 if kind != 'SKY' else 0.18)
    if i == 82: p2 = p + Vector((0, 1.6, -1.0))
    K.append((tB, tuple(p2), tuple(tg), 'hold'))
    last = tB
K.sort(key=lambda k: k[0])
# v7 ending: after the last line drops, rise and pull back - lead, red title and the dark city in one frame
K = [k for k in K if k[0] < 330.4]
K += [(331.6, (101.2, 334.6, 0.9), (101.3, 340.4, -2.8), 'move'),
      (334.6, (101.3, 335.6, 0.7), (101.3, 341.0, -2.9), 'hold'),
      (346.5, (101.1, 334.0, 3.9), (101.3, 342.0, -2.2), 'move')]
K.sort(key=lambda k: k[0])
# v7 inserts: close shots cut into instrumental gaps (t0, t1, cam pos, target, lens mm)
INSERTS = [
    (130.3, 133.4, (-1.9, 110.7, Z0 + 0.55), (-0.75, 109.5, Z0 + 1.45), 28),          # through the cage bars, head down
    (154.45, 156.15, (OX + 0.7, 3.8, n2hi.z + 0.38), (OX + 0.38, 4.23, n2hi.z), 40),   # phone glowing next to the ashtray
    (193.25, 195.45, (OX + 2.2, 22.2, 2.15), (OX + 3.5, 26.8, 1.3), 26),            # over the shoulder: lead, city, Milad
    (200.85, 202.75, (OX + 4.1, 23.35, 1.78), (OX + 3.15, 24.9, 1.5), 40),            # hood profile, smoke
]
def insert_at(t):
    for a, b, p_, t_, l_ in INSERTS:
        if a <= t < b:
            u = (t - a) / (b - a)
            p_ = Vector(p_); t_ = Vector(t_)
            return p_ + (t_ - p_).normalized() * 0.18 * u, t_, l_
    return None
BT = json.load(open(ROOT + '/beats.json'))
def lens_punch(t):
    # tiny push on strong kicks inside the choruses
    out = 0.0
    for bt, st in zip(BT['beats'], BT['strength']):
        if bt > t: break
        if t - bt < 0.25 and st > 0.55 and any(a <= bt <= b for a, b in [(26.0, 56.0), (188.5, 216.0), (297.0, 326.0)]):
            out = max(out, (1 - (t - bt) / 0.25) * 1.2)
    return out

def interp(t):
    ts = [k[0] for k in K]
    j = int(np.searchsorted(ts, t, side='right'))
    if j <= 0: return Vector(K[0][1]), Vector(K[0][2])
    if j >= len(K): return Vector(K[-1][1]), Vector(K[-1][2])
    a, b = K[j - 1], K[j]
    u = (t - a[0]) / max(1e-6, b[0] - a[0])
    if b[3] == 'cut': u = 0.0 if u < 0.5 else 1.0
    elif b[3] == 'move': u = u * u * u * (u * (6 * u - 15) + 10)
    pa, pb, ta, tb = Vector(a[1]), Vector(b[1]), Vector(a[2]), Vector(b[2])
    # interpolate look direction (slerp-ish) rather than the target point
    da, db = (ta - pa), (tb - pb)
    la, lb = da.length, db.length
    p = pa.lerp(pb, u)
    dirv = da.normalized().slerp(db.normalized(), u) if da.normalized().dot(db.normalized()) > -0.99 else db.normalized()
    return p, p + dirv * (la + (lb - la) * u)

cd = bpy.data.cameras.new('cam'); cd.lens = 17; cd.sensor_width = 36; cd.clip_start = 0.03; cd.clip_end = 2000
cam = bpy.data.objects.new('cam', cd); sc.collection.objects.link(cam); sc.camera = cam
rng = np.random.default_rng(7)
def smooth_noise(n, sigma):
    x = rng.normal(0, 1, n + 80); k = np.exp(-np.linspace(-3, 3, 41) ** 2); k /= k.sum()
    return np.convolve(x, k, 'same')[40:40 + n] * sigma
nx, ny, nz, nr = (smooth_noise(NF + 2, s) for s in (0.05, 0.05, 0.04, 0.10))
prev = None
CAMLOG = []
prevq = None
for f in range(1, NF + 1):
    t = T0 + (f - 1) / FPS
    p, tg = interp(t)
    ins = insert_at(t)
    lens_f = 17.0 + lens_punch(t)
    if ins is not None:
        p, tg, lens_f = ins[0], ins[1], ins[2]
    speed = (p - prev).length * FPS if prev is not None else 0.0; prev = p.copy()
    walk = min(speed / 0.6, 1.0) if speed < 6 else 0.0
    p = p + Vector((nx[f] * 0.25 + 0.012 * walk * math.sin(t * 2 * math.pi * 0.95), ny[f] * 0.2, nz[f] * 0.25 + 0.018 * walk * abs(math.sin(t * 2 * math.pi * 0.95))))
    d = (tg - p)
    if d.length < 1e-4: d = Vector((0, 1, 0))
    qq = d.normalized().to_track_quat('-Z', 'Y')
    qq = qq @ __import__('mathutils').Quaternion((0, 0, 1), nr[f] * 0.25)
    q = qq.to_euler('XYZ', prevq) if prevq is not None else qq.to_euler('XYZ')
    prevq = q.copy()
    cam.location = p; cam.rotation_euler = q
    cam.keyframe_insert('location', frame=f); cam.keyframe_insert('rotation_euler', frame=f)
    cd.lens = lens_f; cd.keyframe_insert('lens', frame=f)
    CAMLOG.append((round(t, 3), tuple(round(v, 3) for v in p)))
for fc in cam.animation_data.action.fcurves:
    for kp in fc.keyframe_points: kp.interpolation = 'LINEAR'
for fc in cd.animation_data.action.fcurves:
    for kp in fc.keyframe_points: kp.interpolation = 'CONSTANT'
# v7: a lyric the camera is about to fly through disappears first (no white blobs across the lens)
LEND = {}
for i_, (kind_, obs_, c_) in LINEOBJ.items():
    for ob_ in obs_: LEND[ob_.name] = LINES[i_]['times'][-1] + 0.8
CPOS = np.array([c[1] for c in CAMLOG])
nh = 0
for ob, t in WORDS:
    tend = LEND.get(ob.name, t + 2.5)
    loc = np.array(ob.matrix_world.translation[:])
    bb_ = np.array([v[:] for v in ob.bound_box]); em_ = max(float((bb_.max(0) - bb_.min(0)).max()), 0.3)
    f0 = int(round((tend - T0) * FPS)) + 1
    if f0 >= len(CPOS): continue
    dd = np.linalg.norm(CPOS[f0:] - loc, axis=1)
    hit = np.where(dd < max(0.9, 0.75 * em_))[0]
    if not len(hit): continue
    fh = f0 + int(hit[0]) + 1 - 5
    fh = max(fh, f0)
    fc = ob.animation_data.action.fcurves
    sx_fc = [c for c in fc if c.data_path == 'scale' and c.array_index == 0]
    if sx_fc and sx_fc[0].evaluate(fh) < 0.05: continue   # already hidden (HIDE) - don't bring it back
    for c_ in [c for c in fc if c.data_path == 'scale']:
        for kp in [k for k in c_.keyframe_points if k.co.x >= fh]: c_.keyframe_points.remove(kp)
    ob.scale = (1, 1, 1); ob.keyframe_insert('scale', frame=fh)
    ob.scale = (0, 0, 0); ob.keyframe_insert('scale', frame=fh + 4)
    nh += 1
print('v7 hidden near-camera words', nh)
json.dump({'keys': [(k[0], k[1], k[2], k[3]) for k in K]}, open(ROOT + '/camkeys.json', 'w'))
# ---------------- run ----------------
sc.frame_start, sc.frame_end = 1, NF
mode = argv[0] if argv else 'still'
if mode == 'still':
    os.makedirs(ROOT + '/stills', exist_ok=True)
    for ts in argv[1:]:
        f = int(round((float(ts) - T0) * FPS)) + 1; sc.frame_set(f)
        sc.render.filepath = f'{ROOT}/stills/s_{float(ts):06.2f}.png'
        bpy.ops.render.render(write_still=True)
elif mode == 'anim':
    os.makedirs(ROOT + '/frames', exist_ok=True)
    sc.frame_start, sc.frame_end = int(argv[1]), int(argv[2])
    sc.render.filepath = ROOT + '/frames/'
    sc.render.use_overwrite = False
    bpy.ops.render.render(animation=True)
elif mode == 'save':
    bpy.ops.wm.save_as_mainfile(filepath=ROOT + '/scene.blend')
