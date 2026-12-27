"""One shot of the black and white film (blender/film.py has the others): a real crow glides over a sea of black keys.

Blender -b --factory-startup -P blender/flight.py -- OUT WIDTH(xHEIGHT) FIRST-LAST      (pictures 0-62, all of them rendered)
The crow, its feathers and the flight are all made here. C, A and W light up under it. The only colour is its eye.
"""
import math
import sys

import bpy
import numpy as np
from mathutils import Euler, Matrix, Quaternion, Vector
from mathutils.bvhtree import BVHTree

OUT, W, WANTED = sys.argv[sys.argv.index("--") + 1:]
W, H = (list(map(int, W.split("x"))) + [int(W.split("x")[0]) * 9 // 16])[:2]
START = 96   # the moment of the flight where the shot begins
WANTED = [START + int(f) for f in (range(int(WANTED.split("-")[0]), int(WANTED.split("-")[1]) + 1) if "-" in WANTED else WANTED.split(","))]
TALL = H > W
FRAMES = 200
rng = np.random.default_rng(7)

bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene


def lin(hex_):
    c = [int(hex_[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    return (*[x / 12.92 if x <= 0.04045 else ((x + 0.055) / 1.055) ** 2.4 for x in c], 1)


PAPER, KEY, LIT = (0.3, 0.3, 0.3, 1), (0.022, 0.022, 0.022, 1), (0.85, 0.85, 0.85, 1)
lerp = lambda a, b, t: a + (b - a) * t


def ease(a, b, x):
    t = min(max((x - a) / (b - a), 0), 1)
    return t * t * t * (t * (6 * t - 15) + 10)


# ---------------------------------------------------------------- materials
def material(name, color, rough, fog=(5, 30), **inputs):
    """A plain surface that fades into the dark with distance."""
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    n, l = mat.node_tree.nodes, mat.node_tree.links
    n.clear()
    bsdf = n.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Base Color"].default_value = color
    bsdf.inputs["Roughness"].default_value = rough
    for key, value in inputs.items():
        bsdf.inputs[key.replace("_", " ")].default_value = value
    cam, ramp = n.new("ShaderNodeCameraData"), n.new("ShaderNodeMapRange")
    ramp.interpolation_type = "SMOOTHSTEP"
    ramp.inputs["From Min"].default_value, ramp.inputs["From Max"].default_value = fog
    mist, mix, out = n.new("ShaderNodeEmission"), n.new("ShaderNodeMixShader"), n.new("ShaderNodeOutputMaterial")
    mist.inputs["Color"].default_value = PAPER
    l.new(cam.outputs["View Distance"], ramp.inputs["Value"])
    l.new(ramp.outputs["Result"], mix.inputs[0])
    l.new(bsdf.outputs[0], mix.inputs[1])
    l.new(mist.outputs[0], mix.inputs[2])
    l.new(mix.outputs[0], out.inputs["Surface"])
    return mat, bsdf


def feather_material():
    mat, bsdf = material("feather", (0.006, 0.007, 0.009, 1), 0.40, Specular_IOR_Level=0.42,
                         Sheen_Weight=0.05, Sheen_Roughness=0.35)
    n, l = mat.node_tree.nodes, mat.node_tree.links
    uv = n.new("ShaderNodeUVMap")
    sep = n.new("ShaderNodeSeparateXYZ")
    l.new(uv.outputs[0], sep.inputs[0])
    # Barbs: fine lines that run from the shaft out and towards the tip.
    side = n.new("ShaderNodeMath"); side.operation = "ABSOLUTE"
    l.new(sep.outputs["X"], side.inputs[0])
    slant = n.new("ShaderNodeMath"); slant.operation = "MULTIPLY_ADD"; slant.inputs[1].default_value = -0.35
    l.new(side.outputs[0], slant.inputs[0]); l.new(sep.outputs["Y"], slant.inputs[2])
    wave = n.new("ShaderNodeMath"); wave.operation = "MULTIPLY"; wave.inputs[1].default_value = 260
    l.new(slant.outputs[0], wave.inputs[0])
    sine = n.new("ShaderNodeMath"); sine.operation = "SINE"
    l.new(wave.outputs[0], sine.inputs[0])
    bump = n.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.22
    bump.inputs["Distance"].default_value = 0.004
    l.new(sine.outputs[0], bump.inputs["Height"]); l.new(bump.outputs[0], bsdf.inputs["Normal"])
    # A crow is not flat black: paler at the edges where the light grazes it.
    facing = n.new("ShaderNodeLayerWeight"); facing.inputs[0].default_value = 0.35
    tint = n.new("ShaderNodeMix"); tint.data_type = "RGBA"
    tint.inputs[6].default_value = (0.006, 0.006, 0.006, 1)
    tint.inputs[7].default_value = (0.05, 0.05, 0.05, 1)
    l.new(facing.outputs["Facing"], tint.inputs[0]); l.new(tint.outputs[2], bsdf.inputs["Base Color"])
    return mat


FEATHER = feather_material()
SKIN = material("skin", (0.004, 0.004, 0.005, 1), 0.8)[0]
BEAK = material("beak", (0.012, 0.012, 0.014, 1), 0.3, Specular_IOR_Level=0.6)[0]
MOUTH = material("mouth", (0.15, 0.15, 0.15, 1), 0.4)[0]
LEG = material("leg", (0.02, 0.02, 0.023, 1), 0.5)[0]
IRIS = material("iris", (1.0, 0.62, 0.02, 1), 0.3, Emission_Color=(1.0, 0.62, 0.02, 1), Emission_Strength=1.6)[0]
PUPIL = material("pupil", (0.001, 0.001, 0.001, 1), 0.04, Specular_IOR_Level=0.45)[0]

GLINT = material("glint", (1, 1, 1, 1), 0.5, Emission_Color=(1, 1, 1, 1), Emission_Strength=1.0)[0]


# ---------------------------------------------------------------- mesh helpers
def add(name, verts, faces, mat, uvs=None, parent=None, smooth=True):
    me = bpy.data.meshes.new(name)
    me.from_pydata([tuple(v) for v in verts], [], [tuple(f) for f in faces])
    if uvs is not None:
        layer = me.uv_layers.new()
        idx = np.empty(len(me.loops), int)
        me.loops.foreach_get("vertex_index", idx)
        layer.data.foreach_set("uv", np.asarray(uvs, float)[idx].ravel())
    if smooth:
        me.shade_smooth()
    me.materials.append(mat)
    ob = bpy.data.objects.new(name, me)
    scene.collection.objects.link(ob)
    ob.parent = parent
    return ob


def empty(name, parent=None):
    ob = bpy.data.objects.new(name, None)
    scene.collection.objects.link(ob)
    ob.parent = parent
    ob.rotation_mode = "QUATERNION"
    return ob


def leaf(rows=9, width=0.2, tip=0.55, droop=0.08, cup=0.16):
    """One feather along +X, 1 long, face up +Z: pointed base, broad vane, rounded tip."""
    ys = np.linspace(-1, 1, 5)
    v, uv, f = [], [], []
    for i in range(rows):
        x = i / (rows - 1)
        half = width * min(1, (x / 0.16) ** 0.6 + 0.12) * (1 - max(0, (x - tip) / (1 - tip)) ** 2.6 * 0.93)
        for y in ys:
            v.append((x - 0.07 * abs(y) * x, y * half, -droop * x * x - cup * half * y * y + (0.012 if y == 0 else 0)))
            uv.append((y, x))
    for i in range(rows - 1):
        for j in range(4):
            a = i * 5 + j
            f.append((a, a + 5, a + 6, a + 1))
    return np.array(v), np.array(f), np.array(uv)


def blob(parts, voxel=0.018):
    """Ellipsoids melted into one smooth body: (centre, radii, pitch in degrees)."""
    import bmesh
    bm = bmesh.new()
    for centre, radii, pitch in parts:
        m = Matrix.Translation(centre) @ Euler((0, math.radians(-pitch), 0)).to_matrix().to_4x4() @ Matrix.Diagonal((*radii, 1))
        bmesh.ops.create_icosphere(bm, subdivisions=4, radius=1, matrix=m)
    me = bpy.data.meshes.new("blob")
    bm.to_mesh(me); bm.free()
    ob = bpy.data.objects.new("blob", me)
    scene.collection.objects.link(ob)
    mod = ob.modifiers.new("r", "REMESH"); mod.mode = "VOXEL"; mod.voxel_size = voxel
    mod = ob.modifiers.new("s", "SMOOTH"); mod.factor = 0.6; mod.iterations = 22
    done = bpy.data.meshes.new_from_object(ob.evaluated_get(bpy.context.evaluated_depsgraph_get()))
    bpy.data.objects.remove(ob)
    done.materials.clear(); done.materials.append(SKIN); done.shade_smooth()
    return done


def coat(name, me, parent, spacing, length, flow, skip=lambda p: False, lift=0.2):
    """Cover a mesh with overlapping feathers that lie along `flow`."""
    tris = [(t.area, t.vertices) for t in (me.calc_loop_triangles() or me.loop_triangles)]
    areas = np.array([a for a, _ in tris])
    verts = np.empty(len(me.vertices) * 3); me.vertices.foreach_get("co", verts); verts = verts.reshape(-1, 3)
    normals = np.empty(len(me.vertices) * 3); me.vertices.foreach_get("normal", normals); normals = normals.reshape(-1, 3)
    pick = rng.choice(len(tris), 60000, p=areas / areas.sum())
    grid, kept = {}, []
    for t in pick:
        ids = list(tris[t][1])
        w = rng.dirichlet((1, 1, 1))
        p, nrm = w @ verts[ids], w @ normals[ids]
        if skip(p):
            continue
        gap = spacing(p)
        cell = tuple((p // 0.05).astype(int))
        near = [q for dx in (-1, 0, 1) for dy in (-1, 0, 1) for dz in (-1, 0, 1) for q in grid.get((cell[0] + dx, cell[1] + dy, cell[2] + dz), [])]
        if any(np.sum((q - p) ** 2) < gap * gap for q in near):
            continue
        grid.setdefault(cell, []).append(p)
        kept.append((p, nrm / np.linalg.norm(nrm)))
    lv, lf, luv = leaf(rows=6, width=0.3, tip=0.45, droop=0.07, cup=0.35)
    V, F, U = [], [], []
    for p, nrm in kept:
        d = np.asarray(flow(p), float)
        d = d - nrm * (d @ nrm)
        d /= max(np.linalg.norm(d), 1e-6)
        d = d + nrm * (lift + rng.normal(0, 0.05)) + np.cross(nrm, d) * rng.normal(0, 0.12)
        d /= np.linalg.norm(d)
        side = np.cross(nrm, d); side /= np.linalg.norm(side)
        up = np.cross(d, side)
        s = length(p) * rng.uniform(0.85, 1.15)
        F.append(lf + len(V) * len(lv))
        V.append(p - nrm * 0.03 * s + s * (lv @ np.array([d, side, up])))
        U.append(luv)
    return add(name, np.concatenate(V), np.concatenate(F), FEATHER, np.concatenate(U), parent)


def tube(points, radii, mat, name, parent, sides=10):
    pts = [Vector(p) for p in points]
    v, f = [], []
    for i, p in enumerate(pts):
        d = (pts[min(i + 1, len(pts) - 1)] - pts[max(i - 1, 0)]).normalized()
        q = d.to_track_quat("X", "Z")
        for k in range(sides):
            a = 2 * math.pi * k / sides
            v.append(p + q @ Vector((0, math.cos(a), math.sin(a))) * radii[i])
    for i in range(len(pts) - 1):
        for k in range(sides):
            a, b = i * sides + k, i * sides + (k + 1) % sides
            f.append((a, b, b + sides, a + sides))
    return add(name, v, f, mat, parent=parent)


def ball(name, mat, parent, at, r, scale=(1, 1, 1)):
    import bmesh
    bm = bmesh.new()
    bmesh.ops.create_icosphere(bm, subdivisions=4, radius=r)
    me = bpy.data.meshes.new(name); bm.to_mesh(me); bm.free()
    me.materials.append(mat); me.shade_smooth()
    ob = bpy.data.objects.new(name, me); scene.collection.objects.link(ob)
    ob.parent, ob.location, ob.scale = parent, at, scale
    return ob


# ---------------------------------------------------------------- the crow (faces +X, about 1.3 long)
bird = empty("bird")
trunk = empty("trunk", bird)
neck = empty("neck", trunk)

torso = blob([((0, 0, 0), (0.40, 0.235, 0.235), 4), ((0.20, 0, 0.03), (0.25, 0.215, 0.225), 15),
              ((-0.30, 0, 0.02), (0.24, 0.13, 0.115), -3), ((0.36, 0, 0.13), (0.17, 0.155, 0.165), 40)])
skin = bpy.data.objects.new("torso", torso); scene.collection.objects.link(skin); skin.parent = trunk
coat("plumage", torso, trunk, lambda p: 0.021 if p[0] > 0.2 else 0.027,
     lambda p: float(np.interp(p[0], [-0.5, 0, 0.45], [0.21, 0.165, 0.105])),
     lambda p: (-1, 0, -0.12 if p[2] < 0 else 0.02), lambda p: p[0] < -0.45)

NECK = Vector((0.40, 0, 0.17))
neck.location = NECK
neck.scale = [1.1] * 3   # young birds are all head
skull = blob([((0.0, 0, 0.0), (0.155, 0.142, 0.152), 40), ((0.115, 0, 0.115), (0.168, 0.137, 0.137), 10),
              ((0.215, 0, 0.095), (0.09, 0.076, 0.076), -8)], voxel=0.012)
skin = bpy.data.objects.new("skull", skull); scene.collection.objects.link(skin); skin.parent = neck
EYE = Vector((0.182, 0.112, 0.135))


def head_skip(p):
    eye = np.array([EYE.x, math.copysign(EYE.y, p[1]), EYE.z])
    return np.sum((p - eye) ** 2) < 0.034 ** 2 or p[0] > 0.283


coat("hood", skull, neck, lambda p: 0.0105 if p[0] > 0.1 else 0.016,
     lambda p: float(np.interp(p[0], [-0.12, 0.08, 0.28], [0.12, 0.062, 0.034])),
     lambda p: (-1, 0, -0.55 if p[0] < 0.05 else -0.1), head_skip, lift=0.17)
for s in (1, -1):
    ball("iris", IRIS, neck, (EYE.x, s * EYE.y, EYE.z), 0.0335, (1, 0.8, 1))
    ball("pupil", PUPIL, neck, (EYE.x + 0.003, s * (EYE.y + 0.013), EYE.z + 0.001), 0.019, (1, 0.8, 1))
    ball("glint", GLINT, neck, (EYE.x + 0.010, s * (EYE.y + 0.0265), EYE.z + 0.0125), 0.0046)


def bill(name, upper, parent, mat=BEAK, k=1.0):
    """Half a beak: thick at the face, a gentle hook at the tip."""
    v, f, rows, cols = [], [], 16, 13
    for i in range(rows):
        t = i / (rows - 1)
        x = t * (0.235 if upper else 0.205) * k
        wide = 0.05 * (1 - t) ** 0.62 * k + 0.0015
        tall = (0.074 if upper else 0.040) * (1 - t) ** 0.55 * k + 0.0015
        base = -0.030 * t ** 2.8 if upper else -0.018 * t ** 2
        for j in range(cols):
            a = math.pi * j / (cols - 1)
            v.append((x, math.cos(a) * wide, base + math.sin(a) * tall * (1 if upper else -1)))
    for i in range(rows - 1):
        for j in range(cols - 1):
            a = i * cols + j
            f.append((a, a + 1, a + cols + 1, a + cols))
        f.append((i * cols, (i + 1) * cols, (i + 1) * cols + cols - 1, i * cols + cols - 1))
    return add(name, v, f, mat, parent=parent)


face = empty("face", neck); face.location = (0.255, 0, 0.098)
face.scale = [0.86] * 3
face.rotation_quaternion = Euler((0, math.radians(7), 0)).to_quaternion()
bill("upper", True, face)
bill("palate", True, face, MOUTH, 0.9).scale = (0.92, 0.8, -0.12)
jaw = empty("jaw", face)
bill("lower", False, jaw)
tongue = bill("tongue", True, jaw, MOUTH, 0.75); tongue.scale = (0.9, 0.8, 0.16)

# Bristles that lie over the base of the beak.
lv, lf, luv = leaf(rows=5, width=0.08, tip=0.3, droop=0.2)
for i in range(46):
    s = 1 if i % 2 else -1
    ob = add("bristle", lv, lf, FEATHER, luv, face)
    a = rng.uniform(0.15, 1.45)
    ob.location = (-0.022, s * math.cos(a) * 0.05, math.sin(a) * 0.066)
    ob.rotation_euler = (s * (math.pi / 2 - a) * -1, rng.uniform(-0.1, 0.12), s * rng.uniform(-0.05, 0.16))
    ob.scale = [rng.uniform(0.07, 0.115)] * 3

# Tail: twelve feathers in a fan.
tail = empty("tail", trunk); tail.location = (-0.42, 0, 0.03)
long_leaf = leaf(rows=16, width=0.11, tip=0.8, droop=0.05, cup=0.2)
tail_feathers = []
for i in range(12):
    k = (i - 5.5) / 5.5
    ob = add("rectrix", *long_leaf[:2], FEATHER, long_leaf[2], tail)
    ob.rotation_mode = "QUATERNION"
    ob.scale = (0.74 - 0.07 * abs(k), 0.72, 0.5)
    ob.location = (0.05, 0.035 * k, -0.02 * abs(k) + 0.002 * i)
    tail_feathers.append((ob, k))

# Legs
legs = []
for s in (1, -1):
    hip = empty("hip", trunk); hip.location = (-0.02, s * 0.095, -0.17)
    thigh = blob([((0, 0, -0.03), (0.075, 0.06, 0.11), 0)], voxel=0.014)
    skin = bpy.data.objects.new("thigh", thigh); scene.collection.objects.link(skin); skin.parent = hip
    coat("trousers", thigh, hip, lambda p: 0.02, lambda p: 0.075, lambda p: (-0.25, 0, -1))
    shank = empty("shank", hip); shank.location = (0, 0, -0.11)
    tube([(0, 0, 0), (0.005, 0, -0.10), (0, 0, -0.205)], [0.021, 0.0145, 0.018], LEG, "tarsus", shank)
    foot = empty("foot", shank); foot.location = (0, 0, -0.205)
    for angle, size in ((0, 0.135), (26, 0.115), (-26, 0.115), (180, 0.10)):
        q = Euler((0, 0, math.radians(angle))).to_quaternion()
        pts = [q @ Vector(p) * size for p in ((0, 0, 0.02), (0.3, 0, 0.09), (0.62, 0, 0.03), (0.86, 0, 0.06), (1.0, 0, 0.0), (1.12, 0, -0.09))]
        tube(pts, [0.016, 0.0145, 0.0125, 0.0115, 0.007, 0.001], LEG, "toe", foot, 8)
    legs.append((hip, shank, foot, s))

# Wings: arm bones are only maths; every feather is placed on them each frame.
PRIM, SEC = 10, 11
wide_leaf = leaf(rows=16, width=0.135, tip=0.74, droop=0.05, cup=0.18)
slim_leaf = leaf(rows=18, width=0.098, tip=0.66, droop=0.07, cup=0.18)
cover_leaf = leaf(rows=8, width=0.24, tip=0.5, droop=0.08, cup=0.3)
wings = []
for s in (1, -1):
    quills = []
    for i in range(PRIM):
        ob = add("primary", *slim_leaf[:2], FEATHER, slim_leaf[2], trunk)
        quills.append((ob, "p", i / (PRIM - 1), 0.78 - 0.20 * abs(i / (PRIM - 1) - 0.72) ** 1.2, 0))
    for i in range(SEC):
        ob = add("secondary", *wide_leaf[:2], FEATHER, wide_leaf[2], trunk)
        quills.append((ob, "s", i / (SEC - 1), 0.52 + 0.04 * (1 - i / (SEC - 1)), 0))
    for row, (count, size) in enumerate(((22, 0.27), (24, 0.19), (26, 0.135), (26, 0.10), (26, 0.085))):
        for i in range(count):
            for under in ((False, True) if row < 2 else (False,)):
                ob = add("covert", *cover_leaf[:2], FEATHER, cover_leaf[2], trunk)
                quills.append((ob, "u" if under else "c", i / (count - 1), size * rng.uniform(0.94, 1.06), row))
    for q in quills:
        q[0].rotation_mode = "QUATERNION"
    arm = [tube([(0, 0, 0), (1, 0, 0)], [0.05, 0.04], SKIN, "arm", trunk) for _ in range(3)]
    for a in arm:
        a.rotation_mode = "QUATERNION"
    wings.append((s, quills, arm))


def frame_quat(x, up):
    x = x.normalized()
    y = up.cross(x).normalized()
    return Matrix((x, y, x.cross(y))).transposed().to_quaternion()


def pose_wing(wing, spread, flap, twist, frame):
    """spread 0 folded to 1 open; flap is the shoulder angle in radians, up positive."""
    s, quills, arm = wing
    # Built for the left wing (+Y), mirrored for the right.
    open_ = ease(0, 1, spread)
    shoulder = Vector((0.25, 0.15, 0.09))
    roll = Quaternion((1, 0, 0), flap * open_)
    lag = Quaternion((1, 0, 0), flap * open_ + twist * open_)
    d1 = Vector((-0.92, 0.17, -0.16)).lerp(Vector((-0.28, 0.95, 0.10)), open_).normalized()
    d2 = Vector((0.93, -0.02, 0.06)).lerp(Vector((0.30, 0.95, 0.02)), open_).normalized()
    d3 = Vector((-0.93, 0.03, -0.24)).lerp(Vector((-0.10, 0.99, -0.03)), open_).normalized()
    elbow = shoulder + (roll @ d1) * 0.29
    wrist = elbow + (roll @ d2) * 0.33
    hand = wrist + (lag @ d3) * 0.22
    up1 = roll @ Vector((0, 0.94, 0.42)).lerp(Vector((0.05, 0.0, 1)), open_).normalized()
    up2 = lag @ Vector((0, 0.95, 0.38)).lerp(Vector((0.05, 0.0, 1)), open_).normalized()
    back = Vector((-1, -0.10, -0.17)).lerp(Vector((-1, 0.0, -0.03)), open_)

    def on_arm(t):
        """0 at the wrist, 1 at the shoulder."""
        return wrist.lerp(elbow, t / 0.55) if t < 0.55 else elbow.lerp(shoulder, (t - 0.55) / 0.45)

    for ob, kind, t, size, row in quills:
        if kind == "p":
            root = wrist.lerp(hand, t)
            fan = lerp(0.02, math.radians(12 + 66 * t), open_)
            d = Quaternion((0, 0, 1), -fan) @ back
            d = lag @ d
            up = up2
            root = root - up * (0.0035 * t * 10 * lerp(0.4, 0.5, open_)) + Vector((0, 0.010 * (1 - t) * (1 - open_), 0))
        elif kind == "s":
            root = on_arm(t * 0.96)
            fan = lerp(0.0, math.radians(10 - 14 * t), open_)
            d = roll @ (Quaternion((0, 0, 1), -fan) @ back)
            up = up1
            root = root + up * (0.012 * t + 0.016 * (1 - open_) * (0.4 + t))
        else:
            # Coverts run from the fingertip to the shoulder.
            if t < 0.30:
                k = 1 - t / 0.30
                root, up = wrist.lerp(hand, k * 0.95), up2
                d = lag @ (Quaternion((0, 0, 1), -lerp(0.02, math.radians(12 + 58 * k), open_)) @ back)
            else:
                k = (t - 0.30) / 0.70
                root, up = on_arm(k), up1
                d = roll @ (Quaternion((0, 0, 1), -lerp(0, math.radians(10 - 14 * k), open_)) @ back)
            sign = -1 if kind == "u" else 1
            root = root + up * sign * (0.017 + 0.0065 * row) - d.normalized() * 0.024 * row
            d = d + up * sign * 0.05
            if kind == "u":
                up = -up
        q = frame_quat(d, up)
        width = {"p": 0.62, "s": 0.62, "c": size, "u": size}[kind]
        m = Matrix.LocRotScale(root, q, Vector((size, width, width if kind in "cu" else 0.5)))
        place(ob, m, s, frame)
    for ob, a, b, r in ((arm[0], shoulder, elbow, 1), (arm[1], elbow, wrist, 0.8), (arm[2], wrist, hand, 0.45)):
        place(ob, Matrix.LocRotScale(a, frame_quat(b - a, up1), Vector(((b - a).length, r, r))), s, frame)


FLIP = Matrix.Diagonal((1, -1, 1, 1))


def place(ob, m, s, frame):
    if s < 0:
        m = FLIP @ m @ FLIP
    loc, rot, scale = m.decompose()
    if "last" in ob and Quaternion(ob["last"]).dot(rot) < 0:
        rot.negate()
    ob["last"] = rot
    ob.location, ob.rotation_quaternion, ob.scale = loc, rot, scale
    for path in ("location", "rotation_quaternion", "scale"):
        ob.keyframe_insert(path, frame=frame)


def turn(ob, frame, pitch=0, yaw=0, roll=0, loc=None):
    ob.rotation_mode = "QUATERNION"
    ob.rotation_quaternion = Euler((roll, -pitch, yaw), "XYZ").to_quaternion()
    ob.keyframe_insert("rotation_quaternion", frame=frame)
    if loc is not None:
        ob.location = loc
        ob.keyframe_insert("location", frame=frame)


# ---------------------------------------------------------------- the keyboard
KEY_H = 0.95
LEGEND = material("legend", (0.5, 0.5, 0.5, 1), 0.6)[0]


def cap(w, d):
    import bmesh
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1, matrix=Matrix.Diagonal((w, d, KEY_H, 1)))
    upright = [e for e in bm.edges if abs(e.verts[0].co.z - e.verts[1].co.z) > 0.1]
    bmesh.ops.bevel(bm, geom=upright, offset=0.24, segments=8, profile=0.5, affect="EDGES")
    top = [e for e in bm.edges if all(v.co.z > KEY_H / 2 - 1e-4 for v in e.verts)]
    bmesh.ops.bevel(bm, geom=top, offset=0.075, segments=5, profile=0.5, affect="EDGES")
    me = bpy.data.meshes.new("cap"); bm.to_mesh(me); bm.free()
    me.shade_smooth()
    return me


# Rows run along Y (the crow faces +X, away from the space bar, over the letters).
PITCH = 2.35
ROWS = [(1, "ZXCVBNM,./", 1.25), (2, "ASDFGHJKL;'", 0.75), (3, "QWERTYUIOP[]", 0.5), (4, "1234567890-=", 0.0)]
keys = {}


def key(name, x, y, w, d, legend=""):
    mat, bsdf = material("key " + name, KEY, 0.34, Specular_IOR_Level=0.6, Emission_Color=LIT)
    me = cap(w, d); me.materials.append(mat)
    ob = bpy.data.objects.new("key " + name, me); scene.collection.objects.link(ob)
    ob.location = (x, y, -KEY_H / 2)
    keys[name] = (ob, bsdf)
    if legend:
        font = bpy.data.curves.new(name, "FONT"); font.body = legend; font.size = 0.72
        font.align_x = font.align_y = "CENTER"; font.materials.append(LEGEND)
        t = bpy.data.objects.new("legend", font); scene.collection.objects.link(t)
        t.parent = ob; t.location = (0, 0, KEY_H / 2 + 0.002); t.rotation_euler = (0, 0, -math.pi / 2)
    return ob


GAP = 0.17
key("space", 0, 0, PITCH - GAP, PITCH * 5 - GAP)
for i, name in enumerate(("cmd", "opt", "ctl")):
    for s in (1, -1):
        key(f"{name}{s}", 0, s * PITCH * (3.12 + 1.15 * i), PITCH - GAP, PITCH * 1.13 - GAP)
for row, letters, shift in ROWS:
    for i, ch in enumerate(letters):
        key(ch, row * PITCH, (5 - i - shift + 0.25) * PITCH, PITCH - GAP, PITCH - GAP, ch)
for row in range(5, 17):   # the rows go on into the mist
    for i in range(14):
        key(f"r{row}-{i}", row * PITCH, (6.2 - i + (row % 3) * 0.3) * PITCH, PITCH - GAP, PITCH - GAP, "QERTYUIOPSDFGHJKLZXVBNM"[(row * 5 + i) % 23] if row < 12 else "")
floor = material("floor", (0.006, 0.006, 0.006, 1), 0.7)[0]
add("floor", [(-40, -60, -0.62), (90, -60, -0.62), (90, 60, -0.62), (-40, 60, -0.62)], [(0, 1, 2, 3)], floor)

rest = bpy.data.objects.new("palm rest", cap(40, 120)); scene.collection.objects.link(rest)
rest.location = (-21.45, 0, -0.08 - KEY_H / 2)
rest.data.materials.append(material("aluminium", (0.05, 0.05, 0.05, 1), 0.4)[0])

# ---------------------------------------------------------------- light and camera
world = bpy.data.worlds.new("w"); scene.world = world
world.use_nodes = True
wn, wl = world.node_tree.nodes, world.node_tree.links
wn.clear()
path, soft, seen = wn.new("ShaderNodeLightPath"), wn.new("ShaderNodeBackground"), wn.new("ShaderNodeBackground")
soft.inputs[0].default_value, soft.inputs[1].default_value = (1, 1, 1, 1), 0.06
seen.inputs[0].default_value, seen.inputs[1].default_value = PAPER, 1
mix, wout = wn.new("ShaderNodeMixShader"), wn.new("ShaderNodeOutputWorld")
wl.new(path.outputs["Is Camera Ray"], mix.inputs[0]); wl.new(soft.outputs[0], mix.inputs[1])
wl.new(seen.outputs[0], mix.inputs[2]); wl.new(mix.outputs[0], wout.inputs[0])


def sun(rotation, strength, color, angle):
    data = bpy.data.lights.new("sun", "SUN")
    data.energy, data.color, data.angle = strength, color, math.radians(angle)
    ob = bpy.data.objects.new("sun", data); scene.collection.objects.link(ob)
    ob.rotation_euler = [math.radians(a) for a in rotation]


sun((74, 0, -72), 8.0, (1, 1, 1), 2)      # a low moon ahead, so the edges of keys and feathers catch it
sun((50, 0, 128), 1.6, (1, 1, 1), 20)

cam_data = bpy.data.cameras.new("cam")
cam = bpy.data.objects.new("cam", cam_data); scene.collection.objects.link(cam)
cam.rotation_mode = "QUATERNION"
scene.camera = cam
cam_data.dof.use_dof = True
cam_data.sensor_fit = "VERTICAL"
cam_data.sensor_height = 24


# ---------------------------------------------------------------- the performance
def smooth_path(points, t):
    """Catmull-Rom through (time, x, y, z, ...) rows."""
    p = np.array(points, float)
    i = int(np.clip(np.searchsorted(p[:, 0], t) - 1, 0, len(p) - 2))
    a, b, c, d = p[max(i - 1, 0)], p[i], p[i + 1], p[min(i + 2, len(p) - 1)]
    span = c[0] - b[0]
    u = min(max((t - b[0]) / span, 0), 1)
    m1 = (c[1:] - a[1:]) / max(c[0] - a[0], 1e-6) * span
    m2 = (d[1:] - b[1:]) / max(d[0] - b[0], 1e-6) * span
    return (2 * u**3 - 3 * u**2 + 1) * b[1:] + (u**3 - 2 * u**2 + u) * m1 + (-2 * u**3 + 3 * u**2) * c[1:] + (u**3 - u**2) * m2


STAND = 0.505   # height of the trunk above the key when it stands
# frame, x, y, z of the bird
FLIGHT = [(1, 0, 0, STAND), (64, 0, 0, STAND), (72, 0.05, 0, STAND - 0.09), (80, 0.45, 0, 1.0), (92, 1.9, -0.1, 1.9),
          (110, 5.0, 0.5, 2.2), (130, 8.4, 0.9, 1.75), (150, 12.2, 0.1, 2.0), (170, 16.4, -0.6, 2.6), (186, 20.4, -0.2, 2.9), (200, 24.4, 0.0, 3.0)]
# frame, camera offset from the bird (x, y, z), look-at offset (x, y, z), lens
CAMERA = [(1, 0.75, -2.75, 0.62, 0.12, 0, 0.12, 46), (30, 0.25, -3.1, 0.75, 0.12, 0, 0.12, 44),
          (62, -1.0, -4.0, 1.2, 0.10, 0, 0.05, 40), (80, -1.9, -4.6, 1.3, 0.2, 0, 0.0, 36),
          (100, -2.6, -4.4, 1.8, 0.3, 0.0, -0.1, 34), (125, -4.4, -1.6, 2.7, 0.9, 0.0, -0.5, 32),
          (145, -2.4, 3.4, 1.7, 0.6, 0.0, -0.2, 34), (165, 3.2, 3.3, 0.7, 0.2, 0.0, 0.0, 36),
          (182, 5.0, 0.7, -0.35, 0.0, 0.0, 0.0, 38), (194, 2.1, 0.10, -0.12, 0.0, 0.0, 0.0, 38), (200, 0.60, 0.0, -0.02, -0.4, 0.0, 0.0, 38)]


def perform(f):
    x, y, z = smooth_path(FLIGHT, f)
    ahead, behind = smooth_path(FLIGHT, f + 1.5), smooth_path(FLIGHT, max(f - 1.5, 1))
    v = Vector(ahead - behind)
    away = ease(72, 84, f)                        # 0 standing, 1 flying
    push = ease(52, 58, f) * (1 - ease(80, 90, f))  # the space bar goes down under the crow
    press = 0.17 * push
    beats = max(0.0, (f - 74)) * 2 * math.pi / 15.5
    glide = ease(112, 120, f) * (1 - ease(134, 142, f)) + ease(173, 181, f)   # the second one is the dive at the camera
    amp = lerp(0.0, 0.86, ease(72, 78, f)) * (1 - 0.86 * glide)
    flap = amp * math.cos(beats) + 0.13 * away + 0.10 * glide
    down = -math.sin(beats)                       # negative while the wing comes down
    turn(bird, f, pitch=0, yaw=math.atan2(v.y, v.x) * away, roll=-0.30 * v.y * away * 1.6,
         loc=(x, y, z - press * (1 - away) + 0.05 * away * math.sin(beats + 0.6) * (1 - glide)))
    climb = math.atan2(v.z, max(math.hypot(v.x, v.y), 1e-3)) if away > 0 else 0
    breathe = 0.012 * math.sin(f * 0.16)
    crouch = ease(64, 71, f) * (1 - ease(72, 78, f))
    pitch = lerp(math.radians(33) + breathe - 0.35 * crouch, 0.55 * climb + 0.06, away)
    turn(trunk, f, pitch=pitch)

    # The head stays level and looks about in quick, bird-like moves.
    look = -0.75 + 0.55 * ease(9, 13, f) - 0.5 * ease(22, 26, f) + 0.6 * ease(37, 41, f)
    tilt = 0.22 * ease(22, 26, f) * (1 - ease(38, 42, f))
    call = max(math.sin(math.pi * np.clip((f - 43) / 9, 0, 1)), math.sin(math.pi * np.clip((f - 53) / 9, 0, 1))) ** 0.7
    stretch = 0.34 * call
    turn(neck, f, pitch=-pitch * 0.92 + stretch * 0.4 + 0.05 * (1 - away), yaw=look * (1 - away), roll=tilt,
         loc=NECK + Vector((0.055, 0, -0.01)) * call)
    turn(jaw, f, pitch=-0.52 * call)
    for ob, k in tail_feathers:
        fan = lerp(0.055, 0.30 + 0.10 * glide, away) * k
        turn(ob, f, pitch=0.02 - 0.06 * call * (1 - away), yaw=math.pi + fan, roll=0.12 * k)
    turn(tail, f, pitch=lerp(0.40, -0.05, away) + 0.10 * away * math.sin(beats))
    tuck = ease(78, 92, f)
    for hip, shank, foot, s in legs:
        turn(hip, f, pitch=lerp(-pitch - 0.30 * crouch, -1.5, tuck), loc=(-0.02, s * 0.095, lerp(-0.17, -0.10, tuck)))
        turn(shank, f, pitch=lerp(0.35 * crouch, -0.22, tuck))
        turn(foot, f, pitch=lerp(-0.05 * crouch, -0.9, tuck))
    spread = ease(66, 77, f)
    for wing in wings:
        pose_wing(wing, spread - 0.16 * max(0, down) * away * (1 - glide), flap, 0.42 * math.sin(beats) * away * (1 - glide), f)

    ob, _ = keys["space"]
    ob.location.z = -KEY_H / 2 - press; ob.keyframe_insert("location", frame=f)
    light = {"space": push, "C": ease(84, 90, f), "A": ease(95, 101, f), "W": ease(106, 112, f)}
    for name, on in light.items():
        ob, bsdf = keys[name]
        bsdf.inputs["Base Color"].default_value = [lerp(a, b, on) for a, b in zip(KEY, LIT)]
        bsdf.inputs["Emission Strength"].default_value = 0.8 * on; bsdf.inputs["Emission Strength"].keyframe_insert("default_value", frame=f)
        bsdf.inputs["Base Color"].keyframe_insert("default_value", frame=f)
        if name != "space":
            ob.location.z = -KEY_H / 2 - 0.13 * on * (1 - 0.5 * ease(112, 124, f)); ob.keyframe_insert("location", frame=f)

    shot = smooth_path(CAMERA, f)
    centre = Vector((x, y, z))
    offset, aim, lens = Vector(shot[:3]), Vector(shot[3:6]), shot[6]
    if TALL:   # a phone: the crow stays in the middle, lower down, a little further off
        near = ease(170, 194, f)
        offset, aim = offset * lerp(1.28, 1.0, near), Vector((aim.x, 0, lerp(0.36, 0, near)))
    eye = centre + offset
    turn_to = (centre + aim - eye)
    cam.location = eye
    q = turn_to.to_track_quat("-Z", "Y")
    if "last" in cam and Quaternion(cam["last"]).dot(q) < 0:
        q.negate()
    cam["last"] = q
    cam.rotation_quaternion = q
    cam_data.lens = lens
    bpy.context.view_layer.update()
    head = neck.matrix_world @ Vector((0.18, 0, 0.12))
    cam_data.dof.focus_distance = max((head - eye).dot((turn_to).normalized()), 0.3)
    cam_data.dof.aperture_fstop = lerp(0.9, 1.4, away)
    # The words sit on the left (or at the bottom, on a phone), so the crow sits off centre until it dives at us.
    centred = ease(158, 184, f)
    cam_data.shift_x = 0 if TALL else lerp(lerp(-0.23, -0.15, away), 0, centred)
    cam_data.shift_y = -0.1 if TALL else 0
    for path in ("location", "rotation_quaternion"):
        cam.keyframe_insert(path, frame=f)
    for path in ("lens", "shift_x", "shift_y"):
        cam_data.keyframe_insert(path, frame=f)
    cam_data.dof.keyframe_insert("focus_distance", frame=f)
    cam_data.dof.keyframe_insert("aperture_fstop", frame=f)


for f in sorted({g for f in WANTED for g in (f - 1, f, f + 1) if 1 <= g <= FRAMES}):   # neighbours, for motion blur
    perform(f)

# ---------------------------------------------------------------- render
scene.render.engine = "BLENDER_EEVEE"
scene.eevee.taa_render_samples = 48
scene.eevee.use_shadows = True
scene.eevee.use_raytracing = True
scene.render.use_motion_blur = True
scene.render.motion_blur_shutter = 0.45
scene.view_settings.view_transform, scene.view_settings.look = "AgX", "AgX - Medium High Contrast"
scene.render.resolution_x, scene.render.resolution_y = W, H
scene.render.image_settings.file_format = "PNG"
scene.frame_start, scene.frame_end = 1, FRAMES
for f in WANTED:
    scene.frame_set(f)
    print("PICTURE", f - START, flush=True)
    scene.render.filepath = f"{OUT}/flight-{f - START:03d}.png"
    bpy.ops.render.render(write_still=True)
