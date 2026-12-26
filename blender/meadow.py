"""Renders the rolling meadow behind the page: public/world/hill-day*.webp (front hills) and hills-far*.webp (misty hills).

  Blender -b --factory-startup -P blender/meadow.py -- hill-day out.png [percent]

Then cwebp -q 82 -alpha_q 90 out.png. Everything is measured in metres, the camera looks along +y.
"""
import math, sys
import bpy
import numpy as np

name, out, *rest = sys.argv[sys.argv.index("--") + 1:]
percent = int(rest[0]) if rest else 100
tall, far = name.endswith("-tall"), name.startswith("hills-far")
CAM = 7.5
rng = np.random.default_rng(7)

_lattice = np.random.default_rng(3).random((256, 256))


def noise(x, y, size, shift=0.0):
    x, y = np.asarray(x) / size + shift + 90, np.asarray(y) / size + shift * 1.7 + 90
    i, j = np.floor(x).astype(int), np.floor(y).astype(int)
    u, v = x - i, y - j
    u, v = u * u * u * (u * (u * 6 - 15) + 10), v * v * v * (v * (v * 6 - 15) + 10)
    g = lambda a, b: _lattice[a % 256, b % 256]
    return (g(i, j) * (1 - u) + g(i + 1, j) * u) * (1 - v) + (g(i, j + 1) * (1 - u) + g(i + 1, j + 1) * u) * v - 0.5


# centre x, y, reach x, y, height, twist
FRONT = [(-2, 66, 25, 13, 11.6, 0.18), (34, 57, 24, 11, 8.6, -0.34), (-46, 60, 24, 13, 9.4, 0.2),
         (-30, 37, 23, 7.5, 5.6, 0.36), (27, 33, 25, 7, 4.6, -0.36), (-3, 22, 15, 4.5, 1.3, 0.25)]
FAR = [(-150, 330, 90, 40, 34, 0), (20, 420, 120, 50, 36, 0), (190, 350, 90, 40, 38, 0), (-330, 520, 130, 50, 60, 0),
       (330, 560, 150, 50, 66, 0), (-60, 640, 160, 50, 58, 0), (120, 240, 60, 30, 15, 0), (-90, 230, 55, 30, 15, 0)]


def height(x, y):
    parts = []
    for cx, cy, rx, ry, h, twist in FAR if far else FRONT:
        dx, dy = x - cx, y - cy - twist * (x - cx)
        parts.append(h * np.exp(-((dx / rx) ** 2) - (dy / ry) ** 2))
    k = 0.9 if not far else 0.25
    z = np.log(sum(np.exp(k * p) for p in parts)) / k - math.log(len(parts)) / k
    if far:
        return z + noise(x, y, 60) * 9 + noise(x, y, 22, 4) * 2.4
    return z + noise(x, y, 17) * 1.5 + noise(x, y, 8, 5) * 0.3


def mesh(title, verts, faces, mat=None, smooth=True):
    me = bpy.data.meshes.new(title)
    me.from_pydata(np.asarray(verts).tolist(), [], np.asarray(faces).tolist() if not isinstance(faces, list) else faces)
    if smooth:
        me.shade_smooth()
    if mat:
        me.materials.append(mat)
    ob = bpy.data.objects.new(title, me)
    bpy.context.collection.objects.link(ob)
    return ob


HAZE = (0.40, 0.70, 1.0, 1)


def material(title, build, haze):
    mat = bpy.data.materials.new(title)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    new = lambda kind, **kw: _node(nt, kind, kw)
    shader = build(nt, new)
    view = new("ShaderNodeCameraData")
    thick = new("ShaderNodeMapRange", _in={1: haze[0], 2: haze[1], 3: 0.0, 4: haze[2]})
    air, mix, end = new("ShaderNodeEmission", _in={0: HAZE, 1: 1.0}), new("ShaderNodeMixShader"), new("ShaderNodeOutputMaterial")
    nt.links.new(view.outputs["View Distance"], thick.inputs[0])
    nt.links.new(thick.outputs[0], mix.inputs[0])
    nt.links.new(shader.outputs[0], mix.inputs[1])
    nt.links.new(air.outputs[0], mix.inputs[2])
    nt.links.new(mix.outputs[0], end.inputs[0])
    return mat


def _node(nt, kind, kw):
    n = nt.nodes.new(kind)
    for key, value in kw.pop("_in", {}).items():
        n.inputs[key].default_value = value
    for key, value in kw.items():
        setattr(n, key, value)
    return n


def patchy(nt, new, dark, light, size):
    """Two greens that drift into each other over the land."""
    geo = new("ShaderNodeNewGeometry")
    tex = new("ShaderNodeTexNoise", _in={"Scale": size, "Detail": 3.0})
    ramp = new("ShaderNodeMapRange", _in={1: 0.35, 2: 0.65})
    mix = new("ShaderNodeMix", data_type="RGBA")
    mix.inputs[6].default_value, mix.inputs[7].default_value = (*dark, 1), (*light, 1)
    nt.links.new(geo.outputs["Position"], tex.inputs["Vector"])
    nt.links.new(tex.outputs[0], ramp.inputs[0])
    nt.links.new(ramp.outputs[0], mix.inputs[0])
    return mix


def grass(nt, new):
    base = patchy(nt, new, (0.075, 0.27, 0.018), (0.19, 0.39, 0.03), 0.06)
    info, up = new("ShaderNodeObjectInfo"), new("ShaderNodeAttribute", attribute_name="up")
    tip = new("ShaderNodeMix", data_type="RGBA", blend_type="MULTIPLY")
    tip.inputs[0].default_value = 1.0
    ramp = new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].color, ramp.color_ramp.elements[1].color = (0.35, 0.42, 0.3, 1), (1.5, 1.42, 1.2, 1)
    nt.links.new(up.outputs["Fac"], ramp.inputs[0])
    nt.links.new(base.outputs[2], tip.inputs[6])
    nt.links.new(ramp.outputs[0], tip.inputs[7])
    front, through, mix = new("ShaderNodeBsdfPrincipled", _in={"Roughness": 0.55, "Specular IOR Level": 0.25}), new("ShaderNodeBsdfTranslucent"), new("ShaderNodeMixShader", _in={0: 0.42})
    nt.links.new(tip.outputs[2], front.inputs["Base Color"])
    nt.links.new(tip.outputs[2], through.inputs[0])
    nt.links.new(front.outputs[0], mix.inputs[1])
    nt.links.new(through.outputs[0], mix.inputs[2])
    return mix


def soil(nt, new):
    base = patchy(nt, new, (0.035, 0.11, 0.012), (0.07, 0.14, 0.016), 0.06)
    s = new("ShaderNodeBsdfDiffuse")
    nt.links.new(base.outputs[2], s.inputs[0])
    return s


def distant(nt, new):
    base = patchy(nt, new, (0.06, 0.17, 0.025), (0.14, 0.25, 0.035), 0.02)
    s, bump, tex, geo = new("ShaderNodeBsdfDiffuse"), new("ShaderNodeBump", _in={"Strength": 0.7, "Distance": 1.2}), new("ShaderNodeTexNoise", _in={"Scale": 0.7, "Detail": 6.0}), new("ShaderNodeNewGeometry")
    nt.links.new(geo.outputs["Position"], tex.inputs["Vector"])
    nt.links.new(tex.outputs[0], bump.inputs["Height"])
    nt.links.new(bump.outputs[0], s.inputs["Normal"])
    nt.links.new(base.outputs[2], s.inputs[0])
    return s


def petals(colour):
    def build(nt, new):
        a, b, mix = new("ShaderNodeBsdfDiffuse", _in={0: (*colour, 1)}), new("ShaderNodeBsdfTranslucent", _in={0: (*colour, 1)}), new("ShaderNodeMixShader", _in={0: 0.4})
        nt.links.new(a.outputs[0], mix.inputs[1])
        nt.links.new(b.outputs[0], mix.inputs[2])
        return mix
    return build


bpy.ops.object.select_all(action="SELECT")
bpy.ops.object.delete()
NEAR_HAZE, FAR_HAZE = (45, 130, 0.12), (180, 640, 0.86)

# ---- The land
if far:
    xs, ys = np.linspace(-520, 520, 700), np.linspace(50, 700, 520)
else:
    xs, ys = np.linspace(-72, 72, 720), np.linspace(11, 92, 420)
gx, gy = np.meshgrid(xs, ys, indexing="ij")
gz = height(gx, gy)
n, m = gx.shape
ids = np.arange(n * m).reshape(n, m)
quads = np.stack([ids[:-1, :-1], ids[1:, :-1], ids[1:, 1:], ids[:-1, 1:]], -1).reshape(-1, 4)
mesh("land", np.stack([gx, gy, gz], -1).reshape(-1, 3), quads, material("soil", distant if far else soil, FAR_HAZE if far else NEAR_HAZE))


def plant(title, child, x, y, size, lift=0.0):
    """One instance of child per point: small squares lying on the land, which Blender swaps for the child."""
    e = 0.4
    normal = np.stack([height(x - e, y) - height(x + e, y), height(x, y - e) - height(x, y + e), np.full_like(x, 2 * e)], -1)
    normal /= np.linalg.norm(normal, axis=1, keepdims=True)
    yaw = rng.random(len(x)) * 2 * math.pi
    a = np.stack([np.cos(yaw), np.sin(yaw), np.zeros_like(yaw)], -1)
    a -= normal * (a * normal).sum(1, keepdims=True)
    a /= np.linalg.norm(a, axis=1, keepdims=True)
    b = np.cross(normal, a)
    c = np.stack([x, y, height(x, y) + lift], -1)
    half = (np.asarray(size) / 2 / normal[:, 2] ** 0.8)[:, None]  # the same step covers more land on a slope
    corners = np.stack([c - half * (a + b), c + half * (a - b), c + half * (a + b), c - half * (a - b)], 1).reshape(-1, 3)
    host = mesh(title, corners, np.arange(len(corners)).reshape(-1, 4), smooth=False)
    host.instance_type, host.use_instance_faces_scale, host.instance_faces_scale = "FACES", True, 1.0
    host.show_instancer_for_render = False
    child.parent = host


def tuft(count, mat, tallness, seed):
    """A one metre square of blades. Each blade is a bent strip of three quads."""
    r = np.random.default_rng(seed)
    root = np.c_[r.random((count, 2)) - 0.5, np.zeros(count)]
    yaw, lean = r.random(count) * 2 * math.pi, 0.25 + 0.75 * r.random(count) ** 1.4
    tall_ = tallness * (0.55 + 0.75 * r.random(count) ** 1.6)
    width = 0.0065 * (0.7 + 0.6 * r.random(count))
    way, side = np.c_[np.cos(yaw), np.sin(yaw), 0 * yaw], np.c_[-np.sin(yaw), np.cos(yaw), 0 * yaw]
    way = way * 0.7 + np.array([0.55, 0.1, 0])  # one breeze for all
    rows, ups = [], []
    for t in (0, 0.38, 0.72, 1):
        spine = root + way * (tall_ * lean * t**1.8)[:, None]
        spine[:, 2] += tall_ * (t - 0.28 * lean * t**2)
        w = (width * (1 - t**2.2))[:, None]
        rows += [spine - side * w, spine + side * w]
        ups += [np.full(count, t)] * 2
    verts, up = np.stack(rows, 1).reshape(-1, 3), np.stack(ups, 1).reshape(-1)
    base = (np.arange(count) * 8)[:, None, None]
    faces = (base + np.array([[0, 1, 3, 2], [2, 3, 5, 4], [4, 5, 7, 6]])).reshape(-1, 4)
    ob = mesh(f"tuft{seed}", verts, faces, mat)
    ob.data.attributes.new("up", "FLOAT", "POINT").data.foreach_set("value", up.astype(np.float32))
    return ob


if not far:
    green = material("grass", grass, NEAR_HAZE)
    # ---- Grass: half metre patches on a shaken grid, only where the camera looks
    step = 0.5
    px, py = np.meshgrid(np.arange(-70, 70, step), np.arange(13, 84, step), indexing="ij")
    px, py = (np.concatenate([p.ravel(), p.ravel() + step / 2]) for p in (px, py))
    px, py = (p + (rng.random(p.size) - 0.5) * step for p in (px, py))
    seen = np.abs(px) < py * 0.62 + 5
    px, py = px[seen], py[seen]
    lush = 1 + 0.35 * noise(px, py, 9, 2) + 0.12 * noise(px, py, 2, 3)
    kind = rng.integers(0, 6, len(px))
    for k in range(6):
        pick = kind == k
        plant(f"meadow{k}", tuft(1300, green, 0.18, k), px[pick], py[pick], step * 1.5 * lush[pick])
    # ---- Flowers: a few drifts of very small ones
    for f, (colour, count, seed) in enumerate([((0.95, 0.93, 0.88), 900, 1), ((1.0, 0.7, 0.02), 500, 6)]):
        fx, fy = rng.uniform(-60, 60, count * 5), 14 + 60 * rng.random(count * 5) ** 1.5
        keep = (noise(fx, fy, 9, seed) + 0.6 * noise(fx, fy, 2.5, seed + 2) + rng.random(len(fx)) * 0.35 > 0.36) & (np.abs(fx) < fy * 0.6 + 3)
        fx, fy = fx[keep][:count], fy[keep][:count]
        verts, faces = [], []
        for p in range(6):
            a0, a1, am = (math.tau * (p + q) / 6 for q in (-0.42, 0.42, 0))
            b = len(verts)
            verts += [(0, 0, 0), (0.75 * math.cos(a0), 0.75 * math.sin(a0), 0.22), (math.cos(am), math.sin(am), 0.3), (0.75 * math.cos(a1), 0.75 * math.sin(a1), 0.22)]
            faces.append((b, b + 1, b + 2, b + 3))
        plant(f"flowers{f}", mesh(f"flower{f}", np.array(verts) * 0.5, faces, material(f"petal{f}", petals(colour), NEAR_HAZE)),
              fx, fy, 0.075 * (0.7 + 0.8 * rng.random(len(fx))), 0.2)

# ---- Light: a low warm sun from the back left, a blue sky filling the shade
sun = bpy.data.objects.new("sun", bpy.data.lights.new("sun", "SUN"))
sun.data.energy, sun.data.angle, sun.data.color = 7.0, math.radians(6), (1.0, 0.92, 0.76)
sun.rotation_euler = (math.radians(60), 0, math.radians(-62))
bpy.context.collection.objects.link(sun)
world = bpy.data.worlds.new("sky")
bpy.context.scene.world = world
world.use_nodes = True
world.node_tree.nodes["Background"].inputs[0].default_value = (0.42, 0.66, 1.0, 1)
world.node_tree.nodes["Background"].inputs[1].default_value = 0.85

cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam"))
bpy.context.collection.objects.link(cam)
cam.location, cam.rotation_euler = (0, 0, CAM), (math.radians(90), 0, 0)
cam.data.sensor_fit, cam.data.lens, cam.data.clip_end = "HORIZONTAL", 62 if tall else 35, 2000
scene = bpy.context.scene
scene.camera = cam
r, c = scene.render, scene.cycles
r.resolution_x, r.resolution_y = {"hill-day": (2880, 1320), "hill-day-tall": (1290, 1320), "hills-far": (2400, 760), "hills-far-tall": (1290, 760)}[name]
cam.data.shift_y = {"hill-day": -0.118, "hill-day-tall": -0.33, "hills-far": 0.02, "hills-far-tall": 0.05}[name]
r.resolution_percentage = percent
r.engine, c.device = "CYCLES", "CPU"
c.samples, c.use_adaptive_sampling, c.adaptive_threshold = 48, True, 0.04
c.use_denoising, c.denoiser, c.denoising_prefilter = True, "OPENIMAGEDENOISE", "ACCURATE"
c.max_bounces, c.diffuse_bounces, c.transmission_bounces = 4, 2, 3
r.film_transparent, r.filepath = True, out
r.image_settings.file_format, r.image_settings.color_mode = "PNG", "RGBA"
scene.view_settings.view_transform = "AgX"
scene.view_settings.look = "AgX - Medium High Contrast"
scene.view_settings.exposure = 0.95
bpy.ops.render.render(write_still=True)
