"""The black and white scroll film before the landing page, as numbered pictures.

blender -b --factory-startup -P blender/film.py -- <shot> <out folder> <width, or widthxheight> <samples> <frame, first-last or first-last:step> [frames in the shot]
Shots: machines, terminal, mouse, windows, fire, typewriter, office, screens, city, hourglass, laptop, monolith. Needs the scans of blender/scans.py. The only colour is the eye of the crow.
"""
import bpy, math, random, sys, time
from math import sin, cos, pi, radians as rad
from pathlib import Path
from mathutils import Vector, noise

ROOT = Path(__file__).resolve().parent.parent
shot, out, width, samples, which = sys.argv[sys.argv.index("--") + 1:][:5]
width, height = (list(map(int, width.split("x"))) + [int(width.split("x")[0]) * 9 // 16])[:2]
TOTAL = int((sys.argv[sys.argv.index("--") + 6:] or [48])[0])
random.seed(7)
bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
D = bpy.data


# ---- Small tools
def mat(name, grey=0.5, rough=0.5, metal=0.0, bump=0.0, scale=8.0, glow=0.0, coat=0.0, dirt=0.0, color=None):
    m = D.materials.new(name)
    m.use_nodes = True
    n, link = m.node_tree.nodes, m.node_tree.links.new
    b = n["Principled BSDF"]
    c = (*(color or (grey,) * 3), 1)
    b.inputs["Base Color"].default_value = c
    b.inputs["Roughness"].default_value = rough
    b.inputs["Metallic"].default_value = metal
    b.inputs["Coat Weight"].default_value = coat
    if glow:
        b.inputs["Emission Color"].default_value = c
        b.inputs["Emission Strength"].default_value = glow
    if bump or dirt:
        at, tex = n.new("ShaderNodeTexCoord"), n.new("ShaderNodeTexNoise")
        tex.inputs["Scale"].default_value, tex.inputs["Detail"].default_value, tex.inputs["Roughness"].default_value = scale, 12, 0.62
        link(at.outputs["Object"], tex.inputs["Vector"])
        if bump:
            k = n.new("ShaderNodeBump")
            k.inputs["Strength"].default_value, k.inputs["Distance"].default_value = min(bump, 1), 0.05 * max(bump, 1)
            link(tex.outputs["Fac"], k.inputs["Height"])
            link(k.outputs["Normal"], b.inputs["Normal"])
        if dirt:
            ramp = n.new("ShaderNodeValToRGB")
            ramp.color_ramp.elements[0].position, ramp.color_ramp.elements[1].position = 0.35, 0.68
            ramp.color_ramp.elements[0].color = (*(grey * (1 - dirt),) * 3, 1)
            ramp.color_ramp.elements[1].color = (*(min(1, grey * (1 + dirt)),) * 3, 1)
            link(tex.outputs["Fac"], ramp.inputs["Fac"])
            link(ramp.outputs["Color"], b.inputs["Base Color"])
    return m


def put(o, m=None, at=None, turn=None, size=None, smooth=False, bevel=0.0):
    if m: o.data.materials.append(m)
    if at: o.location = at
    if turn: o.rotation_euler = turn
    if size: o.scale = size
    if bevel:
        k = o.modifiers.new("bevel", "BEVEL")
        k.width, k.segments, k.limit_method = bevel, 4, "ANGLE"
    if smooth or bevel:
        for p in o.data.polygons: p.use_smooth = True
    return o


def new():
    return bpy.context.object


def box(m, at, size, bevel=0.0, turn=None):
    bpy.ops.mesh.primitive_cube_add(size=1)
    o = new(); o.scale = size
    bpy.ops.object.transform_apply(location=False, rotation=False)
    return put(o, m, at, turn, bevel=bevel)


def tube(m, at, r, h, turn=None, sides=48, bevel=0.0):
    bpy.ops.mesh.primitive_cylinder_add(vertices=sides, radius=r, depth=h)
    return put(new(), m, at, turn, smooth=not bevel, bevel=bevel)


def rod(m, a, b, r, sides=12):
    a, b = Vector(a), Vector(b)
    o = tube(m, (a + b) / 2, r, (b - a).length, sides=sides)
    o.rotation_euler = (b - a).to_track_quat("Z", "Y").to_euler()
    return o


def branch(m, points, start, end):
    """A crooked, tapering stick through the points."""
    c = D.curves.new("branch", "CURVE"); c.dimensions, c.bevel_depth, c.bevel_resolution, c.use_fill_caps = "3D", 1, 5, True
    pts = [Vector(a).lerp(Vector(b), i / 9) for a, b in zip(points, points[1:]) for i in range(9)] + [Vector(points[-1])]
    line = c.splines.new("POLY"); line.points.add(len(pts) - 1)
    for i, p in enumerate(pts):
        p = p + noise.noise_vector(p * 3.1) * start * 0.55
        line.points[i].co = (*p, 1); line.points[i].radius = mix(start, end, i / (len(pts) - 1)) * (1 + 0.3 * noise.noise(p * 9))
    o = D.objects.new("branch", c); scene.collection.objects.link(o); c.materials.append(m)
    return o


def spin(m, profile, sides=96):
    """A solid of revolution from (radius, height) points."""
    verts = [(r * cos(2 * pi * i / sides), r * sin(2 * pi * i / sides), z) for r, z in profile for i in range(sides)]
    faces = [(j * sides + i, j * sides + (i + 1) % sides, (j + 1) * sides + (i + 1) % sides, (j + 1) * sides + i) for j in range(len(profile) - 1) for i in range(sides)]
    me = D.meshes.new("spin"); me.from_pydata(verts, [], faces)
    o = D.objects.new("spin", me); scene.collection.objects.link(o)
    return put(o, m, smooth=True)


def sliced(m, slices, sides=28):
    """A closed body through oval slices (x, y, z, half width, half depth)."""
    v = [(x + w * cos(2 * pi * i / sides), y + d * sin(2 * pi * i / sides), z) for x, y, z, w, d in slices for i in range(sides)]; n = len(slices)
    f = [(j * sides + i, j * sides + (i + 1) % sides, (j + 1) * sides + (i + 1) % sides, (j + 1) * sides + i) for j in range(n - 1) for i in range(sides)] + [tuple(reversed(range(sides))), tuple(range((n - 1) * sides, n * sides))]
    me = D.meshes.new("body"); me.from_pydata(v, [], f); o = D.objects.new("body", me); scene.collection.objects.link(o)
    return put(o, m)


def grown(parts, voxel, turns=5):
    """Parts that touch become one soft body."""
    for o in D.objects: o.select_set(o in parts)
    bpy.context.view_layer.objects.active = parts[0]; bpy.ops.object.join(); o = new()
    k = o.modifiers.new("one", "REMESH"); k.mode, k.voxel_size = "VOXEL", voxel; k = o.modifiers.new("soft", "SMOOTH"); k.factor, k.iterations = 0.5, turns
    return o


def words(m, text, at, size, turn=(0, 0, 0), font=None, deep=0.0, align="CENTER"):
    c = D.curves.new("words", "FONT")
    c.body, c.size, c.align_x, c.align_y, c.extrude = text, size, align, "CENTER", deep
    if font: c.font = D.fonts.load(font, check_existing=True)
    o = D.objects.new("words", c); scene.collection.objects.link(o)
    c.materials.append(m)
    o.location, o.rotation_euler = at, turn
    return o


def lamp(kind, at, power, size=1.0, aim=None, blend=0.6, angle=60):
    l = D.lights.new(kind, kind); l.energy = power
    if kind == "AREA": l.size = size
    elif kind == "SUN": l.angle = size
    else: l.shadow_soft_size = size
    if kind == "SPOT": l.spot_size, l.spot_blend = rad(angle), blend
    o = D.objects.new(kind, l); scene.collection.objects.link(o)
    o.location = at
    if aim is not None: o.rotation_euler = (Vector(aim) - Vector(at)).to_track_quat("-Z", "Y").to_euler()
    return o


def land(m, size, cuts, height):
    """Ground whose height is a function of x and y."""
    bpy.ops.mesh.primitive_grid_add(x_subdivisions=cuts, y_subdivisions=cuts, size=size)
    o = new()
    for v in o.data.vertices: v.co.z = height(v.co.x, v.co.y)
    return put(o, m, smooth=True)


def fbm(x, y, z=0.0, octaves=6):
    return noise.fractal(Vector((x, y, z)), 1.0, 2.0, octaves)


def rock(m, at, r, flat=0.7):
    bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=5, radius=1)
    o = new(); seed = random.uniform(0, 99)
    for v in o.data.vertices:
        n = v.co.normalized()
        v.co = n * (1 + 0.45 * noise.noise(n * 1.3 + Vector((seed, 0, 0))) + 0.1 * fbm(n.x * 4, n.y * 4, n.z * 4 + seed))
    return put(o, m, at, (random.uniform(0, 6), random.uniform(-0.3, 0.3), random.uniform(0, 6)), (r * random.uniform(0.8, 1.25), r, r * flat), smooth=True)


def haze(density, size, at=(0, 0, 0), grey=1.0, ahead=0.3):
    m = D.materials.new("haze"); m.use_nodes = True
    n = m.node_tree.nodes; n.clear()
    v, o = n.new("ShaderNodeVolumeScatter"), n.new("ShaderNodeOutputMaterial")
    v.inputs["Density"].default_value, v.inputs["Anisotropy"].default_value, v.inputs["Color"].default_value = density, ahead, (grey,) * 3 + (1,)
    m.node_tree.links.new(v.outputs[0], o.inputs["Volume"])
    return box(m, at, size)


def sky(strength, grey=0.02):
    w = D.worlds.new("sky"); scene.world = w; w.use_nodes = True
    b = w.node_tree.nodes["Background"]
    b.inputs[0].default_value, b.inputs[1].default_value = (grey,) * 3 + (1,), strength
    return w


cam_data = D.cameras.new("camera"); cam = D.objects.new("camera", cam_data)
scene.collection.objects.link(cam); scene.camera = cam
def look(at, to, lens=35, focus=None, stop=2.8, roll=0.0):
    cam.location = at
    q = (Vector(to) - Vector(at)).to_track_quat("-Z", "Y")
    cam.rotation_euler = q.to_euler(); cam.rotation_euler.rotate_axis("Z", roll)
    cam_data.lens = lens
    cam_data.dof.use_dof = focus is not None
    if focus is not None:
        cam_data.dof.focus_distance = (Vector(focus) - Vector(at)).length
        cam_data.dof.aperture_fstop = stop


mix = lambda a, b, t: a + (b - a) * t
mix3 = lambda a, b, t: tuple(mix(x, y, t) for x, y in zip(a, b))
clamp = lambda x, a=0.0, b=1.0: max(a, min(b, x))
soft = lambda t: t * t * (3 - 2 * t)


def crow(at, size, turn=0.0):
    """The crow of the page. Returns its parts so a shot can move the beak."""
    before = set(D.objects)
    bpy.ops.import_scene.gltf(filepath=str(ROOT / "public/world/crow.glb"))
    made = {o.name.split(".")[0]: o for o in set(D.objects) - before}
    ink = mat("feathers", 0.006, 0.42); gold = mat("eye", color=(1.0, 0.62, 0.02), glow=3.0); line = mat("line", 0.02, 0.5)
    for name, o in made.items():
        if o.type != "MESH": continue
        first = o.data.materials[0].name if o.data.materials else ""
        o.data.materials.clear(); o.data.materials.append(gold if name.startswith("eye") else line if "yolk" in first else ink)
        for p in o.data.polygons: p.use_smooth = True
    if "eyeShut" in made: made["eyeShut"].hide_render = True
    hold = D.objects.new("hold", None); scene.collection.objects.link(hold)
    for o in made.values():
        if o.parent is None: o.parent = hold
    hold.location, hold.scale, hold.rotation_euler = at, (size,) * 3, (0, 0, turn)
    made["hold"] = hold
    return made


# ---- Scanned things (blender/scans.py), with the colour taken out
def surface(name, size=1.0, grey=1.0, bump=0.4, coat=0.0, shine=1.0):
    """A photographed surface laid over an object from all sides. size is how many metres one picture covers."""
    m = D.materials.new(name); m.use_nodes = True; n, link = m.node_tree.nodes, m.node_tree.links.new; b = n["Principled BSDF"]
    at, fit = n.new("ShaderNodeTexCoord"), n.new("ShaderNodeMapping"); fit.inputs["Scale"].default_value = (1 / size,) * 3; link(at.outputs["Object"], fit.inputs[0])
    def photo(kind):
        x = n.new("ShaderNodeTexImage"); x.image = D.images.load(str(ROOT / f"film/scans/{name}/{kind}.jpg"), check_existing=True); x.projection, x.projection_blend = "BOX", 0.25
        x.image.colorspace_settings.name = "sRGB" if kind == "color" else "Non-Color"
        link(fit.outputs[0], x.inputs[0]); k = n.new("ShaderNodeMath"); k.operation = "MULTIPLY"; k.inputs[1].default_value = grey if kind == "color" else shine
        link(x.outputs[0], k.inputs[0]); return k.outputs[0]
    color = photo("color"); link(color, b.inputs["Base Color"]); link(photo("rough"), b.inputs["Roughness"]); b.inputs["Coat Weight"].default_value = coat
    k = n.new("ShaderNodeBump"); k.inputs["Strength"].default_value, k.inputs["Distance"].default_value = bump, 0.01 * size / max(grey, 0.05); link(color, k.inputs["Height"]); link(k.outputs[0], b.inputs["Normal"])
    return m


def scan(name, *parts, grey=1.0):
    """Brings in a scanned object, or only the named parts of it."""
    before = set(D.objects)
    bpy.ops.import_scene.gltf(filepath=str(ROOT / f"film/scans/{name}/{name}.gltf"))
    made = [o for o in set(D.objects) - before]; bpy.context.view_layer.update()
    keep = [o for o in made if o.type == "MESH" and (not parts or any(o.name.startswith(p) for p in parts))]
    for o in keep: w = o.matrix_world.copy(); o.parent = None; o.matrix_world = w
    for o in made:
        if o not in keep: D.objects.remove(o)
    for m in {m for o in keep for m in o.data.materials}:
        n, base = m.node_tree.nodes, next(k for k in m.node_tree.nodes if k.type == "BSDF_PRINCIPLED").inputs["Base Color"]
        if not base.links or "plain" in m: continue
        k = n.new("ShaderNodeHueSaturation"); k.inputs["Saturation"].default_value, k.inputs["Value"].default_value = 0, grey
        source = base.links[0].from_socket; m.node_tree.links.new(source, k.inputs["Color"]); m.node_tree.links.new(k.outputs[0], base); m["plain"] = True
    return keep


def group(name, objects):
    c = D.collections.new(name)
    for o in objects:
        for old in list(o.users_collection): old.objects.unlink(o)
        c.objects.link(o)
    return c


def copy(c, at, turn=(0, 0, 0), size=1.0):
    o = D.objects.new("copy", None); o.instance_type, o.instance_collection, o.location, o.rotation_euler, o.scale = "COLLECTION", c, at, turn, (size,) * 3
    scene.collection.objects.link(o)
    return o


def typed(k):
    """A screen full of small made-up letters, as an image."""
    import numpy as np
    r = np.random.default_rng(k); W, H = 320, 240; page = np.zeros((H, W))
    for row in range(2, 24):
        x, end = 14 + 12 * int(r.integers(0, 3)), int(r.integers(60, W - 14)) if r.random() < 0.85 else 0
        while x < end:
            for _ in range(int(r.integers(2, 9))):
                if x > end: break
                half = r.random((7, 3)) < 0.55; page[row * 10 - 7:row * 10, x:x + 5] = np.hstack([half, half[:, 1::-1]]); x += 6
            x += 6
    im = D.images.new(f"typed{k}", W, H); im.pixels[:] = np.dstack([page[::-1]] * 3 + [np.ones((H, W))]).astype("f").ravel(); im.pack()
    return im


def picture(kind, k):
    """What a screen shows: lines of text, bars, a grid, rings or snow. k sets it apart from the others."""
    m = mat(f"{kind}{k}", 0.02, 0.12, coat=1.0); n, link = m.node_tree.nodes, m.node_tree.links.new; b = n["Principled BSDF"]
    at = n.new("ShaderNodeTexCoord"); turn = n.new("ShaderNodeMapping"); link(at.outputs["Object"], turn.inputs[0])
    turn.inputs["Rotation"].default_value = (rad(90), 0, 0); turn.inputs["Location"].default_value = (k * 1.37, k * 0.61, 0)
    if kind == "text":
        x = n.new("ShaderNodeTexImage"); x.image = typed(k); x.extension = "CLIP"
        turn.inputs["Location"].default_value, turn.inputs["Scale"].default_value, turn.inputs["Rotation"].default_value = (0.5, 0.5, 0), (1 / TUBE_SIZE[0], 1, 1 / TUBE_SIZE[2]), (rad(-90), 0, 0)
    elif kind == "grid":
        x = n.new("ShaderNodeTexChecker"); x.inputs["Scale"].default_value = 7; x.inputs["Color1"].default_value, x.inputs["Color2"].default_value = (0.7,) * 3 + (1,), (0.12,) * 3 + (1,)
    elif kind == "snow": x = n.new("ShaderNodeTexWhiteNoise")
    else:
        x = n.new("ShaderNodeTexWave"); x.wave_type = "RINGS" if kind == "rings" else "BANDS"; x.inputs["Scale"].default_value = 2.2
        if kind == "rings": x.rings_direction = "Z"; turn.inputs["Location"].default_value = (0, 0, 0)
    if kind == "snow":
        grain = n.new("ShaderNodeVectorMath"); grain.operation = "SNAP"; grain.inputs[1].default_value = (0.03,) * 3
        link(turn.outputs[0], grain.inputs[0]); link(grain.outputs[0], x.inputs[0])
    else: link(turn.outputs[0], x.inputs[0])
    link(x.outputs["Value" if kind == "snow" else "Color"], b.inputs["Emission Color"]); b.inputs["Emission Strength"].default_value = 0
    return m, b.inputs["Emission Strength"]

# ---- The shots. Each builds its set and gives back a function of t, 0 to 1, that moves it.
def machines():
    """The first screen: a hall of tape computers from the sixties, someone in front of the light, the crow on their shoulder."""
    sky(0.0, 0.0)
    paint = mat("paint", 0.3, 0.42, bump=0.05, scale=40, dirt=0.18); dark = mat("frame", 0.02, 0.35, 0.4); steel = mat("steel", 0.6, 0.24, 1.0, bump=0.02, scale=60); band = mat("tape", 0.012, 0.22); white = mat("reel", 0.62, 0.35, dirt=0.08); label = mat("label", 0.75, 0.7)
    floor = surface("concrete_floor_worn_001", 4, 0.35, 0.2, shine=0.28); box(floor, (0, 10, -0.05), (30, 60, 0.1))
    lamps = [mat(f"light{i}", 0.9, 0.3, glow=6) for i in range(7)]; reels = []; SIDE, TALL_, DEEP = 1.5, 2.3, 0.8
    def reel(x, z, r):
        """A spool with three windows in its flange, the tape dark behind them."""
        hold = D.objects.new("spool", None); scene.collection.objects.link(hold); hold.location = (x, -DEEP / 2 - 0.05, z); parts = [hold]
        parts.append(tube(band, (0, 0.012, 0), r * 0.86, 0.03, (rad(90), 0, 0), 64)); parts.append(tube(steel, (0, -0.03, 0), r * 0.2, 0.05, (rad(90), 0, 0), 48, bevel=0.006)); parts.append(tube(dark, (0, -0.058, 0), r * 0.09, 0.01, (rad(90), 0, 0), 6))
        sides, v, f = 96, [], []
        for i in range(sides):
            a = 2 * pi * i / sides
            v += [(k * r * cos(a), -0.012, k * r * sin(a)) for k in (0.18, 0.36, 0.8, 1.0)]
        for i in range(sides):
            j = (i + 1) % sides
            for k in range(3):
                if k == 1 and i % 32 >= 7: continue
                f.append((i * 4 + k, j * 4 + k, j * 4 + k + 1, i * 4 + k + 1))
        me = D.meshes.new("flange"); me.from_pydata(v, [], f); o = D.objects.new("flange", me); scene.collection.objects.link(o); put(o, white); k = o.modifiers.new("thick", "SOLIDIFY"); k.thickness = 0.008; parts.append(o)
        parts.append(box(label, (r * 0.58, -0.02, 0), (r * 0.12, 0.002, r * 0.3)))
        for o in parts[1:]: o.parent = hold
        reels.append((hold, random.uniform(0, 6), random.choice((-1, 1)) * random.uniform(5.5, 7.5)))
        return parts
    def cabinet(name):
        o = [box(paint, (0, 0, TALL_ / 2), (SIDE - 0.05, DEEP, TALL_ - 0.04), 0.02), box(dark, (0, 0, TALL_ / 2), (SIDE, DEEP - 0.12, TALL_)), box(dark, (0, -DEEP / 2, 1.5), (SIDE - 0.16, 0.05, 1.12), 0.02), box(steel, (0, -DEEP / 2 - 0.02, 0.86), (SIDE - 0.16, 0.03, 0.03))]
        o += reel(-0.33, 1.66, 0.3) + reel(0.33, 1.66, 0.3)
        o += [box(steel, (0, -DEEP / 2 - 0.05, 1.14), (0.3, 0.08, 0.2), 0.02)] + [tube(steel, (x, -DEEP / 2 - 0.05, z), 0.035, 0.07, (rad(90), 0, 0), 32, bevel=0.006) for x, z in ((-0.45, 1.16), (-0.27, 1.05), (0.27, 1.05), (0.45, 1.16))]
        for z in (0.68, 0.6):
            for i in range(14):
                if random.random() < 0.8: o.append(box(random.choice(lamps), (-0.56 + i * 0.058, -DEEP / 2 - 0.004, z), (0.034, 0.016, 0.026), 0.004))
        o += [box(dark, (0.45, -DEEP / 2 - 0.002, 0.64), (0.26, 0.01, 0.16), 0.004)] + [box(steel, (0.37 + i * 0.055, -DEEP / 2 - 0.015, 0.64), (0.02, 0.03, 0.05), 0.004) for i in range(4)]
        o += [box(dark, (0, -DEEP / 2 - 0.001, 0.12 + i * 0.045), (SIDE - 0.4, 0.008, 0.016)) for i in range(7)]
        return group(name, o)
    kinds = [cabinet(f"cabinet{i}") for i in range(4)]
    for row in range(-7, 17):
        for tier in range(2):
            for side in (-1, 1): copy(kinds[(row * 3 + tier + side) % 4], (side * 2.35, row * SIDE, tier * (TALL_ + 0.06)), (0, 0, side * rad(-90)))
    # Someone in a suit with a case, made of round slices grown together.
    black = mat("suit", 0.004, 0.75); parts = []
    def body(slices, sides=28): parts.append(sliced(black, slices, sides))
    body([(0, 0, z, w, d) for z, w, d in ((0.76, 0.188, 0.13), (0.84, 0.19, 0.135), (0.98, 0.172, 0.12), (1.08, 0.163, 0.115), (1.2, 0.178, 0.125), (1.32, 0.196, 0.13), (1.4, 0.206, 0.115), (1.44, 0.186, 0.095), (1.47, 0.13, 0.08), (1.495, 0.08, 0.07), (1.53, 0.058, 0.062), (1.57, 0.055, 0.062), (1.595, 0.058, 0.075), (1.62, 0.066, 0.09), (1.66, 0.074, 0.098), (1.7, 0.078, 0.1), (1.74, 0.076, 0.098), (1.775, 0.062, 0.08), (1.795, 0.035, 0.045))])
    for x in (-1, 1): body([(x * 0.079, 0, 1.655, 0.006, 0.014), (x * 0.084, 0.005, 1.675, 0.008, 0.02), (x * 0.083, 0.008, 1.695, 0.006, 0.014)], 12)
    for x, out_, y in ((-1, 0.012, -0.03), (1, 0.03, 0.05)): body([(x * (0.098 + out_ * k), y * k, z, w, d) for z, w, d, k in ((0.86, 0.088, 0.1, 0), (0.7, 0.09, 0.1, 0.3), (0.48, 0.074, 0.085, 0.6), (0.3, 0.07, 0.082, 0.8), (0.07, 0.066, 0.085, 1), (0.035, 0.052, 0.1, 1), (0.0, 0.052, 0.11, 1))])
    for x in (-1, 1): body([(x * a, y, z, w, d) for a, y, z, w, d in ((0.18, 0, 1.425, 0.05, 0.06), (0.2, 0, 1.38, 0.058, 0.07), (0.225, 0.005, 1.27, 0.053, 0.06), (0.245, 0.01, 1.12, 0.047, 0.055), (0.255, -0.005, 1.0, 0.043, 0.048), (0.26, -0.03, 0.86, 0.034, 0.038), (0.262, -0.035, 0.83, 0.026, 0.036), (0.262, -0.04, 0.78, 0.03, 0.046), (0.258, -0.045, 0.72, 0.022, 0.035), (0.254, -0.045, 0.69, 0.012, 0.02))])
    grown(parts, 0.009)
    box(black, (0.275, -0.04, 0.5), (0.1, 0.42, 0.31), 0.015, (0, 0, rad(-22))); box(black, (0.265, -0.04, 0.675), (0.02, 0.13, 0.05), 0.008, (0, 0, rad(-22)))
    crow((-0.15, 0.0, 1.462), 0.19, rad(180))
    # The light they walk towards.
    disc = mat("disc", 1, glow=5.5); tube(disc, (0, 21, 1.55), 3.1, 0.05, (rad(90), 0, 0), 128); lamp("AREA", (0, 20.6, 1.8), 2600, 4.5, aim=(0, 0, 1.2)).visible_camera = False
    lamp("AREA", (0, -5, 4.6), 60, 3, aim=(0, 3, 1.5))
    haze(0.011, (30, 60, 9), (0, 12, 4.45), ahead=0.7)
    def move_(t):
        for o, start, speed in reels: o.rotation_euler = (0, start + speed * t, 0)
        for i, m in enumerate(lamps): m.node_tree.nodes["Principled BSDF"].inputs["Emission Strength"].default_value = 7 if noise.noise(Vector((i * 7.3, t * 11, 0))) > -0.12 else 0.15
        s = soft(t); cam_data.shift_y = 0.13
        look((mix(0.16, 0, s), mix(-4.9, -3.4, s), mix(1.05, 1.12, s)), (0, 10, mix(1.05, 1.12, s)), 24, (0, 0, 1.3), 5.6)
    return move_

GLYPHS = {">": "10000 01000 00100 00010 00100 01000 10000", "_": "00000 00000 00000 00000 00000 00000 11111", "A": "01110 10001 10001 11111 10001 10001 10001", "E": "11111 10000 10000 11110 10000 10000 11111", "N": "10001 11001 10101 10011 10001 10001 10001",
          "O": "01110 10001 10001 10001 10001 10001 01110", "P": "11110 10001 10001 11110 10000 10000 10000", "R": "11110 10001 10001 11110 10100 10010 10001", "S": "01111 10000 10000 01110 00001 00001 11110", "T": "11111 00100 00100 00100 00100 00100 00100",
          "U": "10001 10001 10001 10001 10001 10001 01110", "X": "10001 01010 00100 00100 00100 01010 10001", "Y": "10001 10001 01010 00100 00100 00100 00100"}


def image(name, page):
    """A numpy page (0 to 1, top row first) as an image."""
    import numpy as np
    h, w = page.shape; im = D.images.new(name, w, h, float_buffer=True); im.colorspace_settings.name = "Non-Color"
    im.pixels.foreach_set(np.dstack([page[::-1]] * 3 + [np.ones((h, w))]).astype("f").ravel()); im.update(); im.pack()
    return im


def blurred(page, r):
    import numpy as np
    k = np.exp(-(np.arange(-3 * r, 3 * r + 1) / r) ** 2 / 2); k /= k.sum()
    for axis in (0, 1): page = np.apply_along_axis(lambda line: np.convolve(line, k, "same"), axis, page)
    return page


def tube_page(rows):
    """What the old screen shows: dots of light in scan lines, with the glow around them."""
    import numpy as np
    W, H, DOT = 640, 480, 4; page = np.zeros((H, W))
    for j, line in enumerate(rows):
        for i, c in enumerate(line):
            for y, bits in enumerate(GLYPHS.get(c, "").split()):
                for x, bit in enumerate(bits):
                    if bit == "1": top, left = 74 + j * 70 + y * (DOT + 2), 62 + i * 34 + x * (DOT + 1); page[top:top + DOT, left:left + DOT + 1] = 1
    page = blurred(page, 1)
    return page * 1.15 + blurred(page, 7) * 0.55 + blurred(page, 26) * 0.35 + 0.012 * (np.arange(H) % 3 > 0)[:, None]


def shown(name, strength, rough=0.1, alpha=1.0):
    """A material that shows an image by its UVs. Gives back the material, the image node and the strength."""
    m = mat(name, 0.006, rough, coat=1.0 if alpha == 1 else 0.0); n, link = m.node_tree.nodes, m.node_tree.links.new; b = n["Principled BSDF"]
    x = n.new("ShaderNodeTexImage"); x.extension = "EXTEND"; link(x.outputs[0], b.inputs["Emission Color"]); b.inputs["Emission Strength"].default_value = strength; b.inputs["Alpha"].default_value = alpha
    return m, x, b.inputs["Emission Strength"]


def keycap(m, w, d, h):
    """One sculpted key: narrower on top, a little hollow."""
    o = box(m, (0, 0, 0), (w, d, h))
    for v in o.data.vertices:
        if v.co.z > 0: v.co.x -= math.copysign(0.055, v.co.x); v.co.y = v.co.y * 0.78 + 0.012
    return put(o, bevel=0.035)


def terminal():
    """A glass terminal of the seventies that refuses what it is told, and the crow on top of it. One unit is a decimetre."""
    sky(0.03, 0.02)
    shell = mat("shell", 0.42, 0.5, bump=0.035, scale=70, dirt=0.06); dark = mat("bezel", 0.012, 0.42, bump=0.03, scale=60); black = mat("black", 0.004, 0.6); cream = mat("cap", 0.5, 0.42, bump=0.012, scale=80, dirt=0.04); grey = mat("grey cap", 0.12, 0.42, bump=0.012, scale=80); print_ = mat("print", 0.02, 0.6)
    box(surface("dark_wood", 14, 0.35, 0.25, shine=0.7), (0, 4, -0.2), (60, 40, 0.4))
    W, H, Z = 4.7, 3.75, 2.55
    # The case: one block, tapering to the back, with the opening and the vents cut out of it.
    case = box(shell, (0, 2.0, Z), (W, 4.0, H))
    for v in case.data.vertices:
        if v.co.y > 0: v.co.x *= 0.8; v.co.z = v.co.z * 0.78 - 0.18
    cuts = [box(dark, (-0.36, 0, Z + 0.06), (3.5, 0.9, 2.95), 0.2)] + [box(black, (1.98, 0.1, Z + 1.28 - i * 0.14), (0.52, 0.7, 0.062), 0.02) for i in range(9)]
    for c in cuts:
        for mod in list(c.modifiers): bpy.context.view_layer.objects.active = c; bpy.ops.object.modifier_apply(modifier=mod.name)
    for o in D.objects: o.select_set(o in cuts)
    bpy.context.view_layer.objects.active = cuts[0]; bpy.ops.object.join(); cut = new(); cut.hide_render = True
    k = case.modifiers.new("cut", "BOOLEAN"); k.object, k.operation, k.solver = cut, "DIFFERENCE", "EXACT"
    k = case.modifiers.new("bevel", "BEVEL"); k.width, k.segments, k.limit_method, k.angle_limit = 0.11, 6, "ANGLE", rad(50); k.use_clamp_overlap = True
    for p in case.data.polygons: p.use_smooth = True
    # Bezel sloping in to a bulging tube.
    rings = [(1.75, 1.475, 0.1), (1.72, 1.445, 0.06), (1.5, 1.2, 0.36), (1.46, 1.16, 0.5)]; v, f, N = [], [], 96
    for a, b, y in rings:
        for i in range(N):
            c, s_ = cos(2 * pi * i / N), sin(2 * pi * i / N); p = 0.16; v.append((-0.36 + a * math.copysign(abs(c) ** p, c), y, Z + 0.06 + b * math.copysign(abs(s_) ** p, s_)))
    for j in range(len(rings) - 1): f += [(j * N + i, j * N + (i + 1) % N, (j + 1) * N + (i + 1) % N, (j + 1) * N + i) for i in range(N)]
    me = D.meshes.new("slope"); me.from_pydata(v, [], f); o = D.objects.new("slope", me); scene.collection.objects.link(o); put(o, dark, smooth=True)
    show, page, power = shown("tube", 5.5, 0.09)
    bpy.ops.mesh.primitive_grid_add(x_subdivisions=48, y_subdivisions=36, size=1); glass = put(new(), show, (-0.36, 0.3, Z + 0.06), (rad(90), 0, 0), smooth=True)
    for q in glass.data.vertices: x, y = q.co.x * 2, q.co.y * 2; q.co = (x * 1.52, y * 1.22, 0.2 * (1 - 0.62 * x * x - 0.5 * y * y))
    for z in (Z - 0.62, Z - 1.12): tube(black, (1.98, -0.02, z), 0.19, 0.06, (rad(90), 0, 0), 64); tube(dark, (1.98, -0.14, z), 0.15, 0.24, (rad(90), 0, 0), 64, bevel=0.025); box(cream, (1.98, -0.265, z + 0.08), (0.018, 0.012, 0.1))
    box(shell, (0, 1.9, 0.36), (3.4, 2.7, 0.62), 0.12)
    # The keyboard, on its own cable.
    slope = rad(7); desk = D.objects.new("keyboard", None); scene.collection.objects.link(desk); desk.location, desk.rotation_euler = (0.25, -2.05, 0.3), (slope, 0, 0)
    parts = [box(shell, (0, 0, -0.03), (5.6, 2.15, 0.36), 0.1), box(black, (0, 0.02, 0.135), (5.24, 1.76, 0.05), 0.02)]; keys = {}
    for row, line in enumerate(("1234567890-=", "QWERTYUIOP[]", "ASDFGHJKL;'", "ZXCVBNM,./")):
        U = 0.345; shift = (0, 0.17, 0.26, 0.43)[row]; y = 0.7 - row * U
        for i, letter in enumerate(line):
            x = -2.06 + shift + i * U; hold = D.objects.new("key", None); scene.collection.objects.link(hold); hold.location = (x, y, 0.27); hold.parent = desk
            cap = keycap(cream, U - 0.03, U - 0.03, 0.2); cap.parent = hold; t_ = words(print_, letter, (-0.02, 0.02, 0.102), 0.13, font="/System/Library/Fonts/Helvetica.ttc"); t_.parent = hold; keys[letter] = hold
        left = -2.06 + shift - U / 2; right = -2.06 + shift + len(line) * U - U / 2
        for a, b in ((-2.58, left), (right, 2.58)):
            if b - a > 0.2: o = keycap(grey, b - a - 0.03, U - 0.03, 0.2); o.location = ((a + b) / 2, y, 0.27); parts.append(o)
    hold = D.objects.new("key", None); scene.collection.objects.link(hold); hold.location = (-0.1, 0.7 - 4 * U, 0.27); hold.parent = desk; o = keycap(cream, 2.7, U - 0.03, 0.2); o.parent = hold; keys[" "] = hold
    for o in parts: o.parent = desk
    c = D.curves.new("coil", "CURVE"); c.dimensions, c.bevel_depth, c.bevel_resolution = "3D", 0.032, 4; line = c.splines.new("POLY"); line.points.add(900)
    for i in range(901):
        u = i / 900; mid = Vector((2.95 + 0.9 * sin(pi * u), -1.5 + 2.9 * u, 0.16)); a = u * 2 * pi * 34; r = 0.12 * clamp(min(u, 1 - u) * 14); line.points[i].co = (mid.x + r * cos(a), mid.y, mid.z + r * sin(a), 1)
    o = D.objects.new("coil", c); scene.collection.objects.link(o); c.materials.append(dark)
    bird = crow((0.75, 1.0, Z + H / 2 - 0.05), 0.98, rad(-24))["hold"]
    lamp("AREA", (-7, -5, 8), 820, 2.4, aim=(0, 0, 2)); lamp("AREA", (6.5, 5, 7.5), 1000, 2, aim=(0.5, 0.5, 3)); lamp("AREA", (4, -11, 4), 60, 5, aim=(0, 0, 2)); glow = lamp("AREA", (-0.36, -0.3, Z), 14, 2.6, aim=(-0.2, -3, 0.2)); glow.visible_camera = glow.visible_glossy = False
    haze(0.002, (60, 50, 20), (0, 5, 9.9))
    first, second = "RNU REPORT", "RUN REPROT"; pages = {}; rest = {k: o.location.z for k, o in keys.items()}
    def move_(t):
        # One beat a letter: type, wait, refused, type again, refused.
        beat = t * 36; one = int(clamp(beat - 2, 0, 10)); two = int(clamp(beat - 17, 0, 10)); rows = ["> " + first[:one]]
        if beat >= 14: rows += ["  SYNTAX ERROR", "> " + second[:two]]
        if beat >= 29: rows += ["  SYNTAX ERROR", "> "]
        if int(beat / 1.5) % 2 == 0: rows[-1] += "_"
        if tuple(rows) not in pages: pages[tuple(rows)] = image("page", tube_page(rows))
        page.image = pages[tuple(rows)]; power.default_value = 5.5 * (1 + 0.03 * sin(t * 200))
        for k, o in keys.items(): o.location.z = rest[k]
        for text, start in ((first, 2), (second, 17)):
            i = int(beat - start)
            if 0 <= beat - start < 10: keys[text[i]].location.z = rest[text[i]] - 0.075 * (1 - abs((beat - start) % 1 * 2 - 1) ** 2)
        no = max(clamp(1 - abs(beat - 14.8) / 1.6), clamp(1 - abs(beat - 29.8) / 1.6))   # it shakes its head at every error
        bird.rotation_euler = (0.1 * no, 0, rad(-24) + 0.16 * no * sin(beat * 4))
        s = soft(t); cam_data.shift_x, cam_data.shift_y = 0.2, 0.05
        look(mix3((2.9, -11.4, 4.3), (1.5, -9.6, 3.6), s), mix3((0.25, 0, 2.35), (0.1, 0, 2.45), s), mix(33, 35, s), (0, 0, Z), 2.4)
    return move_


def mouse():
    """The first mouse, one button, and the crow that found out what it does. One unit is a decimetre."""
    sky(0.03, 0.02)
    shell = mat("shell", 0.5, 0.48, bump=0.02, scale=160, dirt=0.05); gap = mat("gap", 0.004, 0.6); foot = mat("foot", 0.015, 0.4); wire = mat("wire", 0.4, 0.42, bump=0.02, scale=90)
    box(surface("dark_wood", 7, 0.22, 0.3, shine=0.85), (0, 3, -0.1), (40, 30, 0.2))
    # A side view pushed across, like the real one: high at the back, sloping to the button.
    side = [(-0.55, 0.06), (-0.55, 0.26), (-0.5, 0.335), (0.12, 0.395), (0.16, 0.37), (0.52, 0.32), (0.55, 0.27), (0.55, 0.06)]; w = 0.3
    v = [(x, y, z) for x in (-w, w) for y, z in side]; n = len(side)
    f = [tuple(range(n)), tuple(reversed(range(n, 2 * n)))] + [(i, i + n, (i + 1) % n + n, (i + 1) % n) for i in range(n)]
    me = D.meshes.new("mouse"); me.from_pydata(v, [], f); me.update(); shape = D.objects.new("mouse", me); scene.collection.objects.link(shape); put(shape, shell)
    bpy.context.view_layer.objects.active = shape; bpy.ops.object.select_all(action="DESELECT"); shape.select_set(True); bpy.ops.object.mode_set(mode="EDIT"); bpy.ops.mesh.select_all(action="SELECT"); bpy.ops.mesh.normals_make_consistent(inside=False); bpy.ops.object.mode_set(mode="OBJECT")
    tilt = -math.atan2(0.05, 0.36); well = box(gap, (0, 0.335, 0.36), (0.45, 0.3, 0.12), turn=(tilt, 0, 0)); well.hide_render = True
    k = shape.modifiers.new("well", "BOOLEAN"); k.object, k.operation, k.solver = well, "DIFFERENCE", "EXACT"
    k = shape.modifiers.new("bevel", "BEVEL"); k.width, k.segments, k.limit_method, k.angle_limit = 0.03, 6, "ANGLE", rad(25)
    for p in shape.data.polygons: p.use_smooth = True
    base = box(foot, (0, 0, 0.045), (0.57, 1.07, 0.05), 0.015); seam = box(gap, (0, 0, 0.066), (0.585, 1.085, 0.012), 0.004)
    button = box(shell, (0, 0.335, 0.352), (0.425, 0.275, 0.07), 0.018, (tilt, 0, 0)); relief = tube(foot, (0, 0.6, 0.16), 0.036, 0.13, (rad(90), 0, 0), 32, bevel=0.01)
    whole = D.objects.new("whole", None); scene.collection.objects.link(whole)
    for o in (shape, well, base, seam, button, relief): o.parent = whole
    c = D.curves.new("wire", "CURVE"); c.dimensions, c.bevel_depth, c.bevel_resolution, c.resolution_u = "3D", 0.026, 6, 40; line = c.splines.new("BEZIER")
    pts = [((0, 0.62, 0.16), (0, 0.95, 0.12)), ((0.75, 1.75, 0.03), (0.98, 2.15, 0.03)), ((-0.6, 2.75, 0.03), (-2.0, 2.85, 0.03)), ((-5.5, 2.3, 0.03), (-7.5, 2.1, 0.03))]; line.bezier_points.add(len(pts) - 1)
    for q, (at, to) in zip(line.bezier_points, pts): q.co, q.handle_right, q.handle_left = at, to, Vector(at) * 2 - Vector(to)
    o = D.objects.new("wire", c); scene.collection.objects.link(o); c.materials.append(wire)
    whole.rotation_euler.z = 0
    bird = crow((0.92, 0.42, 0), 0.6, 0)["hold"]
    lamp("AREA", (-3.4, 0.6, 3.6), 120, 1.2, aim=(0, 0.2, 0.2)).visible_glossy = False; lamp("AREA", (2.6, 4.2, 2.6), 90, 1.2, aim=(0.2, 0.6, 0.2)); lamp("AREA", (1.5, -4, 1.6), 7, 1.6, aim=(0, 0, 0.2))
    haze(0.005, (30, 24, 8), (0, 4, 3.99))
    def move_(t):
        press = max(clamp(1 - abs(t - at) / 0.045) for at in (0.3, 0.42, 0.78)); lean = max(clamp(1 - abs(t - at) / 0.1) for at in (0.3, 0.42, 0.78))
        button.location.z = 0.352 - 0.02 * press
        bird.rotation_euler = (0.52 * soft(lean), 0, TURN + 0.1 * sin(t * 6) * (1 - lean))
        s = soft(t); cam_data.shift_x, cam_data.shift_y = -0.17, 0.1
        look(mix3((-2.0, -2.5, 1.35), (-1.55, -2.35, 1.0), s), mix3((0.12, 0.45, 0.2), (0.2, 0.4, 0.26), s), mix(38, 41, s), (0, 0.2, 0.35), 4)
    TURN = rad(170)
    return move_


def window_page(k):
    """One program window: a bar with three buttons and what such a program is full of."""
    import numpy as np
    r = np.random.default_rng(k + 40); W, H = 480, 340; page = np.full((H, W), 0.055)
    def bar(x, y, w, h, g): page[int(max(0, y)):int(y + h), int(max(0, x)):int(min(W, x + w))] = g
    def text(x, y, w, g=0.42, size=2):
        end = x + w
        while x < end - 6: step = int(r.integers(8, 34)); bar(x, y, min(step, end - x), size * 2, g * r.uniform(0.75, 1.1)); x += step + 5
    bar(0, 0, W, 26, 0.3); yy, xx = np.mgrid[:H, :W]
    for i in range(3): page[(xx - 16 - i * 17) ** 2 + (yy - 13) ** 2 < 22] = 0.75
    text(190, 11, 100, 0.8); kind = k % 7
    if kind == 0:                                            # mail
        bar(0, 26, 120, H, 0.09); [text(14, 48 + i * 24, 88) for i in range(11)]
        for i in range(9): bar(136, 40 + i * 33, 18, 18, 0.35); text(164, 41 + i * 33, 120, 0.75); text(164, 52 + i * 33, 290, 0.28)
    elif kind == 1:                                          # a sheet full of numbers
        for i in range(12): bar(0, 26 + i * 26, W, 1, 0.2); [text(12 + j * 78, 36 + i * 26, 50, 0.75 if i == 0 else 0.4) for j in range(6)]
        for j in range(7): bar(j * 78, 26, 1, H, 0.2)
    elif kind == 2:                                          # chat
        for i in range(6): w, me_ = int(r.integers(130, 260)), i % 2; x = W - w - 20 if me_ else 20; bar(x, 42 + i * 48, w, 38, 0.55 if me_ else 0.17); text(x + 12, 51 + i * 48, w - 24, 0.12 if me_ else 0.6); text(x + 12, 64 + i * 48, (w - 24) * 0.6, 0.12 if me_ else 0.6)
    elif kind == 3:                                          # charts
        for i in range(16): h = 30 + 150 * r.random(); bar(30 + i * 27, 300 - h, 17, h, 0.35 + 0.4 * (i % 5 == 0))
        text(30, 44, 180, 0.8); text(30, 60, 120, 0.3); bar(24, 301, W - 48, 2, 0.4)
    elif kind == 4:                                          # a calendar
        for i in range(5):
            for j in range(7): bar(12 + j * 66, 62 + i * 54, 60, 48, 0.12); [bar(16 + j * 66, 70 + i * 54 + q * 13, 50, 9, r.uniform(0.3, 0.75)) for q in range(int(r.integers(0, 4)))]
        text(14, 40, 120, 0.8)
    elif kind == 5:                                          # a document
        bar(70, 40, W - 140, H, 0.82); [text(100, 96 + i * 15, 280 if i % 6 != 5 else 130, 0.18) for i in range(16)]; bar(100, 62, 190, 12, 0.12)
    else:                                                    # many tabs over a page
        for i in range(8): bar(8 + i * 58, 31, 54, 20, 0.36 if i == 2 else 0.16); text(14 + i * 58, 39, 36, 0.6)
        bar(8, 58, W - 16, 16, 0.14); bar(20, 90, 200, 120, 0.3); [text(236, 92 + i * 17, 220) for i in range(7)]; [text(20, 226 + i * 17, 436) for i in range(6)]
    page[0, :] = page[-1, :] = page[:, 0] = page[:, -1] = 0.3
    return page


def windows():
    """Someone at a desk at night, and every window they have open standing in the air around them."""
    sky(0.0, 0.0)
    black = mat("suit", 0.012, 0.7); hair = mat("hair", 0.006, 0.5); dark = mat("dark", 0.02, 0.4, 0.3); alu = mat("aluminium", 0.35, 0.32, 1.0)
    box(surface("concrete_floor_worn_001", 4, 0.25, 0.2, shine=0.35), (0, 6, -0.05), (30, 40, 0.1)); box(surface("dark_wood", 1.8, 0.5, 0.35, coat=0.2), (0, 0.62, 0.725), (2.5, 0.85, 0.045), 0.006)
    for x in (-1.12, 1.12):
        for y in (0.28, 0.96): box(dark, (x, y, 0.35), (0.05, 0.05, 0.7), 0.004)
    # Sitting, seen from behind: shoulders low, elbows on the desk, the head a little forward.
    parts = [sliced(black, [(0, y, z, w, d) for y, z, w, d in ((-0.02, 0.44, 0.19, 0.15), (-0.03, 0.55, 0.185, 0.14), (-0.03, 0.7, 0.17, 0.125), (-0.01, 0.84, 0.18, 0.125), (0.02, 0.97, 0.2, 0.125), (0.05, 1.05, 0.205, 0.11), (0.06, 1.095, 0.17, 0.092), (0.07, 1.125, 0.11, 0.08), (0.08, 1.15, 0.07, 0.068), (0.095, 1.19, 0.057, 0.062), (0.1, 1.23, 0.056, 0.064))])]
    for x in (-1, 1):
        for a, b_, r_, q in (((0.19, 0.04, 1.03), (0.3, 0.13, 0.82), 0.056, 0.05), ((0.3, 0.13, 0.82), (0.27, 0.3, 0.775), 0.047, 0.045), ((0.27, 0.3, 0.775), (0.12, 0.47, 0.775), 0.043, 0.032)):
            for i in range(9): u = i / 8; bpy.ops.mesh.primitive_uv_sphere_add(radius=mix(r_, q, u), segments=20, ring_count=12); p = Vector(a).lerp(Vector(b_), u); parts.append(put(new(), black, (p.x * x, p.y, p.z)))
    grown(parts, 0.009, 8); head = [sliced(hair, [(0, y, z, w, d) for y, z, w, d in ((0.1, 1.2, 0.055, 0.062), (0.11, 1.235, 0.06, 0.078), (0.115, 1.27, 0.069, 0.092), (0.115, 1.31, 0.077, 0.1), (0.115, 1.35, 0.08, 0.102), (0.112, 1.385, 0.075, 0.096), (0.11, 1.41, 0.06, 0.078), (0.108, 1.43, 0.034, 0.044))])]
    for x in (-1, 1): head.append(sliced(hair, [(x * 0.08, 0.115, 1.285, 0.007, 0.013), (x * 0.086, 0.11, 1.31, 0.009, 0.02), (x * 0.085, 0.108, 1.335, 0.007, 0.014)], 12))
    grown(head, 0.006, 4)
    back = box(dark, (0, -0.19, 0.72), (0.4, 0.035, 0.3), 0.017); tube(dark, (0, -0.02, 0.25), 0.03, 0.4); box(dark, (0, -0.02, 0.45), (0.46, 0.44, 0.06), 0.028)
    for i in range(5): rod(dark, (0, -0.02, 0.09), (0.3 * cos(i * 2 * pi / 5 + 0.3), -0.02 + 0.3 * sin(i * 2 * pi / 5 + 0.3), 0.05), 0.016)
    # The computer they sit at, from behind the shoulders only its light shows.
    screen, page, _ = shown("screen", 2.2); page.image = image("own", window_page(6)); box(alu, (0, 0.8, 1.13), (0.76, 0.02, 0.46), 0.008); box(alu, (0, 0.86, 0.85), (0.12, 0.012, 0.25)); box(alu, (0, 0.84, 0.752), (0.24, 0.18, 0.01), 0.004)
    bpy.ops.mesh.primitive_plane_add(size=1); put(new(), screen, (0, 0.788, 1.13), (rad(90), 0, 0), (0.73, 0.43, 1))
    glow = lamp("AREA", (0, 0.7, 1.13), 9, 0.6, aim=(0, 0, 1.05)); glow.visible_camera = False
    crow((-0.6, 0.5, 0.745), 0.2, rad(12))
    china = mat("china", 0.6, 0.2, coat=0.6); o = spin(china, [(0, 0.004), (0.034, 0.004), (0.036, 0.0), (0.041, 0.09), (0.038, 0.09), (0.0365, 0.01), (0, 0.009)]); o.location = (0.5, 0.5, 0.748)
    for o in scan("office_notepads", grey=0.5): o.location = (0.82, 0.6, 0.748)
    # The windows. They open one after the other, nearest the desk first, until they fill the room.
    kinds = []
    for k in range(14):
        m, x, _ = shown(f"window{k}", (2.4, 1.3, 1.8)[k % 3], 0.3, 0.94); x.image = image(f"window{k}", window_page(k)); kinds.append(m)
    panes = []; spots = [(a, z, r) for r, count in ((1.9, 9), (3.0, 14), (4.6, 20), (6.6, 26)) for a, z in [(mix(-1.25, 1.25, (i + 0.5) / count) + random.uniform(-0.05, 0.05), None) for i in range(count)]]
    for i, (a, _, r) in enumerate(spots):
        size = random.uniform(0.5, 0.85) * (0.75 + r * 0.16); level = (i * 0.618) % 1; z = mix(0.75, 1.5 + r * 0.62, level)
        if r < 2.5 and abs(a) < 0.42: continue             # room for the one in the middle
        bpy.ops.mesh.primitive_plane_add(size=1); o = put(new(), kinds[(i * 5) % 14], (r * sin(a), 0.5 + r * cos(a), z), (rad(90) + random.uniform(-0.1, 0.1), random.uniform(-0.05, 0.05), -a * 0.85), (size, size * 0.71, 1))
        panes.append((o, o.location.copy(), o.scale.copy(), clamp(0.02 + 0.8 * (len(panes) / 62) ** 0.9)))
    lamp("AREA", (0, 7, 5.5), 160, 5, aim=(0, 0, 1)); rim = lamp("AREA", (0, 2.6, 2.6), 26, 1.6, aim=(0, 0, 1.2)); rim.visible_camera = False; lamp("AREA", (0, -4.5, 3.4), 5, 3, aim=(0, 0, 0.9))
    haze(0.03, (24, 30, 9), (0, 6, 4.45), ahead=0.5)
    def move_(t):
        for i, (o, at, size, opens) in enumerate(panes):
            u = clamp((t - opens) / 0.055); grow = (soft(u) * (1 + 0.12 * sin(pi * u))); o.hide_render = u <= 0; o.scale = size * max(grow, 0.001)
            o.location = at + Vector((0.03 * sin(t * 5 + i), 0, 0.04 * sin(t * 4 + i * 1.7)))
        rim.data.energy = mix(8, 30, t); s = soft(t); cam_data.shift_y = 0.15
        look(mix3((0.3, -1.55, 1.25), (0, -2.35, 1.4), s), (0, 4, mix(1.0, 0.95, s)), mix(30, 25, s), (0, 0, 1.2), 3.5)
    return move_


def fire():
    sky(0.25, 0.012)
    earth = surface("dry_ground_rocks", 3.2, 0.5, 0.8)
    stone = surface("dry_ground_rocks", 0.9, 0.75, 0.5)
    bark = mat("bark", 0.05, 0.9, bump=1.0, scale=9, dirt=0.7)
    land(earth, 60, 420, lambda x, y: 0.10 * fbm(x * 0.7, y * 0.7) + 0.025 * fbm(x * 5, y * 5) + 0.05 * max(0, math.hypot(x, y) - 4) ** 1.25)
    for o in scan("stone_fire_pit", grey=0.9): o.location, o.scale = (0, 0, 0.12), (1.55, 1.55, 1.2)
    twigs = scan("dry_branches_medium_01", grey=0.7)
    for i, (x, y, turn) in enumerate(((-2.1, -1.9, 0.4), (1.7, -2.6, 1.9), (-1.6, 1.8, 2.6))): twigs[i].location, twigs[i].rotation_euler = (x, y, 0.1), (0, 0, turn)
    for _ in range(70):
        a, r = random.uniform(0, 2 * pi), random.uniform(1.6, 11)
        rock(stone, (r * cos(a), r * sin(a), 0.03), random.choice([0.05, 0.07, 0.1, 0.16, 0.3]))
    for a, r in ((0.4, 2.7), (2.2, 2.9), (3.6, 2.8), (5.2, 3.0)):  # where they sat
        rock(stone, (r * cos(a), r * sin(a), 0.18), 0.5, 0.6)
    for i in range(7):
        a = i * 0.93
        rod(bark, (0.62 * cos(a), 0.62 * sin(a), 0.06), (-0.12 * cos(a), -0.12 * sin(a), 0.62), 0.065, 14)
    # A cone of glowing gas, torn by noise that streams upwards.
    m = D.materials.new("flame"); m.use_nodes = True
    n, link = m.node_tree.nodes, m.node_tree.links.new; n.clear()
    at, sep = n.new("ShaderNodeTexCoord"), n.new("ShaderNodeSeparateXYZ")
    link(at.outputs["Object"], sep.inputs[0])
    def math_(op, a, b=None):
        k = n.new("ShaderNodeMath"); k.operation = op
        for i, v in enumerate((a, b)):
            if v is None: continue
            if isinstance(v, (int, float)): k.inputs[i].default_value = v
            else: link(v, k.inputs[i])
        return k.outputs[0]
    move = n.new("ShaderNodeMapping"); move.inputs["Scale"].default_value = (2.6, 2.6, 1.05)
    link(at.outputs["Object"], move.inputs["Vector"])
    tear = n.new("ShaderNodeTexNoise"); tear.noise_dimensions = "4D"
    tear.inputs["Scale"].default_value, tear.inputs["Detail"].default_value, tear.inputs["Distortion"].default_value = 1.5, 5, 0.9
    link(move.outputs[0], tear.inputs["Vector"])
    x, y, z = sep.outputs
    r = math_("SQRT", math_("ADD", math_("MULTIPLY", x, x), math_("MULTIPLY", y, y)))
    wide = math_("MULTIPLY", math_("SUBTRACT", 1.75, z), 0.33)                 # narrows with height
    core = math_("SUBTRACT", 1.0, math_("ADD", math_("DIVIDE", r, math_("MAXIMUM", wide, 0.06)), math_("MULTIPLY", math_("MAXIMUM", math_("SUBTRACT", z, 0.95), 0.0), 1.5)))
    ragged = math_("ADD", core, math_("MULTIPLY", math_("SUBTRACT", tear.outputs["Fac"], 0.56), math_("ADD", 2.2, math_("MULTIPLY", z, 2.0))))
    heat = math_("MAXIMUM", math_("MINIMUM", math_("MULTIPLY", ragged, 2.2), 1.0), 0.0)
    e, o = n.new("ShaderNodeEmission"), n.new("ShaderNodeOutputMaterial")
    link(math_("MULTIPLY", math_("POWER", heat, 2.0), 42.0), e.inputs["Strength"]); link(e.outputs[0], o.inputs["Volume"])
    box(m, (0, 0, 0.95), (1.7, 1.7, 1.9))
    for v in new().data.vertices: v.co.z += 0.95
    new().location.z = 0.05
    glow = lamp("POINT", (0, 0, 0.8), 150, 0.3)
    lamp("SUN", (-7, 9, 7), 0.12, rad(3), aim=(0, 0, 0))
    spark = mat("spark", 1, glow=30); sparks = []
    for _ in range(70):
        bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=1, radius=random.uniform(0.005, 0.012))
        o = put(new(), spark); sparks.append((o, random.random(), random.uniform(0, 2 * pi), random.uniform(0.1, 0.55), random.uniform(1.5, 4)))
    # A dead branch in front, and the first listener.
    branch(bark, [(2.75, -2.3, -0.3), (2.45, -2.05, 0.7), (2.05, -1.75, 1.5), (1.45, -1.56, 1.69), (0.75, -1.4, 1.86)], 0.1, 0.018)
    branch(bark, [(2.1, -1.8, 1.42), (2.3, -1.5, 2.1), (2.15, -1.3, 2.75), (2.3, -1.2, 3.2)], 0.05, 0.01)
    branch(bark, [(2.28, -1.55, 2.0), (2.7, -1.6, 2.5), (2.8, -1.5, 3.0)], 0.03, 0.007)
    branch(bark, [(1.05, -1.47, 1.78), (0.85, -1.6, 2.1), (0.88, -1.6, 2.35)], 0.018, 0.005)
    crow((1.42, -1.55, 1.7), 0.52, rad(180))
    haze(0.012, (40, 40, 14), (0, 0, 6))
    def move_(t):
        tear.inputs["W"].default_value = t * 3.2; move.inputs["Location"].default_value = (0, 0, -t * 7.5)
        glow.data.energy = 150 * (1 + 0.22 * sin(t * 61) + 0.14 * sin(t * 37 + 1))
        for o, p, a, r, h in sparks:
            k = (p + t * 1.6) % 1
            o.location = (r * (0.4 + k) * cos(a + k * 3), r * (0.4 + k) * sin(a + k * 3), 0.7 + k * h)
        s = soft(t)
        look(mix3((0.9, -9.5, 1.15), (0.35, -5.0, 1.35), s), mix3((0.25, 0, 1.75), (0.25, 0, 1.2), s), 40, (0.6, -0.8, 1), 2.0)
    return move_


def typewriter():
    sky(0.2, 0.02)
    enamel = mat("enamel", 0.008, 0.16, coat=1.0, bump=0.03, scale=60); steel = mat("steel", 0.62, 0.22, 1.0, bump=0.04, scale=40, dirt=0.25)
    dark = mat("dark steel", 0.2, 0.34, 1.0, dirt=0.4, scale=20); cap = mat("cap", 0.012, 0.22, coat=1.0); ivory = mat("ivory", 0.85, 0.5)
    rubber = mat("rubber", 0.015, 0.55); paper = mat("paper", 0.78, 0.9, bump=0.12, scale=30); type_ink = mat("type ink", 0.01, 0.8); table = mat("table", 0.05, 0.35, bump=0.25, scale=4, dirt=0.6)
    glass = mat("glass", 1, 0.02); glass.node_tree.nodes["Principled BSDF"].inputs["Transmission Weight"].default_value = 1
    face = "/System/Library/Fonts/Supplemental/AmericanTypewriter.ttc"
    box(table, (0, 0, -1.6), (120, 120, 0.4))
    keys = {}
    for row, line in enumerate(("ZXCVBNM,.?", "ASDFGHJKL;", "QWERTYUIOP", "1234567890")):
        for i, letter in enumerate(line):
            x, y, z = (i - 4.5) * 1.9 + (0.45, 0, -0.45, -0.95)[row], row * 1.75, 1.3 + row * 0.72
            hold = D.objects.new("key", None); scene.collection.objects.link(hold); hold.location = (x, y, z)
            parts = [tube(cap, (0, 0, 0), 0.68, 0.13, bevel=0.03), rod(dark, (0, 0, -0.05), (0, 0.5, -1.0), 0.07), rod(dark, (0, 0.5, -1.0), (0, 9 - y, -1.6 - row * 0.4), 0.07),
                     words(ivory, letter, (0, 0, 0.072), 0.8, font=face)]
            bpy.ops.mesh.primitive_torus_add(major_radius=0.71, minor_radius=0.075, major_segments=64, minor_segments=16)
            parts.append(put(new(), steel, (0, 0, 0.045), smooth=True))
            for o in parts: o.parent = hold
            keys[letter] = hold
    space = box(cap, (0, -2.0, 0.75), (11, 0.95, 0.35), 0.16); keys[" "] = space
    for side in (-1, 1):
        box(enamel, (side * 11.6, 6, 1.2), (1.6, 20, 5.2), 0.7)
        tube(steel, (side * 12.6, 13.2, 8.3), 1.25, 0.9, (0, pi / 2, 0), bevel=0.15); tube(enamel, (side * 13.3, 13.2, 8.3), 1.0, 0.8, (0, pi / 2, 0), bevel=0.2)
    box(enamel, (0, -3.3, 0.0), (24.6, 1.4, 2.0), 0.5)
    box(enamel, (0, 11.2, 2.4), (24.4, 6.4, 4.4), 0.9)
    # The fan of type bars.
    bars = []
    for i in range(44):
        a = mix(rad(200), rad(340), i / 43)
        hold = D.objects.new("bar", None); scene.collection.objects.link(hold); hold.location = (4.6 * cos(a) * 0.92, 10.0 + 3.1 * sin(a) * 0.55, 4.6)
        hold.rotation_euler = (0, 0, a + pi / 2)
        for o in (box(steel, (0, -1.7, 0.45), (0.075, 3.6, 0.32), 0.02), box(dark, (0, -3.5, 0.62), (0.17, 0.34, 0.62), 0.03)): o.parent = hold
        bars.append(hold)
    bpy.ops.mesh.primitive_torus_add(major_radius=4.9, minor_radius=0.28, major_segments=120, minor_segments=20)
    put(new(), steel, (0, 9.8, 4.55), size=(1, 0.62, 1), smooth=True)
    tube(rubber, (0, 13.2, 8.3), 1.15, 23.5, (0, pi / 2, 0), 96)
    rod(steel, (-11, 11.9, 9.1), (11, 11.9, 9.1), 0.11)
    for x in (-6, 6): tube(rubber, (x, 11.95, 9.1), 0.24, 1.6, (0, pi / 2, 0))
    # The sheet comes over the roller and leans back.
    verts, faces = [], []
    path = [(12.05 + 1.17 * (1 - cos(a)), 8.3 + 1.17 * sin(a)) for a in (-0.6, -0.2, 0.2, 0.5)] + [(12.2 + k * 0.17, 8.9 + k * 0.95) for k in range(1, 13)]
    for y, z in path: verts += [(-8.2, y, z), (8.2, y, z)]
    for i in range(len(path) - 1): faces.append((2 * i, 2 * i + 1, 2 * i + 3, 2 * i + 2))
    me = D.meshes.new("paper"); me.from_pydata(verts, [], faces); sheet = D.objects.new("paper", me); scene.collection.objects.link(sheet); put(sheet, paper, smooth=True)
    text = "can you hear me"
    typed = [words(type_ink, c, (-6.0 + i * 0.86, 12.392, 10.05), 1.35, (rad(80), 0, 0), face) for i, c in enumerate(text)]
    lamp("AREA", (-13, 4, 17), 2600, 5, aim=(0, 7, 4)); lamp("AREA", (15, 17, 10), 1500, 3, aim=(0, 6, 3)); lamp("AREA", (2, -12, 9), 160, 8, aim=(0, 8, 8))
    lamp("SPOT", (-2, 1, 22), 2600, 0.6, aim=(0, 12.4, 10), angle=34)
    haze(0.004, (90, 90, 40), (0, 0, 15))
    rest = {k: o.location.copy() for k, o in keys.items()}; lean = [b.rotation_euler.copy() for b in bars]
    def move_(t):
        at = t * (len(text) + 1.5) - 0.5
        for k, o in keys.items(): o.location = rest[k]
        for b, r in zip(bars, lean): b.rotation_euler = r
        for i, c in enumerate(text):
            typed[i].hide_render = at < i + 0.35
            press = clamp(1 - abs(at - i) * 1.3)
            if not press: continue
            o = keys[c.upper()]; o.location.z = min(o.location.z, rest[c.upper()].z - 0.42 * soft(press))
            if c != " ":
                b = bars[(ord(c) * 7) % 26 + 9]; b.rotation_euler = (-1.15 * soft(press), 0, b.rotation_euler.z)
        s = soft(t)
        look(mix3((-6.6, -8.2, 5.2), (0.2, -5.6, 14.0), s), mix3((-1.2, 3.2, 2.2), (0.1, 12.3, 9.7), s), mix(44, 50, s), mix3((-2.0, 1.6, 2), (0, 12.2, 10), soft(clamp(t * 1.25))), 0.22)
    return move_


def office():
    sky(0.0, 0.0)
    box(surface("concrete_floor_worn_001", 4, 0.3, 0.3, shine=0.45), (0, 60, -0.05), (120, 200, 0.1)); box(mat("ceiling", 0.05, 0.9), (0, 60, 4.7), (120, 200, 0.1))
    ROWS = 34
    desk = scan("metal_office_desk", grey=0.8); chair = scan("SchoolChair_01", grey=0.7); set_ = scan("television_02", grey=1.5); paper = scan("office_notepads", "office_notepads_a4_stack", "office_notepads_a4_b"); pens = scan("stationery_supplies", "stationery_supplies_pencilcup")
    for o in chair: o.rotation_euler = (0, 0, pi); o.location = (0.1, -0.85, 0)
    for o in set_: o.scale = (1.2,) * 3; o.location = (0, 0.02, 0.79)
    for o, (x, y, turn) in zip(sorted(paper, key=lambda o: o.name), ((-0.6, -0.1, 0.25), (0.62, -0.12, -0.15))):
        c = sum((Vector(p) for p in o.bound_box), Vector()) / 8; o.location = Vector((x, y, 0.795)) - Vector((c.x, c.y, 0)); o.rotation_euler.z = 0
    for o in pens: c = sum((Vector(p) for p in o.bound_box), Vector()) / 8; o.location += Vector((0.42, 0.16, 0.86)) - (o.matrix_world @ c)
    plain = group("desk", desk + chair + set_ + paper + pens); shades = group("shade", scan("hanging_industrial_lamp", grey=0.35) + [rod(mat("cord", 0.02, 0.5), (0, 0, 0), (0, 0, 1.4), 0.008)])
    lights = []; last, own = picture("text", 99)
    for row in range(ROWS):
        y = row * 2.6
        bulb = mat(f"bulb{row}", 1.0, 0.4, glow=26); skin, on = picture("text", row); lights.append((bulb, on))
        for col in range(-5, 5):
            x = (col + 0.5) * 2.7 + (0.65 if col >= 0 else -0.65)
            copy(plain, (x, y, 0), (0, 0, random.uniform(-0.03, 0.03))); copy(shades, (x, y - 0.1, 3.75), (0, 0, random.uniform(0, 6)))
            tube(bulb, (x, y - 0.1, 2.56), 0.1, 0.01, sides=20)
            tube(bulb, (x, y - 0.1, 2.39), 0.19, 0.01, sides=20).visible_camera = False  # the light that gets out: none comes through the glass
            glass = box(last if row == 5 and col == 0 else skin, (0, 0, 0), (TUBE_SIZE[0], TUBE_SIZE[1], TUBE_SIZE[2]), 0.018)  # that one is still there at the end
            k = 1.2 / 2.55; glass.scale = (k,) * 3; glass.location = (x, y + 0.02 + TUBE[1] * k, 0.79 + (TUBE[2] + 0.52) * k)
    haze(0.028, (70, 130, 4.6), (0, 45, 2.32), ahead=0.45)
    def move_(t):
        off = clamp((t - 0.55) / 0.42)          # night takes the rows, the far ones first
        for row, (bulb, screen) in enumerate(lights):
            on = 1.0 if row < (1 - off) * (ROWS + 1) - 1 else 0.0
            bulb.node_tree.nodes["Principled BSDF"].inputs["Emission Strength"].default_value = 26 * on
            bulb.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (0.02 + on,) * 3 + (1,)
            screen.default_value = 1.6 * on
        own.default_value = mix(1.6, 7, off)
        look((0, mix(-3.4, 6.5, t), mix(1.35, 1.75, soft(t))), (0, mix(20, 34, t), mix(1.45, 1.3, t)), 27, (0, mix(4, 14, t), 1), 5.6)
    return move_


TUBE, TUBE_SIZE = (0, -0.31, 0.13), (0.8, 0.04, 0.6)  # where the glass of a television is, at the size of the wall


def screens():
    """A theatre of televisions, one more for every job, and the crow in the middle of it."""
    sky(0.0, 0.0)
    floor = surface("concrete_floor_worn_001", 5, 0.12, 0.25, shine=0.32)
    box(floor, (0, 0, -0.05), (80, 80, 0.1))
    kinds, STEPS, R = ("text", "bars", "grid", "rings", "snow", "text"), 9, 10.5
    lights = [(picture(kind, k + STEPS * j), k) for j, kind in enumerate(kinds) for k in range(STEPS)]
    mats = [m for m, _ in (p for p, _ in lights)]; lights = [(s, k) for (_, s), k in lights]
    tv = scan("television_02", grey=1.5)[0]; tv.hide_render = True; tv = tv.data
    for row in range(13):
        for col in range(-11, 12):
            a = col * 0.124 + random.uniform(-0.006, 0.006); r = R + random.uniform(-0.18, 0.18)
            hold = D.objects.new("set", None); scene.collection.objects.link(hold)
            hold.location, hold.rotation_euler = (r * sin(a), r * cos(a), row * 1.04 + 0.52), (0, random.uniform(-0.02, 0.02), -a + random.uniform(-0.05, 0.05))
            o = D.objects.new("part", tv); scene.collection.objects.link(o); o.parent = hold; o.location.z, o.scale = -0.52, (2.55,) * 3
            near = clamp((abs(col) / 11 + abs(row - 1) / 12) / 1.7 + random.uniform(-0.12, 0.12)); k = min(STEPS - 1, int(near * STEPS))
            glass = box(mats[random.randrange(len(kinds)) * STEPS + k], TUBE, TUBE_SIZE, 0.018); glass.parent = hold
    crow((0, 1.2, 0.0), 1.15, rad(-28))
    lamp("AREA", (-5, -7, 9), 160, 4, aim=(0, 1, 0.5)); lamp("AREA", (6, -9, 14), 1500, 5, aim=(0, 10, 5))
    haze(0.012, (40, 40, 18), (0, 0, 8.9))
    def move_(t):
        for i, (s, k) in enumerate(lights):   # the ones around the crow come on first, then the whole wall
            on = clamp((t * 1.25 - k / STEPS * 0.95 + 0.12) * 9); s.default_value = (0.5 + (k * 7 + i * 3) % 5 * 0.2) * on * (1 + 0.12 * sin(t * 90 + k * 2.1))
        s = soft(t)
        look(mix3((1.1, -3.6, 1.0), (0.2, -12.4, 2.7), s), mix3((0.3, 5, 2.0), (0, 5, 3.5), s), mix(34, 27, s), (0, 1, 0.8), 3.2)
    return move_


def city():
    """Night over the towers. The windows go out one after the other until a single one is left."""
    sky(0.6, 0.02)
    m = mat("tower", 0.035, 0.55); n, link = m.node_tree.nodes, m.node_tree.links.new; b = n["Principled BSDF"]
    geo, sep, mixed, wall, bricks = (n.new(f"ShaderNode{k}") for k in ("NewGeometry", "SeparateXYZ", "CombineXYZ", "SeparateXYZ", "TexBrick"))
    def math_(op, x, y):
        k = n.new("ShaderNodeMath"); k.operation = op
        for i, v in enumerate((x, y)):
            if isinstance(v, (int, float)): k.inputs[i].default_value = v
            else: link(v, k.inputs[i])
        return k.outputs[0]
    link(geo.outputs["Position"], sep.inputs[0]); link(geo.outputs["Normal"], wall.inputs[0])
    link(math_("ADD", sep.outputs[0], sep.outputs[1]), mixed.inputs[0]); link(sep.outputs[2], mixed.inputs[1]); link(mixed.outputs[0], bricks.inputs[0])
    bricks.offset = 0; bricks.inputs["Scale"].default_value, bricks.inputs["Brick Width"].default_value, bricks.inputs["Row Height"].default_value, bricks.inputs["Mortar Size"].default_value = 1, 0.72, 1.5, 0.17
    bricks.inputs["Color1"].default_value, bricks.inputs["Color2"].default_value, bricks.inputs["Mortar"].default_value = (0, 0, 0, 1), (1, 1, 1, 1), (0, 0, 0, 1)
    out = math_("SUBTRACT", bricks.outputs["Color"], 0.62); late = out.node.inputs[1]
    side_ = math_("LESS_THAN", math_("ABSOLUTE", wall.outputs[2], 0), 0.5); pane = math_("MULTIPLY", math_("SUBTRACT", 1, bricks.outputs["Fac"]), side_)
    lit = math_("MULTIPLY", math_("MINIMUM", math_("MAXIMUM", math_("MULTIPLY", out, 14), 0), 1), pane)
    # No two rooms are lit the same, and the ceiling is brighter than the floor.
    fold = math_("FRACT", math_("MULTIPLY", bricks.outputs["Color"], 37.7), 0); rise = math_("FRACT", math_("DIVIDE", sep.outputs[2], 1.5), 0)
    level = math_("MULTIPLY", math_("ADD", 0.12, math_("POWER", fold, 2.2)), math_("ADD", 0.35, rise))
    b.inputs["Emission Color"].default_value = (1, 1, 1, 1); link(math_("MULTIPLY", math_("MULTIPLY", lit, level), 3.4), b.inputs["Emission Strength"])
    link(math_("SUBTRACT", 0.75, math_("MULTIPLY", pane, 0.68)), b.inputs["Roughness"]);
    stone = surface("brick_wall_006", 2.6, 0.34, 0.9); sill = surface("concrete_floor_worn_001", 2, 0.4, 0.4); black = mat("black", 0.004, 0.6); pane_ = mat("dark pane", 0.006, 0.08, bump=0.02, scale=1.5); wood = mat("sash", 0.22, 0.5, dirt=0.3)
    box(mat("street", 0.02, 0.2), (0, 60, -0.1), (400, 400, 0.2))
    for gx in range(-9, 10):
        for gy in range(0, 11):
            x, y = gx * 13 + random.uniform(-1.5, 1.5), 14 + gy * 14 + random.uniform(-2, 2)
            h = random.uniform(14, 34) + 16 * math.exp(-((gx - 1) ** 2 + (gy - 5) ** 2) / 14) * random.uniform(0.6, 1.6)
            w = random.uniform(7, 10); box(m, (x, y, h / 2), (w, w, h))
            if random.random() < 0.5: box(m, (x, y, h + 2), (w * 0.6, w * 0.6, 4))
            if random.random() < 0.35: rod(black, (x, y, h), (x, y, h + 9), 0.09, 6)
            for _ in range(3):
                a, k = random.uniform(-0.35, 0.35) * w, random.uniform(0.6, 1.5); box(sill, (x + a, y + random.uniform(-0.35, 0.35) * w, h + k / 2), (k * 1.4, k, k))
    # The near house, with the window of the one who is still up.
    X, Z = 3.4, 21.0; W, H = 2.6, 1.9
    for at, size in (((X, 3, Z - 11.5 - H / 2), (15, 6, 23)), ((X, 3, Z + 5 + H / 2), (15, 6, 10)), ((X - 7.5 + (7.5 - W / 2) / 2, 3, Z), (7.5 - W / 2, 6, H)), ((X + 7.5 - (7.5 - W / 2) / 2, 3, Z), (7.5 - W / 2, 6, H))): box(stone, at, size)
    box(surface("grey_plaster_02", 2, 0.8, 0.3), (X, 2.9, Z), (W + 3, 0.05, H + 2))
    def sash(x, z):
        for dx in (-W / 2 + 0.04, 0.42, W / 2 - 0.04): box(wood, (x + dx, 0.08, z), (0.08, 0.1, H), 0.01)
        for dz in (-H / 2 + 0.04, H / 2 - 0.04): box(wood, (x, 0.08, z + dz), (W, 0.1, 0.08), 0.01)
        box(sill, (x, -0.22, z - H / 2 - 0.08), (W + 0.4, 0.6, 0.14), 0.02); box(sill, (x, -0.04, z + H / 2 + 0.12), (W + 0.4, 0.12, 0.24), 0.02)
    sash(X, Z)
    for dx in range(-3, 4):             # its neighbours, long asleep
        for dz in range(-3, 4):
            if (dx, dz) != (0, 0) and abs(dx * 3.6) < 6.4:
                box(pane_, (X + dx * 3.6, -0.004, Z + dz * 3.1), (W, 0.03, H)); sash(X + dx * 3.6, Z + dz * 3.1)
    # Someone still at work: only a shadow on a thin curtain. One grown-together body instead of parts.
    parts = []
    def ball(at, size):
        bpy.ops.mesh.primitive_uv_sphere_add(radius=1, segments=32, ring_count=20); o = put(new(), black, at, size=size); parts.append(o)
    P, Y = X - 0.2, 0.78                # leaning into the screen, seen from the side
    for (x, z), size in (((0.02, 0.27), (0.145, 0.13, 0.17)), ((0.06, 0.295), (0.145, 0.14, 0.145)), ((-0.05, 0.19), (0.085, 0.1, 0.1)), ((-0.12, 0.245), (0.035, 0.03, 0.04)), ((0.29, -0.2), (0.18, 0.22, 0.22)), ((0.37, -0.45), (0.2, 0.2, 0.32)), ((0.4, -0.8), (0.24, 0.2, 0.25))): ball((P + x, Y, Z + z), size)
    for a, b_, r_ in (((0.07, 0.2), (0.2, -0.05), 0.095), ((0.23, -0.14), (0.1, -0.5), 0.068), ((0.1, -0.5), (-0.25, -0.56), 0.05), ((-0.25, -0.56), (-0.34, -0.58), 0.04)): parts.append(rod(black, (P + a[0], Y, Z + a[1]), (P + b_[0], Y, Z + b_[1]), r_, 24))
    for o in D.objects: o.select_set(o in parts)
    bpy.context.view_layer.objects.active = parts[0]; bpy.ops.object.join(); body = new()
    k = body.modifiers.new("one", "REMESH"); k.mode, k.voxel_size = "VOXEL", 0.018; k = body.modifiers.new("soft", "SMOOTH"); k.factor, k.iterations = 0.6, 14
    for p in body.data.polygons: p.use_smooth = True
    box(black, (X - 0.1, 0.9, Z - 0.67), (2.3, 0.6, 0.05)); box(black, (X - 0.86, Y, Z - 0.13), (0.05, 0.4, 0.52), 0.02, (0, rad(8), 0)); box(black, (X - 0.88, Y, Z - 0.5), (0.05, 0.1, 0.3)); box(black, (X - 0.86, Y, Z - 0.63), (0.22, 0.24, 0.02))
    veil = D.materials.new("curtain"); veil.use_nodes = True; vn = veil.node_tree.nodes; thin, both = vn.new("ShaderNodeBsdfTranslucent"), vn.new("ShaderNodeMixShader"); thin.inputs[0].default_value = (0.8, 0.8, 0.8, 1); both.inputs[0].default_value = 0.8
    veil.node_tree.links.new(vn["Principled BSDF"].outputs[0], both.inputs[1]); veil.node_tree.links.new(thin.outputs[0], both.inputs[2]); veil.node_tree.links.new(both.outputs[0], vn["Material Output"].inputs[0])
    bpy.ops.mesh.primitive_grid_add(x_subdivisions=400, y_subdivisions=2, size=1); cloth = put(new(), veil, (X - 0.44, 0.42, Z), (rad(90), 0, 0), smooth=True)
    for v in cloth.data.vertices: x_ = v.co.x * 1.78; v.co = (x_, v.co.y * (H + 0.2), 0.022 * sin(x_ * 34 + 1.4 * sin(x_ * 7)) + 0.012 * sin(x_ * 71))
    lamp("AREA", (X - 0.25, 2.75, Z + 0.2), 95, 0.16, aim=(X - 0.3, 0.4, Z))
    crow((X + 0.88, -0.28, Z - H / 2 - 0.01), 0.46, rad(180))
    lamp("AREA", (-22, -26, 34), 8000, 6, aim=(X, 0, Z)); lamp("AREA", (0, 70, 4), 26000, 90, aim=(0, 70, 60))
    haze(0.0045, (300, 220, 60), (0, 70, 30), ahead=0.4)
    def move_(t):
        late.default_value = mix(0.5, 1.0, clamp(t / 0.8))
        s = soft(t)
        look(mix3((-15, -27, 25.5), (X - 1.35, -6.6, Z + 0.25), s), mix3((2, 30, 21.5), (X - 1.05, 2, Z - 0.02), s), mix(26, 34, s), (X, 0, Z), 5.6)
    return move_


def laptop():
    """A Mac alone at night that hears a voice, and the crow on top of it."""
    sky(0.05, 0.02)
    alu = mat("aluminium", 0.42, 0.3, 1.0, bump=0.02, scale=900); black = mat("black", 0.008, 0.35); key = mat("key", 0.012, 0.5, bump=0.02, scale=400); mark = mat("mark", 0.55, glow=0.25); pad = mat("pad", 0.36, 0.36, 1.0)
    box(surface("wood_table_worn", 1.6, 0.8, 0.5, coat=0.15 if width > height else 0), (0, 0.15, -0.02), (2.6, 1.3, 0.04), 0.006)
    W, B = 0.312, 0.221
    box(alu, (0, 0, 0.0085), (W, B, 0.011), 0.005); box(black, (0, 0.038, 0.0141), (0.276, 0.108, 0.0004)); box(pad, (0, -0.066, 0.01405), (0.13, 0.078, 0.0004))
    for x in (-0.12, 0.12):
        for y in (-0.09, 0.09): tube(black, (x, y, 0.0015), 0.007, 0.003)
    rows = [("`1234567890-=", 1.0, 1.55), ("QWERTYUIOP[]", 1.55, 1.0), ("ASDFGHJKL;'", 1.85, 1.85), ("ZXCVBNM,./", 2.4, 2.4)]; U = 0.0189
    def cap(x, y, w, letter=""):
        box(key, (x, y, 0.0151), (w - 0.0026, U - 0.0026, 0.0014), 0.0006)
        if letter: words(mark, letter, (x, y, 0.01588), 0.0062, font="/System/Library/Fonts/Helvetica.ttc")
    left = -14.5 * U / 2
    for j, (letters, before, after) in enumerate(rows):
        y = 0.038 + (1.5 - j) * U + U * 0.5
        x = left
        if j: cap(x + before * U / 2, y, before * U); x += before * U
        for c in letters: cap(x + U / 2, y, U, c); x += U
        cap((x + left + 14.5 * U) / 2, y, left + 14.5 * U - x)
    y = 0.038 - 2 * U; x = left
    for w in (1, 1, 1, 1.25, 5, 1.25, 1, 1, 1, 1): cap(x + w * U / 2, y, w * U); x += w * U
    # The lid, and on it a voice as a row of bars.
    lid = D.objects.new("lid", None); scene.collection.objects.link(lid); lid.location, lid.rotation_euler = (0, B / 2 - 0.004, 0.016), (rad(-18), 0, 0)
    glass = mat("glass", 0.004, 0.06, coat=1.0); H = 0.212
    parts = [box(alu, (0, 0.003, H / 2), (W, 0.005, H), 0.0024), box(glass, (0, 0.0002, H / 2 + 0.001), (W - 0.004, 0.001, H - 0.005), 0.0004)]
    show = mat("show", 0.02, 0.3, glow=0.35); parts.append(box(show, (0, -0.0005, H / 2 + 0.003), (W - 0.018, 0.0004, H - 0.024)))
    light = mat("voice", 1, glow=5); bars = []
    for i in range(41):
        o = tube(light, ((i - 20) * 0.0058, -0.0011, H / 2 + 0.003), 0.0017, 1, sides=16); o.scale.y = 0.15; bars.append(o); parts.append(o)
    for o in parts: o.parent = lid
    tip = Vector((0.075, B / 2 - 0.004 + 0.003 + sin(rad(18)) * H, 0.016 + cos(rad(18)) * H))
    bird = crow(tip, 0.115, rad(200))["hold"]
    # What lies around at night.
    for o in scan("binder_notebook", "binder_notebook_closed", grey=0.5): o.location = (-0.72, 0.1, 0.001)
    for o in scan("round_spectacles"): o.location = (-0.33, 0.03, 0.021); o.rotation_euler.z += 0.5
    for o in scan("stationery_supplies", "stationery_supplies_pencil_used", grey=0.6): o.location = (0.36, -0.03, 0.008); o.rotation_euler.z += 1.1
    for o in scan("desk_lamp_arm_01", grey=0.35): o.location = (0.52, 0.42, 0.0); o.rotation_euler.z += rad(-35)
    china = mat("china", 0.6, 0.18, coat=0.6); mug = Vector((0.29, 0.12, 0))
    o = spin(china, [(0, 0.004), (0.034, 0.004), (0.036, 0.0), (0.0395, 0.005), (0.041, 0.09), (0.0405, 0.0925), (0.038, 0.09), (0.0365, 0.01), (0, 0.009)]); o.location = mug
    o = tube(mat("coffee", 0.01, 0.05), mug + Vector((0, 0, 0.074)), 0.0378, 0.001)
    bpy.ops.mesh.primitive_torus_add(major_radius=0.025, minor_radius=0.0048, major_segments=48); put(new(), china, mug + Vector((0.05, -0.012, 0.047)), (rad(90), 0, rad(-14)), (1, 1.25, 1), smooth=True)
    # A window with the town far out of focus, moonlight through it.
    frame = mat("frame", 0.02, 0.6); box(surface("grey_plaster_02", 2.2, 0.22, 0.4), (-2.9, 2.2, 1.0), (3.4, 0.12, 4)); box(frame, (0, 2.2, -0.35), (9, 0.2, 0.9))
    for x in (-1.2, 0.25, 1.7, 3.15): box(frame, (x, 2.2, 1.2), (0.06, 0.08, 3))
    box(frame, (0, 2.2, 1.55), (9, 0.08, 0.05))
    town = [mat(f"town{k}", 1, glow=g) for k, g in enumerate((3, 6, 12, 22))]
    for i in range(170):
        y = random.uniform(9, 30); bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=2, radius=random.uniform(0.012, 0.035) * y / 14)
        put(new(), town[i % 4], (random.uniform(-0.45, 0.8) * y, y, random.betavariate(2, 5) * y * 0.42 - 0.03 * y))
    lamp("AREA", (-1.3, 1.6, 1.3), 34, 0.8, aim=(0, 0, 0.1)); lamp("AREA", (1.5, 1.2, 0.9), 16, 0.4, aim=(0, 0, 0.2)); lamp("AREA", (-0.9, -1.3, 1.2), 7, 0.9, aim=(0, 0, 0.1)); lamp("SPOT", (-0.55, -0.75, 0.75), 6, 0.08, aim=tip + Vector((0, 0, 0.05)), angle=17, blend=1)
    spill = lamp("AREA", (0, 0.085, 0.13), 0.5, 0.2, aim=(0, -0.4, 0.02)); spill.visible_camera = spill.visible_glossy = False
    def move_(t):
        for i, o in enumerate(bars):
            u = abs(i - 20) / 20; talk = 0.35 + 0.65 * abs(sin(t * 13 + 0.6)) * (0.6 + 0.4 * sin(t * 31))
            o.scale.z = 0.004 + 0.115 * (1 - u ** 1.6) * talk * (0.25 + 0.75 * abs(noise.noise(Vector((i * 0.55, t * 9, 0)))) * 1.9)
        spill.data.energy = 0.4 + 0.25 * abs(sin(t * 13 + 0.6))
        bird.rotation_euler = (0, 0.12 * sin(t * 7), rad(200) + 0.14 * sin(t * 4.2))
        s = soft(t)
        look(mix3((-0.36, -0.56, 0.13), (-0.16, -0.86, 0.33), s), mix3((-0.05, 0.1, 0.185), (-0.115, 0.1, 0.17), s), mix(33, 40, s), mix3((0, 0.13, 0.12), (0.03, 0.13, 0.15), s), 2.2)
    return move_


def hourglass():
    sky(0.12, 0.05)
    brass = mat("brass", 0.5, 0.26, 1.0, dirt=0.35, scale=6, bump=0.05); dark = mat("wood", 0.03, 0.3, bump=0.12, scale=3, dirt=0.5, coat=0.6)
    cap = mat("keycap", 0.07, 0.35); pale = mat("pale keycap", 0.62, 0.5); mark = mat("mark", 0.85, 0.6); mark2 = mat("mark dark", 0.02, 0.6)
    glass = mat("glass", 1, 0.0); b = glass.node_tree.nodes["Principled BSDF"]; b.inputs["Transmission Weight"].default_value, b.inputs["IOR"].default_value = 1, 1.45
    box(surface("wood_table_worn", 9, 0.22, 0.5, shine=0.7), (0, 0, -0.15), (80, 80, 0.3))
    # The inside of the glass: radius for a height, 0 at the neck.
    def inside(z):
        k = abs(z) / 3.0
        return 0.3 + 1.55 * sin(min(1.0, k * 1.12) * pi / 2) ** 1.5 if k < 0.8 else 1.85 * math.sqrt(max(0.0, 1 - ((k - 0.8) / 0.235) ** 2) * 0.6 + 0.4)
    MID = 3.35
    prof = [(inside(z) + 0.07, z + MID) for z in [i * 0.05 for i in range(-60, 61)]]
    spin(glass, prof + [(r - 0.07, z) for r, z in reversed(prof)] + prof[:1]).visible_shadow = False
    for z in (0.17, 6.53): spin(dark, [(0, z - 0.17), (2.45, z - 0.17), (2.55, z - 0.1), (2.55, z + 0.1), (2.45, z + 0.17), (0, z + 0.17)])
    for i in range(3):
        a = i * 2 * pi / 3 + 0.5; rod(brass, (2.2 * cos(a), 2.2 * sin(a), 0.3), (2.2 * cos(a), 2.2 * sin(a), 6.4), 0.085, 32)
        for z in (0.45, 3.35, 6.25): spin(brass, [(0.0, -0.1), (0.15, -0.08), (0.17, 0), (0.15, 0.08), (0, 0.1)], 32).location = (2.2 * cos(a), 2.2 * sin(a), z)
    # Keycaps instead of sand.
    U = 0.27
    def keycap(letter, light):
        w, h, k = U / 2, U * 0.62, 0.72
        v = [(-w, -w, 0), (w, -w, 0), (w, w, 0), (-w, w, 0), (-w * k, -w * k, h), (w * k, -w * k, h), (w * k, w * k, h), (-w * k, w * k, h)]
        me = D.meshes.new("cap"); me.from_pydata(v, [], [(3, 2, 1, 0), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)])
        o = D.objects.new("cap", me); scene.collection.objects.link(o); put(o, pale if light else cap, bevel=0.02)
        w_ = words(mark2 if light else mark, letter, (0, 0, h + 0.001), U * 0.44, font="/System/Library/Fonts/Helvetica.ttc"); w_.parent = o
        return o
    letters = "QWERTYUIOPASDFGHJKLZXCVBNM1234567890"
    bpy.ops.rigidbody.world_add(); world = scene.rigidbody_world; world.substeps_per_frame, world.solver_iterations = 12, 20
    def wall(lo, hi):
        """A thick unseen vessel for the caps to settle in."""
        zs = [lo + (hi - lo) * i / 40 for i in range(41)]
        shell = [(inside(z) - 0.01, z + MID) for z in zs]
        full = [(0, shell[0][1])] + shell
        o = spin(None, full + [(r + 0.6, z) for r, z in reversed(shell)] + [(0, shell[0][1] - 0.6), (0, shell[0][1])], 48)
        bpy.context.view_layer.objects.active = o
        bpy.ops.rigidbody.object_add(type="PASSIVE"); o.rigid_body.collision_shape = "MESH"; o.rigid_body.friction = 0.6; o.hide_render = True
        return o
    vessels = [wall(-2.95, -0.2), wall(0.12, 2.95)]
    caps = []
    def drop(count, base, top):
        for i in range(count):
            o = keycap(random.choice(letters), random.random() < 0.6)
            z = base + (top - base) * i / count; r = max(0, inside(clamp(z - MID, -2.9, 2.9)) - 0.3) * math.sqrt(random.random()); a = random.uniform(0, 2 * pi)
            o.location, o.rotation_euler = (r * cos(a), r * sin(a), z), [random.uniform(0, 6) for _ in range(3)]
            bpy.context.view_layer.objects.active = o
            bpy.ops.rigidbody.object_add(type="ACTIVE"); o.rigid_body.collision_shape = "CONVEX_HULL"; o.rigid_body.friction = 0.7; o.rigid_body.restitution = 0.05; o.rigid_body.collision_margin = 0.004
            caps.append(o)
    drop(230, 0.75, 3.0); drop(330, 4.2, 6.2)
    scene.frame_end = world.point_cache.frame_end = 110
    for f in range(1, 111): scene.frame_set(f)
    dg = bpy.context.evaluated_depsgraph_get(); final = [o.evaluated_get(dg).matrix_world.copy() for o in caps]
    for o in list(scene.rigidbody_world.collection.objects): scene.rigidbody_world.collection.objects.unlink(o)
    bpy.ops.rigidbody.world_remove()
    for o, m in zip(caps, final): o.matrix_world = m
    for o in vessels: D.objects.remove(o)
    top = sorted([o for o in caps if o.location.z > MID], key=lambda o: -o.location.z); low = sorted([o for o in caps if o.location.z <= MID], key=lambda o: o.location.z)
    home = {o: o.location.copy() for o in caps}
    falling = []
    for i in range(16):
        o = keycap(random.choice(letters), i % 2 == 0); falling.append((o, i / 16, [random.uniform(-6, 6) for _ in range(3)], random.uniform(-0.09, 0.09), random.uniform(-0.09, 0.09)))
    lamp("AREA", (-8, -3, 8), 1300, 3, aim=(0, 0, 3)); lamp("AREA", (8, 3, 6), 900, 2, aim=(0, 0, 3)); lamp("AREA", (3, -10, 6), 380, 4, aim=(0, 0, 3))
    box(surface("grey_plaster_02", 14, 0.4, 0.5), (0, 16, 10), (80, 0.3, 40)); lamp("SPOT", (0, 6, 1.2), 2600, 1.5, aim=(0, 16, 4.6), angle=95, blend=1)
    for o in D.objects:
        if o.type == "LIGHT": o.visible_transmission = False
    def move_(t):
        gone = int(len(top) * 0.4 * t); sink = 0.75 * t
        for i, o in enumerate(top):                       # the upper pile sinks, the lower one grows
            o.hide_render = i < gone
            for c in o.children: c.hide_render = i < gone
            z = home[o].z
            o.location.z = z - sink * clamp((z - MID - 0.4) / 2.4) * 0.45
        shown = int(len(low) * mix(0.62, 1, t))
        for i, o in enumerate(low):
            o.hide_render = i >= shown
            for c in o.children: c.hide_render = i >= shown
        for o, p, turn, x, y in falling:
            k = (p + t * 3.0) % 1; o.location = (x * (0.4 + k), y * (0.4 + k), MID - 0.05 - 1.75 * k * k); o.rotation_euler = [a * k for a in turn]
        a = mix(-0.5, 0.42, t); r = mix(13.5, 9.6, soft(t)); z = mix(4.6, 3.3, soft(t))
        cam_data.shift_x = -0.17   # room for the words on the left
        look((r * sin(a), -r * cos(a), z), (0, 0, 3.35), mix(42, 48, t), (0, -0.5, 3.2), 1.2)
    return move_


def monolith():
    w = sky(1.0); n, link = w.node_tree.nodes, w.node_tree.links.new
    # A bright band at the horizon under slow cloud.
    at, sep, ramp = n.new("ShaderNodeTexCoord"), n.new("ShaderNodeSeparateXYZ"), n.new("ShaderNodeValToRGB")
    link(at.outputs["Generated"], sep.inputs[0]); link(sep.outputs["Z"], ramp.inputs["Fac"])
    e = ramp.color_ramp.elements; e[0].position, e[0].color = 0.0, (0.42,) * 3 + (1,); e[1].position, e[1].color = 0.55, (0.008,) * 3 + (1,)
    k = ramp.color_ramp.elements.new(0.13); k.color = (0.11,) * 3 + (1,)
    warp, cloud, thin = n.new("ShaderNodeMapping"), n.new("ShaderNodeTexNoise"), n.new("ShaderNodeValToRGB")
    warp.inputs["Scale"].default_value = (1.2, 1.2, 5.5); cloud.inputs["Scale"].default_value, cloud.inputs["Detail"].default_value, cloud.inputs["Roughness"].default_value, cloud.inputs["Distortion"].default_value = 2.1, 14, 0.6, 0.35
    link(at.outputs["Generated"], warp.inputs[0]); link(warp.outputs[0], cloud.inputs[0]); link(cloud.outputs["Fac"], thin.inputs[0])
    thin.color_ramp.elements[0].position, thin.color_ramp.elements[1].position = 0.44, 0.74
    thin.color_ramp.elements[0].color, thin.color_ramp.elements[1].color = (0.55,) * 3 + (1,), (2.6,) * 3 + (1,)
    mul = n.new("ShaderNodeVectorMath"); mul.operation = "MULTIPLY"; link(ramp.outputs[0], mul.inputs[0]); link(thin.outputs[0], mul.inputs[1]); link(mul.outputs[0], n["Background"].inputs[0])
    dirt = mat("desert", 0.2, 0.92, bump=1.0, scale=2.2, dirt=0.45); stone = mat("stone", 0.16, 0.9, bump=0.9, scale=5, dirt=0.4)
    def ground(x, y):
        crack = noise.voronoi(Vector((x * 0.55, y * 0.55, 0)))[0]
        far = max(0, y - 45)
        return 0.05 * fbm(x * 0.35, y * 0.35) - 0.09 * clamp(1 - (crack[1] - crack[0]) * 9) + 0.012 * fbm(x * 4, y * 4) + (0.0035 * far ** 1.7 * max(0, fbm(x * 0.035, y * 0.035, 3) + 0.25))
    land(dirt, 150, 900, ground)
    for _ in range(150):
        x, y = random.uniform(-26, 26), random.uniform(-14, 34)
        if abs(x) < 1.6 and y < 2: continue
        rock(stone, (x, y, 0.0), random.choice([0.03, 0.05, 0.08, 0.12, 0.25]))
    # The Space key, standing up like the slab in that film about apes.
    slab = mat("slab", 0.006, 0.2, bump=0.015, scale=90, coat=0.35); pale = mat("legend", 0.5, 0.5)
    box(slab, (0, 0, 3.9), (3.0, 0.75, 8.6), 0.26); box(slab, (0, -0.42, 4.0), (2.5, 0.2, 8.0), 0.09)
    words(pale, "space", (0, -0.523, 4.0), 1.5, (rad(90), rad(-90), 0), "/System/Library/Fonts/Helvetica.ttc", 0.002)
    crow((0.25, 0, 8.2), 1.9, 0)
    sun = lamp("SUN", (0, 0, 0), 3.2, rad(1.2)); lamp("AREA", (-9, -12, 9), 700, 8, aim=(0, 0, 4))
    disc = mat("sun", 1, glow=60); bpy.ops.mesh.primitive_uv_sphere_add(radius=2.6, segments=48, ring_count=24); ball = put(new(), disc)
    haze(0.0035, (150, 150, 30), (0, 0, 14), ahead=0.75)
    def move_(t):
        up = mix(-0.5, 6.2, t); ball.location = (0, 72, up); sun.rotation_euler = (Vector((0, 0, 3)) - Vector((0, 72, max(up, 1.5) + 3))).to_track_quat("-Z", "Y").to_euler(); sun.data.energy = mix(0.8, 6, t)
        disc.node_tree.nodes["Principled BSDF"].inputs["Emission Strength"].default_value = mix(20, 160, t)
        warp.inputs["Location"].default_value = (t * 0.12, 0, 0)
        s = soft(t)
        look(mix3((1.8, -17.5, 0.75), (0.15, -10.2, 1.1), s), mix3((0.2, 0, 4.6), (0.05, 0, 5.0), s), mix(27, 24, s), (0, 0, 5), 8)
    return move_


move = {"machines": machines, "terminal": terminal, "mouse": mouse, "windows": windows, "fire": fire, "typewriter": typewriter, "office": office, "screens": screens, "city": city, "hourglass": hourglass, "laptop": laptop, "monolith": monolith}[shot]()

# ---- Held upright, for phones: where the subject goes sideways at the start and the end, how far the picture moves up
# to leave room for the words, and how much closer it comes.
UPRIGHT = {"machines": (0, 0, -0.1, 0.8), "terminal": (0, 0, -0.12, 0.72), "mouse": (0.03, 0.03, -0.12, 0.88), "windows": (0, 0, -0.1, 0.95),
           "fire": (0.03, 0.18, -0.1, 0.9), "typewriter": (0, 0, -0.1, 0.8), "office": (0, 0, -0.08, 0.95), "screens": (0, 0, -0.1, 0.85), "city": (0.1, 0.12, -0.1, 1.0),
           "hourglass": (0, 0, -0.08, 0.95), "laptop": (0.04, 0.1, -0.1, 0.85), "monolith": (0, 0, -0.06, 0.95)}[shot]


# ---- Render
r = scene.render
r.engine = "CYCLES"
prefs = bpy.context.preferences.addons["cycles"].preferences
prefs.compute_device_type = "METAL"; prefs.get_devices()
for d in prefs.devices: d.use = d.type == "METAL"
c = scene.cycles
c.device, c.samples, c.use_denoising, c.denoiser, c.use_adaptive_sampling, c.adaptive_threshold = "GPU", int(samples), True, "OPENIMAGEDENOISE", True, 0.03
c.max_bounces, c.volume_bounces, c.transmission_bounces, c.transparent_max_bounces, c.caustics_reflective, c.caustics_refractive = 8, 0, 8, 8, False, False
c.sample_clamp_indirect = 4
c.volume_biased, c.volume_step_rate = True, 2.0
r.use_persistent_data = True
r.resolution_x, r.resolution_y, r.resolution_percentage = width, height, 100
scene.view_settings.view_transform, scene.view_settings.look = "AgX", "AgX - Medium High Contrast"
r.image_settings.file_format = "PNG"
span, _, step = which.partition(":")
first, last = (list(map(int, span.split("-"))) * 2)[:2]
for f in sorted({*range(first, last + 1, int(step or 1)), last}):
    r.filepath = str(Path(out).resolve() / f"{shot}-{f:03d}.png")
    if Path(r.filepath).exists(): continue
    move(f / (TOTAL - 1))
    if height > width:
        a, b, up, near = UPRIGHT; cam_data.shift_x, cam_data.shift_y = mix(a, b, soft(f / (TOTAL - 1))), up; cam_data.lens *= near
    began = time.time(); bpy.ops.render.render(write_still=True); print("TOOK", shot, f, round(time.time() - began, 1))
