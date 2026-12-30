"""Where the car goes when it leaves: a lamp-lit exit road beyond the front of the lot, seen from the low camera at the launch. scene.py calls build(api) after env_trees.
Nothing here may change the light on the lot, because the page continues the lot's plain ground colour."""
import bpy
import numpy as np
from math import pi, radians
from mathutils import Vector

NEAR, FAR, EDGE = -17, -120, 4.2           # where it starts and ends, and half its width

def build(api):
    sc, mat, mesh, box = (api[k] for k in ("sc", "mat", "mesh", "box")); rng = np.random.default_rng(21); before = set(bpy.data.objects)
    def put(name, loc, turn=0, size=1):
        o = bpy.data.objects.new(name, bpy.data.meshes[name]); sc.collection.objects.link(o); o.location = loc; o.rotation_euler.z = turn; o.scale = (size,)*3
    soil, concrete, steel = (bpy.data.materials[n] for n in ("soil", "lot concrete", "lot steel"))
    lens = mat("street lens", (1, .80, .55), emit=26); lens.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (0, 0, 0, 1)
    paint = mat("street paint", (.5, .5, .48), .8)
    for s in (-1, 1):
        x0, x1 = sorted((s*(EDGE+.15), s*70)); mesh("street soil", [(x0, FAR, .1), (x1, FAR, .1), (x1, NEAR, .1), (x0, NEAR, .1)], [(0, 1, 2, 3)], soil)
        box("street kerb", (s*(EDGE+.07), (NEAR+FAR)/2, .06), (.15, NEAR-FAR, .13), concrete); box("street kerb", (s*(EDGE+33), NEAR, .06), (66, .15, .13), concrete)
        for i, y in enumerate(np.arange(NEAR-5, FAR, -13)):
            y -= 6.5*(s > 0); x = s*(EDGE+.8); head = s*(EDGE-1.1)
            box("street post", (x, y, 3.5), (.11, .11, 7), steel); box("street arm", ((x+head)/2, y, 6.97), (abs(x-head), .06, .06), steel); box("street lens", (head, y, 6.92), (.6, .2, .03), lens)
            l = bpy.data.lights.new("street lamp", "SPOT"); l.energy = 900; l.color = (1, .76, .5); l.spot_size = radians(70 if y < -26 else 52); l.spot_blend = 1; l.shadow_soft_size = .15
            o = bpy.data.objects.new("street lamp", l); sc.collection.objects.link(o); o.location = (head, y, 6.85); o.rotation_euler = Vector((-s*.05, -.12, -1)).to_track_quat("-Z", "Y").to_euler(); o.visible_glossy = False
        for y in np.arange(NEAR-3, FAR, -5.5):
            kind = ("maple", "rowan", "cherry", "birch")[rng.integers(4)]; at = (s*(EDGE+rng.uniform(4, 6.5)), y+rng.uniform(-1.5, 1.5), .08); turn, size = rng.uniform(0, 2*pi), rng.uniform(.85, 1.2)
            for part in ("wood", "leaves"): put(f"{kind} {part}", at, turn, size)
        for x in np.arange(EDGE+3, 46, 6):                      # a belt along the front, so the lot has an edge there
            kind = ("maple", "rowan", "cherry", "birch")[rng.integers(4)]; at = (s*(x+rng.uniform(-1, 1)), NEAR-rng.uniform(4, 7), .08); turn, size = rng.uniform(0, 2*pi), rng.uniform(.8, 1.1)
            for part in ("wood", "leaves"): put(f"{kind} {part}", at, turn, size)
        for x in np.arange(EDGE+1.4, 46, 1.6): put("hedge", (s*x, NEAR-1.3, .1), pi*rng.integers(2), rng.uniform(.96, 1.05))
    for y in np.arange(NEAR-1, FAR, -6): box("street dash", (0, y-1.2, .004), (.12, 2.4, .004), paint)
    for o in set(bpy.data.objects)-before:
        if o.type == "MESH": o.visible_diffuse = False          # nor may it hide the sky from the lot
