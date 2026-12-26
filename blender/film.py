"""The black and white scroll film before the landing page, as numbered pictures.

blender -b --factory-startup -P blender/film.py -- <shot> <out folder> <width> <samples> <frame, first-last or first-last:step> [frames in the shot]
Shots: fire, typewriter, office, screens, city, hourglass, microphone, monolith. The only colour is the eye of the crow.
"""
import bpy, math, random, sys, time
from math import sin, cos, pi, radians as rad
from pathlib import Path
from mathutils import Vector, noise

ROOT = Path(__file__).resolve().parent.parent
shot, out, width, samples, which = sys.argv[sys.argv.index("--") + 1:][:5]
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


# ---- The shots. Each builds its set and gives back a function of t, 0 to 1, that moves it.
def fire():
    sky(0.25, 0.012)
    earth = mat("earth", 0.09, 0.95, bump=1.0, scale=3, dirt=0.6)
    stone = mat("stone", 0.16, 0.85, bump=0.9, scale=5, dirt=0.5)
    bark = mat("bark", 0.05, 0.9, bump=1.0, scale=9, dirt=0.7)
    land(earth, 60, 420, lambda x, y: 0.10 * fbm(x * 0.7, y * 0.7) + 0.025 * fbm(x * 5, y * 5) + 0.05 * max(0, math.hypot(x, y) - 4) ** 1.25)
    for i in range(13):
        a = 2 * pi * i / 13 + random.uniform(-0.1, 0.1)
        rock(stone, (0.95 * cos(a), 0.95 * sin(a), 0.08), random.uniform(0.17, 0.27))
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
    wood = mat("desk", 0.13, 0.42, bump=0.08, dirt=0.4, scale=3); metal = mat("metal", 0.3, 0.4, 0.9); plastic = mat("plastic", 0.42, 0.55, bump=0.05, scale=60); black = mat("black", 0.02, 0.45)
    floor = mat("floor", 0.055, 0.17, bump=0.03, scale=2, dirt=0.35); paper = mat("paper", 0.75, 0.9)
    box(floor, (0, 60, -0.05), (120, 200, 0.1)); box(mat("ceiling", 0.05, 0.9), (0, 60, 4.7), (120, 200, 0.1))
    ROWS = 34
    # One light per row that can be put out, shared by everything in the row.
    def glowing(name, grey, row, power):
        return mat(f"{name}{row}", grey, 0.4, glow=power)
    def desk():
        return [box(wood, (0, 0, 0.74), (1.5, 0.75, 0.05), 0.012), box(metal, (-0.55, 0.02, 0.36), (0.36, 0.66, 0.7), 0.01), box(metal, (0.55, 0.02, 0.36), (0.36, 0.66, 0.7), 0.01),
                box(plastic, (0, 0.12, 1.0), (0.46, 0.42, 0.4), 0.05), box(plastic, (0, 0.12, 0.79), (0.3, 0.3, 0.05), 0.02), box(plastic, (0, -0.2, 0.785), (0.46, 0.17, 0.035), 0.01), box(black, (0, -0.2, 0.803), (0.42, 0.13, 0.012)),
                box(paper, (0.48, -0.05, 0.80), (0.22, 0.3, 0.07)), box(paper, (-0.5, 0.05, 0.775), (0.22, 0.3, 0.02), turn=(0, 0, 0.2)),
                box(black, (0, -0.72, 0.48), (0.46, 0.44, 0.07), 0.03), box(black, (0, -0.95, 0.82), (0.42, 0.06, 0.46), 0.03), tube(metal, (0, -0.72, 0.24), 0.03, 0.45), tube(metal, (0, -0.72, 0.03), 0.24, 0.04)]
    def group(name, objects):
        c = D.collections.new(name)
        for o in objects:
            for old in list(o.users_collection): old.objects.unlink(o)
            c.objects.link(o)
        return c
    def copy(c, at):
        o = D.objects.new("copy", None); o.instance_type, o.instance_collection, o.location = "COLLECTION", c, at
        scene.collection.objects.link(o)
    plain = group("desk", desk())
    shade = spin(black, [(0.05, 0.3), (0.09, 0.28), (0.16, 0.16), (0.36, 0.0), (0.355, -0.01), (0.15, 0.14)], 48); shade.location.z = 0
    cord = rod(black, (0, 0, 0.3), (0, 0, 2.2), 0.008); shades = group("shade", [shade, cord])
    lights, last = [], mat("last screen", 0.75, 0.4, glow=1.5)
    for row in range(ROWS):
        y = row * 2.5
        tubes = glowing("bulb", 1.0, row, 26); screen = glowing("screen", 0.75, row, 1.5); lights.append((tubes, screen))
        for col in range(-5, 5):
            x = (col + 0.5) * 2.15 + (0.75 if col >= 0 else -0.75)
            copy(plain, (x, y, 0)); copy(shades, (x, y - 0.1, 2.45))
            tube(tubes, (x, y - 0.1, 2.47), 0.2, 0.01, sides=20)
            mine = row == 5 and col == 0  # the one who is still there at the end
            box(last if mine else screen, (x, y - 0.094, 1.01), (0.36, 0.006, 0.28))
    haze(0.028, (70, 130, 4.6), (0, 45, 2.32), ahead=0.45)
    def move_(t):
        off = clamp((t - 0.55) / 0.42)          # night takes the rows, the far ones first
        for row, (bulb, screen) in enumerate(lights):
            on = 1.0 if row < (1 - off) * (ROWS + 1) - 1 else 0.0
            bulb.node_tree.nodes["Principled BSDF"].inputs["Emission Strength"].default_value = 26 * on
            bulb.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (0.02 + on,) * 3 + (1,)
            screen.node_tree.nodes["Principled BSDF"].inputs["Emission Strength"].default_value = 1.5 * on
        last.node_tree.nodes["Principled BSDF"].inputs["Emission Strength"].default_value = mix(1.5, 7, off)
        look((0, mix(-3.4, 6.5, t), mix(1.35, 1.75, soft(t))), (0, mix(20, 34, t), mix(1.45, 1.3, t)), 27, (0, mix(4, 14, t), 1), 5.6)
    return move_


def screens():
    """A theatre of televisions, one more for every job, and the crow in the middle of it."""
    sky(0.0, 0.0)
    shell = mat("shell", 0.05, 0.4, bump=0.04, scale=50); rim = mat("rim", 0.012, 0.3); floor = mat("floor", 0.03, 0.13, bump=0.05, scale=1.5, dirt=0.4)
    box(floor, (0, 0, -0.05), (80, 80, 0.1))
    def picture(kind, k):
        """What a set shows: lines of text, bars, a grid, rings or snow. k is when it comes on."""
        m = mat(f"{kind}{k}", 0.02, 0.12, coat=1.0); n, link = m.node_tree.nodes, m.node_tree.links.new; b = n["Principled BSDF"]
        at = n.new("ShaderNodeTexCoord"); turn = n.new("ShaderNodeMapping"); link(at.outputs["Object"], turn.inputs[0])
        turn.inputs["Rotation"].default_value = (rad(90), 0, 0); turn.inputs["Location"].default_value = (k * 1.37, k * 0.61, 0)
        if kind == "text":
            x = n.new("ShaderNodeTexBrick"); x.inputs["Scale"].default_value, x.inputs["Mortar Size"].default_value, x.inputs["Brick Width"].default_value, x.inputs["Row Height"].default_value = 4, 0.085, 1.15, 0.34
            x.inputs["Color1"].default_value, x.inputs["Color2"].default_value, x.inputs["Mortar"].default_value = (0.95,) * 3 + (1,), (0.25,) * 3 + (1,), (0.03,) * 3 + (1,)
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
        return b.inputs["Emission Strength"]
    kinds, STEPS, R = ("text", "bars", "grid", "rings", "snow", "text"), 9, 10.5
    lights = [(picture(kind, k + STEPS * j), k) for j, kind in enumerate(kinds) for k in range(STEPS)]
    skins = [s.id_data for s, _ in lights]; mats = {m.node_tree: m for m in D.materials if m.node_tree}
    body = D.meshes.new_from_object(box(shell, (0, 0, -50), (1.26, 0.9, 1.0), 0.1).evaluated_get(bpy.context.evaluated_depsgraph_get()))
    lip = D.meshes.new_from_object(box(rim, (0, 0, -50), (1.1, 0.1, 0.84), 0.08).evaluated_get(bpy.context.evaluated_depsgraph_get()))
    for row in range(13):
        for col in range(-11, 12):
            a = col * 0.124 + random.uniform(-0.006, 0.006); r = R + random.uniform(-0.18, 0.18)
            hold = D.objects.new("set", None); scene.collection.objects.link(hold)
            hold.location, hold.rotation_euler = (r * sin(a), r * cos(a), row * 1.04 + 0.52), (0, random.uniform(-0.02, 0.02), -a + random.uniform(-0.05, 0.05))
            for me, y in ((body, 0), (lip, -0.44)):
                o = D.objects.new("part", me); scene.collection.objects.link(o); o.parent = hold; o.location.y = y
            near = clamp((abs(col) / 11 + abs(row - 1) / 12) / 1.7 + random.uniform(-0.12, 0.12)); k = min(STEPS - 1, int(near * STEPS))
            glass = box(mats[skins[random.randrange(len(kinds)) * STEPS + k]], (0, -0.5, 0), (0.94, 0.04, 0.7), 0.018); glass.parent = hold
    crow((0, 1.2, 0.0), 1.15, rad(-28))
    lamp("AREA", (-5, -7, 9), 160, 4, aim=(0, 1, 0.5))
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
    bricks.offset = 0; bricks.inputs["Scale"].default_value, bricks.inputs["Brick Width"].default_value, bricks.inputs["Row Height"].default_value, bricks.inputs["Mortar Size"].default_value = 1, 1.5, 2.1, 0.32
    bricks.inputs["Color1"].default_value, bricks.inputs["Color2"].default_value, bricks.inputs["Mortar"].default_value = (0, 0, 0, 1), (1, 1, 1, 1), (0, 0, 0, 1)
    out = math_("SUBTRACT", bricks.outputs["Color"], 0.5); late = out.node.inputs[1]
    lit = math_("MULTIPLY", math_("MINIMUM", math_("MAXIMUM", math_("MULTIPLY", out, 14), 0), 1), math_("LESS_THAN", math_("ABSOLUTE", wall.outputs[2], 0), 0.5))
    b.inputs["Emission Color"].default_value = (1, 1, 1, 1); link(math_("MULTIPLY", lit, 2.6), b.inputs["Emission Strength"])
    stone = mat("stone", 0.07, 0.8, bump=0.3, scale=6, dirt=0.4); black = mat("black", 0.004, 0.6)
    box(mat("street", 0.02, 0.2), (0, 60, -0.1), (400, 400, 0.2))
    for gx in range(-9, 10):
        for gy in range(0, 11):
            x, y = gx * 13 + random.uniform(-1.5, 1.5), 14 + gy * 14 + random.uniform(-2, 2)
            h = random.uniform(14, 34) + 16 * math.exp(-((gx - 1) ** 2 + (gy - 5) ** 2) / 14) * random.uniform(0.6, 1.6)
            w = random.uniform(7, 10); box(m, (x, y, h / 2), (w, w, h))
            if random.random() < 0.5: box(m, (x, y, h + 2), (w * 0.6, w * 0.6, 4))
            if random.random() < 0.35: rod(stone, (x, y, h), (x, y, h + 9), 0.09, 6)
    # The near house, with the window of the one who is still up.
    X, Z = 3.4, 21.0; W, H = 2.6, 1.9
    for at, size in (((X, 3, Z - 11.5 - H / 2), (15, 6, 23)), ((X, 3, Z + 5 + H / 2), (15, 6, 10)), ((X - 7.5 + (7.5 - W / 2) / 2, 3, Z), (7.5 - W / 2, 6, H)), ((X + 7.5 - (7.5 - W / 2) / 2, 3, Z), (7.5 - W / 2, 6, H))): box(stone, at, size)
    room = mat("room", 0.7, 0.9); room.node_tree.nodes["Principled BSDF"].inputs["Emission Color"].default_value = (1, 1, 1, 1); room.node_tree.nodes["Principled BSDF"].inputs["Emission Strength"].default_value = 1.1
    box(room, (X, 2.6, Z), (W + 1, 0.05, H + 1))
    for x in (-W / 2, 0.42, W / 2): box(stone, (X + x, 0.05, Z), (0.08, 0.14, H))
    for z in (-H / 2, H / 2): box(stone, (X, 0.05, Z + z), (W, 0.14, 0.1))
    box(stone, (X, -0.25, Z - H / 2 - 0.09), (W + 0.7, 0.75, 0.16), 0.03)
    for dx in range(-3, 4):             # its neighbours, long asleep
        for dz in range(-3, 4):
            if (dx, dz) != (0, 0) and abs(dx * 3.6) < 6.4: box(black, (X + dx * 3.6, -0.005, Z + dz * 3.1), (W, 0.03, H)); box(stone, (X + dx * 3.6, -0.12, Z + dz * 3.1 - H / 2 - 0.06), (W + 0.3, 0.3, 0.12))
    # Head in hand in front of a screen.
    box(black, (X - 0.1, 1.2, Z - 0.72), (2.2, 0.7, 0.06)); box(black, (X - 0.72, 1.25, Z - 0.36), (0.09, 0.62, 0.56), 0.03, (0, 0, rad(55))); box(black, (X - 0.72, 1.25, Z - 0.66), (0.1, 0.2, 0.1))
    bpy.ops.mesh.primitive_uv_sphere_add(radius=0.2, segments=32, ring_count=16); put(new(), black, (X + 0.02, 1.2, Z - 0.02), (0, -0.25, 0), (0.8, 0.92, 1.05), smooth=True)
    rod(black, (X + 0.05, 1.2, Z - 0.1), (X + 0.16, 1.25, Z - 0.4), 0.085)
    bpy.ops.mesh.primitive_uv_sphere_add(radius=0.4, segments=32, ring_count=16); put(new(), black, (X + 0.27, 1.25, Z - 0.72), (0, -0.35, 0), (0.7, 0.6, 1.05), smooth=True)
    rod(black, (X + 0.1, 1.2, Z - 0.42), (X - 0.24, 1.1, Z - 0.68), 0.075); rod(black, (X - 0.24, 1.1, Z - 0.68), (X - 0.09, 1.15, Z - 0.12), 0.06)
    crow((X + 0.88, -0.28, Z - H / 2 - 0.01), 0.46, rad(180))
    lamp("AREA", (X, 0.5, Z), 130, 2, aim=(X, -6, Z - 1.5)); lamp("AREA", (-22, -26, 34), 2600, 10, aim=(X, 0, Z)); lamp("AREA", (0, 70, 4), 26000, 90, aim=(0, 70, 60))
    haze(0.0045, (300, 220, 60), (0, 70, 30), ahead=0.4)
    def move_(t):
        late.default_value = mix(0.42, 1.0, clamp(t / 0.8))
        s = soft(t)
        look(mix3((-15, -27, 25.5), (X - 1.35, -6.6, Z + 0.25), s), mix3((2, 30, 21.5), (X - 1.05, 2, Z - 0.02), s), mix(26, 34, s), (X, 0, Z), 5.6)
    return move_


def microphone():
    """The first machine that listens. The still black water around it answers the voice."""
    sky(0.15, 0.02)
    chrome = mat("chrome", 0.72, 0.13, 1.0, bump=0.02, scale=30); dark = mat("mesh", 0.012, 0.5, 0.6, bump=0.6, scale=60); steel = mat("steel", 0.35, 0.28, 1.0, dirt=0.2)
    water = mat("water", 0.004, 0.06); C = 3.9
    side = lambda z, r=0.92, h=1.42: r * (1 - abs(z / h) ** 3.4) ** (1 / 3.4) if abs(z) < h else 0.0
    zs = [-1.42 + 2.84 * i / 60 for i in range(61)]
    core = spin(dark, [(max(0, side(z) - 0.06), z) for z in zs]); core.scale = (1, 0.82, 1)
    head = D.objects.new("head", None); scene.collection.objects.link(head); head.location, head.rotation_euler = (0, 0, C), (rad(-14), 0, 0); core.parent = head
    for i in range(30):                      # the ribs
        a = 2 * pi * (i + 0.5) / 30; c = D.curves.new("rib", "CURVE"); c.dimensions, c.bevel_depth, c.bevel_resolution = "3D", 0.036, 4
        line = c.splines.new("POLY"); pts = [z for z in zs if abs(z) < 1.415]; line.points.add(len(pts) - 1)
        for p, z in zip(line.points, pts): p.co = (side(z) * cos(a), side(z) * sin(a) * 0.82, z, 1)
        o = D.objects.new("rib", c); scene.collection.objects.link(o); c.materials.append(chrome); o.parent = head
    for z, tall, wide in ((0.0, 0.13, 0.05), (0.62, 0.045, 0.035), (-0.62, 0.045, 0.035)):
        r = side(z); o = spin(chrome, [(r - 0.02, z - tall), (r + wide, z - tall * 0.8), (r + wide + 0.015, z), (r + wide, z + tall * 0.8), (r - 0.02, z + tall)]); o.scale = (1, 0.82, 1); o.parent = head
    for o in (box(chrome, (0, -0.76, 0.0), (0.24, 0.1, 2.0), 0.045), box(dark, (0, -0.815, 0.0), (0.09, 0.03, 1.7), 0.012), tube(steel, (0, 0, -1.62), 0.3, 0.5, bevel=0.05), tube(chrome, (0, 0, -1.42), 0.42, 0.12, bevel=0.04)): o.parent = head
    tube(chrome, (0, 0.44, C - 1.86), 0.2, 0.62, (0, pi / 2, 0), bevel=0.05); rod(steel, (0, 0.44, -1), (0, 0.44, C - 1.8), 0.1, 32); tube(chrome, (0, 0.44, 1.05), 0.17, 0.4, bevel=0.05)
    pool = land(water, 60, 700, lambda x, y: 0.0); flat = [(math.hypot(v.co.x, v.co.y - 0.44)) for v in pool.data.vertices]
    lamp("SPOT", (3.4, 9.5, 11.5), 9000, 0.35, aim=(0, 0, 2.6), angle=26, blend=0.5); lamp("SPOT", (-7, 7, 9), 3600, 0.4, aim=(0, 0, 3), angle=24, blend=0.6)
    lamp("AREA", (-6, -5, 6), 330, 2.2, aim=(0, 0, 3.8)); lamp("AREA", (5, -3, 5), 170, 0.8, aim=(0, 0, 3.8))
    # A soft glow behind it that only shows in reflections: what the rings on the water catch.
    m = D.materials.new("glow"); m.use_nodes = True; n, link = m.node_tree.nodes, m.node_tree.links.new; n.clear()
    at, ball, e, o = n.new("ShaderNodeTexCoord"), n.new("ShaderNodeTexGradient"), n.new("ShaderNodeEmission"), n.new("ShaderNodeOutputMaterial"); ball.gradient_type = "QUADRATIC_SPHERE"
    link(at.outputs["Object"], ball.inputs[0]); link(ball.outputs["Fac"], e.inputs["Strength"]); link(e.outputs[0], o.inputs[0])
    bpy.ops.mesh.primitive_plane_add(size=2); glow = put(new(), m, (1, 20, 9.5), (rad(90), 0, 0), (17, 9, 1))
    glow.visible_camera = glow.visible_diffuse = glow.visible_volume_scatter = glow.visible_shadow = False
    haze(0.012, (60, 60, 24), (0, 0, 12.02), ahead=0.55)
    dust = mat("dust", 0.9, glow=2.5); motes = []
    for _ in range(90):
        bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=1, radius=random.uniform(0.004, 0.011)); motes.append((put(new(), dust), random.uniform(-5, 5), random.uniform(-4, 5), random.uniform(0.3, 8), random.uniform(0, 6)))
    def move_(t):
        for v, r in zip(pool.data.vertices, flat):
            v.co.z = 0.075 * sin(r * 3.2 - t * 15) * clamp((t * 15 + 3 - r) / 3) * math.exp(-r * 0.09) * (0.65 + 0.35 * sin(r * 0.9 - t * 5))
        pool.data.update()
        for o, x, y, z, p in motes: o.location = (x + 0.3 * sin(t * 2 + p), y + 0.2 * cos(t * 2 + p), z + t * 0.45)
        s = soft(t); a = mix(-0.55, 0.12, s); r = mix(6.2, 10.6, s)
        look((r * sin(a), -r * cos(a), mix(4.3, 5.6, s)), (mix(-0.5, -1.7, s), 0, mix(3.9, 2.35, s)), mix(42, 34, s), (0, -0.7, C), 2.4)
    return move_


def hourglass():
    sky(0.12, 0.05)
    brass = mat("brass", 0.5, 0.26, 1.0, dirt=0.35, scale=6, bump=0.05); dark = mat("wood", 0.03, 0.3, bump=0.12, scale=3, dirt=0.5, coat=0.6)
    cap = mat("keycap", 0.07, 0.35); pale = mat("pale keycap", 0.62, 0.5); mark = mat("mark", 0.85, 0.6); mark2 = mat("mark dark", 0.02, 0.6)
    glass = mat("glass", 1, 0.0); b = glass.node_tree.nodes["Principled BSDF"]; b.inputs["Transmission Weight"].default_value, b.inputs["IOR"].default_value = 1, 1.45
    box(mat("table", 0.02, 0.12, dirt=0.3, scale=2), (0, 0, -0.15), (80, 80, 0.3))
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
    box(mat("wall", 0.16, 0.9, dirt=0.25, scale=0.5), (0, 16, 10), (80, 0.3, 40)); lamp("SPOT", (0, 6, 1.2), 2600, 1.5, aim=(0, 16, 4.6), angle=95, blend=1)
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


move = {"fire": fire, "typewriter": typewriter, "office": office, "screens": screens, "city": city, "hourglass": hourglass, "microphone": microphone, "monolith": monolith}[shot]()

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
r.resolution_x, r.resolution_y, r.resolution_percentage = int(width), int(width) * 9 // 16, 100
scene.view_settings.view_transform, scene.view_settings.look = "AgX", "AgX - Medium High Contrast"
r.image_settings.file_format = "PNG"
span, _, step = which.partition(":")
first, last = (list(map(int, span.split("-"))) * 2)[:2]
for f in sorted({*range(first, last + 1, int(step or 1)), last}):
    r.filepath = str(Path(out).resolve() / f"{shot}-{f:03d}.png")
    if Path(r.filepath).exists(): continue
    move(f / (TOTAL - 1))
    began = time.time(); bpy.ops.render.render(write_still=True); print("TOOK", shot, f, round(time.time() - began, 1))
