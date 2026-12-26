"""Builds the Caw crow from the logo outline and writes public/world/crow.glb.

Blender -b --factory-startup -P blender/crow3d.py
"""
import bpy, math, re, sys
import numpy as np
import openvdb
from pathlib import Path
from mathutils import Matrix, Vector

OUT = Path(__file__).resolve().parent.parent / "public/world/crow.glb"
S = 1 / 795  # logo units to world units
HIP, NECK, HINGE, SHOULDER = (655, 622), (400, 470), (665, 300), (430, 535)
HIP_Z = 98
LEG = 167
FOOT_R = 11.5
STAND = dict(pitch=-26, leg=-8)  # same numbers as the 'stand' pose in src/crow.js

# Measured on the official logo, drawn at 980 x 913. BODY is the bird without its beak.
BODY = (
    "M579 209C492 167 400.6 172.3 334 215.7C272.9 255.6 241.6 314.3 232.5 406.7C227.5 457.6 206 488.8 152.5 522.4"
    "C86.2 564.1 62.6 587 45.4 626.1C22.6 677.7 13.9 780.8 27.5 835.5C35.5 867.6 69 887.8 121 891.9L208.5 892"
    "C348.4 890.3 365.2 887.8 454 856.6C544.4 824.9 594.7 800.5 637 767.7C692 722 717 678 732 625"
    "C740 591.4 739.7 543 731.4 499.5C726 471.4 716.5 438 705.6 408.6C684 338 648 246 579 209Z"
)
# Two edges of each beak half, root to tip
BEAK_TOP = ((579, 209), (804, 22)), ((721, 257), (827, 39))
BEAK_BOTTOM = ((721, 257), (946, 236)), ((700, 393), (956, 261))
BEAK_TIP = 13
EYE = "M413 309L541 291C530 333 494 358 456 350C436 345 420 330 413 309Z"
EYE_SHUT = "M413 314C436 352 514 346 541 300"
WING_LINE = (
    "M264 612C236 652 210 700 210 724C210 772 290 766 345 722C370 702 390 680 404 664"
    "C400 690 404 718 430 717C470 708 535 650 560 600C580 562 591 525 591 500"
)
WING = WING_LINE + "C540 440 330 500 264 612Z"


def path(d, step=6):
    """Absolute M L Q C Z path to evenly spaced points."""
    pts, cur = [], None
    for cmd, args in re.findall(r"([MLQCZ])([^MLQCZ]*)", d):
        p = np.array(args.split(), float).reshape(-1, 2)
        if cmd == "M":
            pts, cur = [p[0]], p[0]
            continue
        ctrl = np.vstack([cur, p if cmd != "Z" else pts[:1]])
        n, t = len(ctrl) - 1, np.linspace(0, 1, 60)[1:, None]
        pts += list(sum(math.comb(n, i) * t**i * (1 - t) ** (n - i) * c for i, c in enumerate(ctrl)))
        cur = ctrl[-1]
    pts = np.array(pts)
    run = np.r_[0, np.cumsum(np.hypot(*np.diff(pts, axis=0).T))]
    at = np.linspace(0, run[-1], max(int(run[-1] / step), 2))
    return np.c_[np.interp(at, run, pts[:, 0]), np.interp(at, run, pts[:, 1])]


def signed(o, gx, gy):
    """Distance to the closed outline, positive inside."""
    gx, gy = np.asarray(gx, float), np.asarray(gy, float)
    best, inside = np.full(gx.shape, np.inf), np.zeros(gx.shape, bool)
    for (x0, y0), (x1, y1) in zip(o, np.roll(o, -1, 0)):
        dx, dy = x1 - x0, y1 - y0
        if dx == dy == 0:
            continue
        t = np.clip(((gx - x0) * dx + (gy - y0) * dy) / (dx * dx + dy * dy), 0, 1)
        best = np.minimum(best, np.hypot(gx - x0 - t * dx, gy - y0 - t * dy))
        if dy:
            inside ^= ((y0 > gy) != (y1 > gy)) & (gx < dx * (gy - y0) / dy + x0)
    return np.where(inside, best, -best)


def relax(p, quads, rounds):
    """Taubin smoothing: takes out bumps and keeps the volume."""
    e = np.vstack([quads[:, [i, (i + 1) % 4]] for i in range(4)])
    e = np.vstack([e, e[:, ::-1]])
    cnt = np.bincount(e[:, 0], minlength=len(p))[:, None]
    for k in range(rounds * 2):
        avg = np.zeros_like(p)
        np.add.at(avg, e[:, 0], p[e[:, 1]])
        p = p + (avg / cnt - p) * (0.6 if k % 2 == 0 else -0.62)
    return p


def soften(pts, closed=False, rounds=5):
    """Rounds the corners of a line a little, like thick icing."""
    for _ in range(rounds):
        q = (np.roll(pts, 1, 0) + 2 * pts + np.roll(pts, -1, 0)) / 4
        if not closed:
            q[[0, -1]] = pts[[0, -1]]
        pts = q
    return pts


class Balloon:
    """Poisson inflation: a circle becomes an exact sphere, any outline a soft balloon.
    Calling it gives the squared half thickness at (x, y), negative outside."""

    def __init__(self, d, cell):
        o, pad = path(d), 6 * cell
        self.cell, self.lo = cell, o.min(0) - pad
        n = np.ceil((o.max(0) + pad - self.lo) / cell).astype(int) + 1
        gx, gy = np.meshgrid(*(self.lo[i] + np.arange(n[i]) * cell for i in (0, 1)), indexing="ij")
        dist = signed(o, gx, gy)
        h, mask = np.zeros(gx.shape), dist > 0
        for _ in range(12000):
            h[1:-1, 1:-1] = (h[2:, 1:-1] + h[:-2, 1:-1] + h[1:-1, 2:] + h[1:-1, :-2]) / 4 + cell**2
            h[~mask] = 0
        rim = mask & (dist < 3 * cell) & (dist > cell)
        self.h = np.where(mask, h, dist * np.median(h[rim] / dist[rim]))

    def __call__(self, x, y):
        i = (np.asarray(x) - self.lo[0]) / self.cell, (np.asarray(y) - self.lo[1]) / self.cell
        a, b = (np.clip(v.astype(int), 0, m - 2) for v, m in zip(i, self.h.shape))
        u, v = np.clip(i[0] - a, 0, 1), np.clip(i[1] - b, 0, 1)
        h = self.h
        return (h[a, b] * (1 - u) + h[a + 1, b] * u) * (1 - v) + (h[a, b + 1] * (1 - u) + h[a + 1, b + 1] * u) * v

    def solid(self, cell, width=1.0, smooth=6):
        """Logo-space points (x, y, toward viewer) and quads."""
        size = (np.array(self.h.shape) - 1) * self.cell
        n = (size / cell).astype(int)
        m = int(math.sqrt(self.h.max()) * width / cell) + 3
        gx, gy = np.meshgrid(self.lo[0] + np.arange(n[0]) * cell, self.lo[1] + np.arange(n[1]) * cell, indexing="ij")
        z = np.arange(-m, m + 1) * cell / width
        f = (z**2 - self(gx, gy)[..., None]).astype(np.float32)
        grid = openvdb.FloatGrid(float(f.max()))
        grid.copyFromArray(f)
        p, q = grid.convertToQuads(0.0)
        p = p.astype(float) * cell + [*self.lo, -m * cell]
        return relax(p, q, smooth), q


def world(p):
    p = np.asarray(p, float).reshape(-1, 3)
    return np.c_[p[:, 0] - HIP[0], -p[:, 2], HIP[1] - p[:, 1]] * S


def pivot(xy, z=0):
    return Vector(world([*xy, z])[0])


def add(name, parts, at, mat):
    """parts: list of (logo points, faces) merged in one object whose origin is `at`."""
    verts, faces, n = [], [], 0
    for p, q in parts:
        verts.append(world(p) - np.array(at))
        faces += [[i + n for i in f] for f in q]
        n += len(p)
    me = bpy.data.meshes.new(name)
    me.from_pydata(np.vstack(verts).tolist(), [], faces)
    me.materials.append(mat)
    ob = bpy.data.objects.new(name, me)
    bpy.context.collection.objects.link(ob)
    bpy.context.view_layer.objects.active = ob
    ob.select_set(True)
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.mesh.normals_make_consistent()
    bpy.ops.object.mode_set(mode="OBJECT")
    ob.select_set(False)
    me.shade_smooth()
    ob.location = at
    return ob


def tube(pts, r, closed=False, sides=11):
    """Round-ended tube through logo-space points, r is one radius or one per point."""
    pts = np.asarray(pts, float)
    radii = np.zeros(len(pts)) + r
    tan = np.roll(pts, -1, 0) - np.roll(pts, 1, 0) if closed else np.gradient(pts, axis=0)
    tan /= np.linalg.norm(tan, axis=1)[:, None]
    if not closed:
        a = np.radians([82, 62, 42, 21])
        cap = lambda p, t, r: p + t * np.sin(a)[:, None] * r
        pts = np.vstack([cap(pts[0], -tan[0], radii[0]), pts, cap(pts[-1], tan[-1], radii[-1])[::-1]])
        tan = np.vstack([[tan[0]] * 4, tan, [tan[-1]] * 4])
        radii = np.r_[np.cos(a) * radii[0], radii, np.cos(a)[::-1] * radii[-1]]
    ref = np.array([0.13, 0.21, 0.97])
    n1 = np.cross(tan, ref)
    n1 /= np.linalg.norm(n1, axis=1)[:, None]
    n2 = np.cross(tan, n1)
    ang = np.arange(sides) * 2 * math.pi / sides
    v = (pts[:, None] + radii[:, None, None] * (np.cos(ang)[None, :, None] * n1[:, None] + np.sin(ang)[None, :, None] * n2[:, None])).reshape(-1, 3)
    m, faces = len(pts), []
    for i in range(m if closed else m - 1):
        for j in range(sides):
            k, l = (i + 1) % m * sides, (j + 1) % sides
            faces.append([i * sides + j, i * sides + l, k + l, k + j])
    if not closed:
        faces += [list(range(sides)), list(range((m - 1) * sides, m * sides))]
    return v, faces


def mirror(part):
    return part[0] * [1, 1, -1], part[1]


bpy.ops.wm.read_factory_settings(use_empty=True)


def material(name, rgb, rough):
    m = bpy.data.materials.new(name)
    bsdf = m.node_tree.nodes["Principled BSDF"]
    bsdf.inputs["Base Color"].default_value = (*(((c / 255 + 0.055) / 1.055) ** 2.4 for c in rgb), 1)
    bsdf.inputs["Roughness"].default_value = rough
    return m


ink, yolk = material("ink", (0x22, 0x25, 0x2A), 0.4), material("yolk", (0xFF, 0xD6, 0x28), 0.45)

# Body and head are one skin on two bones, so the neck can never show a seam.
BODY_W = 0.92
blob = Balloon(BODY, 5)
bp, bq = blob.solid(10, BODY_W, smooth=16)
arm = bpy.data.objects.new("crow", bpy.data.armatures.new("crow"))
bpy.context.collection.objects.link(arm)
bpy.context.view_layer.objects.active = arm
bpy.ops.object.mode_set(mode="EDIT")
for name, at, parent in (("body", HIP, None), ("head", NECK, "body")):
    b = arm.data.edit_bones.new(name)
    b.head = pivot(at)
    b.tail = b.head + Vector((0, 0, 0.1))  # straight up, which gives glTF joints without rotation
    b.parent = arm.data.edit_bones.get(parent) if parent else None
bpy.ops.object.mode_set(mode="OBJECT")
skin = add("skin", [(bp, bq)], Vector(), ink)
bpy.context.view_layer.objects.active = skin
skin.select_set(True)
bpy.ops.object.quadriflow_remesh(target_faces=6100, seed=1)
skin.select_set(False)
bpy.context.object.data.shade_smooth()
bp = relax(np.array([v.co for v in skin.data.vertices]), np.array([f.vertices for f in skin.data.polygons]), 12)
skin.data.vertices.foreach_set("co", bp.ravel())
bp /= S  # back to logo space for the weights
bp = np.c_[bp[:, 0] + HIP[0], HIP[1] - bp[:, 2]]
up = np.array([0.19, -0.982])
t = np.clip(((bp[:, :2] - [440, 330]) @ up + 265) / 200, 0, 1)
t = t * t * (3 - 2 * t)
for name, w in (("body", 1 - t), ("head", t)):
    g = skin.vertex_groups.new(name=name)
    for i, x in enumerate(w):
        g.add([i], float(x), "REPLACE")
skin.parent = arm
skin.modifiers.new("arm", "ARMATURE").object = arm


def attach(ob, bone=None, parent=None):
    ob.parent = parent or arm
    m = ob.matrix_world.copy()
    if bone:
        ob.parent_type, ob.parent_bone = "BONE", bone
        ob.matrix_parent_inverse = (arm.matrix_world @ arm.data.bones[bone].matrix_local @ Matrix.Translation((0, 0.1, 0))).inverted()
    return ob


# Beak: two cones with exactly the angles of the logo
for name, edges in (("beakTop", BEAK_TOP), ("beakBottom", BEAK_BOTTOM)):
    (a, a2), (b, b2) = np.array(edges, float)
    u, v = (a2 - a) / np.linalg.norm(a2 - a), (b2 - b) / np.linalg.norm(b2 - b)
    apex = a + u * np.linalg.solve(np.c_[u, -v], b - a)[0]
    axis = (u + v) / np.linalg.norm(u + v)
    half = math.acos(u @ axis)
    root = max((apex - a) @ axis, (apex - b) @ axis) + 25
    along = np.linspace(root, BEAK_TIP / math.sin(half), 12)
    cone = tube(np.c_[apex - along[:, None] * axis, np.zeros(12)], along * math.tan(half), sides=32)
    attach(add(name, [cone], pivot(HINGE), ink), "head")

# Eyes, turned a little to the front so both show from a three-quarter view
EYE_TURN = math.radians(20)


def on_head(d, r, closed, off=0):
    c, s = math.cos(EYE_TURN), math.sin(EYE_TURN)
    out = []
    for x, y in soften(path(d, 4)[: -1 if closed else None], closed, 34):
        u = x - 450
        zs = np.arange(300, 0, -0.5)  # march toward the head along the turned view direction
        px, pz = 450 + u * c + zs * s, zs * c - u * s
        i = np.argmax(blob(px, np.full_like(px, y)) * BODY_W**2 >= np.maximum(pz - off, 0) ** 2)
        out.append([px[i], y, pz[i]])
    return tube(out, r, closed, 14)  # smooth enough for the opening close-up


for name, d, closed in (("eyeOpen", EYE, True), ("eyeShut", EYE_SHUT, False)):
    e = on_head(d, 9, closed, 4)
    attach(add(name, [e, mirror(e)], pivot((450, 325)), yolk), "head")

# Wings: a thin pillow bent over the body, the yellow line on top
THICK, EDGE, GROW = 20, 34, 25
wing_path, mid = path(WING, 5), np.array([400, 600])
gx, gy = (g.ravel() for g in np.meshgrid(np.arange(180, 625, 8.0), np.arange(480, 790, 8.0)))
keep = signed(wing_path, gx, gy) > -GROW
gx, gy = gx[keep], gy[keep]
terms = lambda x, y: np.stack([((x - 400) / 200) ** i * ((y - 600) / 200) ** j for i in range(6) for j in range(6 - i)], -1)
fit = np.linalg.lstsq(terms(gx, gy), np.sqrt(np.maximum(blob(gx, gy), 1600)) * BODY_W + 5, rcond=None)[0]
surface = lambda x, y: terms(x, y) @ fit  # polynomial of the body side, free of grid noise
SPOKES = 84
ang = np.arange(SPOKES) * 2 * math.pi / SPOKES
reach = np.arange(1, 330, 0.2)
spokes = mid + reach[:, None, None] * np.c_[np.cos(ang), np.sin(ang)]
rim_at = np.argmax(signed(wing_path, spokes[..., 0], spokes[..., 1]) < -GROW, axis=0)
rim_pts = spokes[rim_at, np.arange(SPOKES)]
wp, wq = [], []
for side in (1, -1):
    for k in (1, 0.985, 0.95, 0.89, 0.8, 0.6, 0.35, 0.1)[0 if side > 0 else 1:]:
        ring = mid + (rim_pts - mid) * k
        depth = np.clip(signed(rim_pts, *ring.T) / EDGE, 0, 1) if k < 1 else np.zeros(SPOKES)
        wp.append(np.c_[ring, surface(*ring.T) + side * THICK * np.sqrt(1 - (1 - depth) ** 2)])
for chain in ([7, 6, 5, 4, 3, 2, 1, 0], [0, 8, 9, 10, 11, 12, 13, 14]):
    for a, b in zip(chain, chain[1:]):
        wq += [[a * SPOKES + i, a * SPOKES + (i + 1) % SPOKES, b * SPOKES + (i + 1) % SPOKES, b * SPOKES + i] for i in range(SPOKES)]
for ring, side in ((7, 1), (14, -1)):  # a fan to a middle point, a flat cap would show in the gloss
    wq += [[ring * SPOKES + i, ring * SPOKES + (i + 1) % SPOKES, 15 * SPOKES + (side < 0)] for i in range(SPOKES)]
    wp.append([[*mid, surface(*mid.astype(float)) + side * THICK]])
wp = np.vstack(wp)
line = soften(path(WING_LINE, 13))
lt = tube(np.c_[line, surface(line[:, 0], line[:, 1]) + THICK - 2], 15)

at = pivot(SHOULDER, float(surface(*map(np.float64, SHOULDER))))
wing, wing_line = add("wingR", [(wp, wq)], at, ink), add("wingRLine", [lt], at, yolk)
attach(wing, "body")
wing_line.parent, wing_line.location = wing, (0, 0, 0)

# Legs hang straight down from the hip, the foot is its own node at the ankle
leg = add("legR", [tube([[*HIP, HIP_Z], [HIP[0], HIP[1] + LEG, HIP_Z]], FOOT_R)], pivot(HIP, HIP_Z), ink)
ankle = np.array([HIP[0], HIP[1] + LEG, HIP_Z])
toes = [tube([ankle, ankle + np.array([math.cos(a), 0, math.sin(a)]) * 78], FOOT_R) for a in np.radians([-40, 0, 40])]
foot = add("footR", toes, pivot(ankle[:2], HIP_Z), ink)
attach(leg)
foot.parent, foot.location = leg, (0, 0, -LEG * S)
leg.rotation_euler.y = -math.radians(STAND["leg"])
foot.rotation_euler.y = math.radians(STAND["leg"])


def twin(ob, name, parent=None):
    """Left copy that shares the mesh, so it costs no bytes."""
    c = ob.copy()
    c.name = name
    bpy.context.collection.objects.link(c)
    if parent:
        c.parent = parent
    else:
        c.location.y *= -1
    return c


left = twin(wing, "wingL")
left.scale.y = -1
twin(wing_line, "wingLLine", left)
twin(foot, "footL", twin(leg, "legL"))

# Leave the file standing on the ground, so it is also usable without src/crow.js
arm.location.z = (LEG * math.cos(math.radians(STAND["leg"])) + FOOT_R) * S
pose = arm.pose.bones["body"]
pose.rotation_mode = "XYZ"
pose.rotation_euler.z = math.radians(STAND["pitch"])

tris = sum(len(p.vertices) - 2 for o in bpy.data.objects if o.type == "MESH" for p in o.data.polygons)
OUT.parent.mkdir(parents=True, exist_ok=True)
bpy.ops.export_scene.gltf(filepath=str(OUT), export_format="GLB", export_texcoords=False, export_normals=False, export_animations=False,
                          export_current_frame=True, export_rest_position_armature=False)
size = OUT.stat().st_size
print(f"crow.glb: {tris} triangles, {size / 1000:.0f} KB")
assert tris < 45000 and size < 500_000
