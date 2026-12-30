"""The page's last scene: the car pulls away down a wet night road. Run: blender -b --factory-startup -P outro.py -- OUTDIR [frame,frame,...|none]
Writes OUTDIR/frames/0001.png.. and OUTDIR/outro.blend when SAVE=1. PREVIEW and SAMPLES work as in scene.py.
The car, its materials, lamps and render settings come from scene.py; only the road, the trees and the motion are made here.
Frame f=0..N-1 is Blender frame f+1. Scrolling drives it, so distances are chosen for how they look per frame, not for real speeds."""
import bpy, os, runpy, sys, tempfile
import numpy as np
from math import exp, pi, radians, sin
from mathutils import Matrix, Vector

args = sys.argv[sys.argv.index("--")+1:]
OUT = os.path.abspath(args[0]); os.makedirs(OUT, exist_ok=True); N = 120
only = range(N) if len(args) < 2 else [] if args[1] == "none" else [int(x) for x in args[1].split(",")]
PAGE = [((c/255+.055)/1.055)**2.4 for c in (0x2b, 0x31, 0x3d)]            # page colour, linear

# scene.py wants a first tyre-mark map; a blank one saves computing the real ones.
tmp = tempfile.mkdtemp(); im = bpy.data.images.new("blank", 8, 8); im.file_format = "PNG"; im.filepath_raw = os.path.join(tmp, "mark_0001.png"); im.save()
os.environ["MARKS_DIR"] = tmp; os.environ["MODULES"] = "car_look"; os.environ.setdefault("SAMPLES", "96"); save = os.environ.pop("SAVE", None); scale = float(os.environ.pop("PREVIEW", 100))/100
sys.argv = sys.argv[:sys.argv.index("--")+1]+[tmp, "none"]
S = runpy.run_path(os.path.join(os.path.dirname(os.path.abspath(__file__)), "scene.py"))
sc, cam, car, body, wheels, glows, red = (S[k] for k in ("sc", "cam", "car", "body", "wheels", "glows", "red"))
mat, mesh, box, ease, mix, PIVOT, WHEELBASE, TYRE_R = (S[k] for k in ("mat", "mesh", "box", "ease", "mix", "PIVOT", "WHEELBASE", "TYRE_R"))

sc.render.resolution_x, sc.render.resolution_y = round(S["W"]*scale), round(S["H"]*scale)       # so PREVIEW=37.5 works
mine = {car, body, cam, *body.children_recursive, *car.children_recursive}
for o in list(sc.objects):
    if o not in mine: bpy.data.objects.remove(o)
for d in (car, body, cam, *wheels.values(), *glows, red.node_tree): d.animation_data_clear()
rng = np.random.default_rng(63)

# Road. The car keeps to the right lane; seen from behind, right is -x.
LANE, EDGE_R, EDGE_L, KERB_R, KERB_L = 1.85, -1.95, 5.6, -2.7, 6.4
FAR, NEAR = -420, 30
road = mat("road", (.05, .055, .06), .3); nt = road.node_tree; bsdf = nt.nodes["Principled BSDF"].inputs
def node(kind, **inputs):
    n = nt.nodes.new(kind)
    for k, v in inputs.items():
        s = n.inputs[k.replace("_", " ")]
        if isinstance(v, bpy.types.NodeSocket): nt.links.new(v, s)
        else: s.default_value = v
    return n
def math(op, a, b=0.0, c=0.0):
    n = nt.nodes.new("ShaderNodeMath"); n.operation = op
    for s, v in zip(n.inputs, (a, b, c)):
        if isinstance(v, bpy.types.NodeSocket): nt.links.new(v, s)
        else: s.default_value = v
    return n.outputs[0]
def ramp(v, lo, hi, a=0.0, b=1.0):
    n = nt.nodes.new("ShaderNodeMapRange"); n.interpolation_type = "SMOOTHSTEP"; nt.links.new(v, n.inputs[0])
    for i, x in enumerate((lo, hi, a, b)): n.inputs[i+1].default_value = x
    return n.outputs[0]
def noise(scale, detail=2.0, vector=None): return node("ShaderNodeTexNoise", Scale=scale, Detail=detail, Vector=vector or pos).outputs[0]
pos = node("ShaderNodeNewGeometry").outputs["Position"]
xyz = node("ShaderNodeSeparateXYZ", Vector=pos).outputs; X, Y = xyz[0], xyz[1]
stripe = lambda at, w=.12: math("LESS_THAN", math("ABSOLUTE", math("SUBTRACT", X, at)), w/2)
dash = math("LESS_THAN", math("FLOORED_MODULO", Y, 9), 3.2)
worn = ramp(noise(30, 6), .3, .5, .25, 1)
yellow = math("MULTIPLY", math("MULTIPLY", stripe(LANE), dash), worn)
white = math("MULTIPLY", math("MAXIMUM", stripe(EDGE_R), stripe(EDGE_L)), worn)
stones = math("MULTIPLY_ADD", ramp(noise(60, 4), .4, .64), 2.6, math("MULTIPLY_ADD", noise(1.2, 4), .5, .3))
def blend(factor, a, b):
    n = nt.nodes.new("ShaderNodeMix"); n.data_type = "RGBA"; rgba = [s for s in n.inputs if s.type == "RGBA"]
    nt.links.new(factor, n.inputs["Factor"])
    for s, v in zip(rgba, (a, b)):
        if isinstance(v, bpy.types.NodeSocket): nt.links.new(v, s)
        else: s.default_value = (*v, 1)
    return next(o for o in n.outputs if o.type == "RGBA")
grey = nt.nodes.new("ShaderNodeVectorMath"); grey.operation = "SCALE"; grey.inputs[0].default_value = (.010, .0125, .016); nt.links.new(stones, grey.inputs["Scale"])
# Damp asphalt everywhere: even, finely rough, so a lamp smears into one unbroken vertical streak below itself. Sparse shallow puddles lie flat and mirror.
low = noise(.42, 2.5, node("ShaderNodeMapping", Vector=pos, Scale=(1.5, .5, 1)).outputs[0])
gutter = math("MULTIPLY", ramp(X, KERB_R, KERB_R+1.1, 1, 0), .1)                # water runs to the kerb
low = math("ADD", low, gutter)
puddle, shore = ramp(low, .60, .612), ramp(low, .55, .605)
drowned = math("MULTIPLY_ADD", puddle, -.55, 1); yellow, white = math("MULTIPLY", yellow, drowned), math("MULTIPLY", white, drowned)
nt.links.new(blend(white, blend(yellow, blend(shore, grey.outputs[0], (.005, .006, .0075)), (.62, .36, .02)), (.55, .56, .58)), bsdf["Base Color"])
nt.links.new(math("MULTIPLY", math("SUBTRACT", 1, puddle), math("MULTIPLY_ADD", shore, -.06, .27)), bsdf["Roughness"])
bsdf["IOR"].default_value = 1.33
bump = node("ShaderNodeBump", Strength=math("MULTIPLY", math("SUBTRACT", 1, puddle), .35), Distance=.002, Height=noise(60, 4)); nt.links.new(bump.outputs[0], bsdf["Normal"])
def strip(name, x0, x1, z, material): return mesh(name, [(x0, NEAR, z), (x1, NEAR, z), (x1, FAR, z), (x0, FAR, z)], [(0, 3, 2, 1)], material)
strip("road", KERB_R, KERB_L, 0, road)
kerb = mat("kerb", (.16, .165, .17), .55); verge = mat("verge", (.006, .009, .007), .95)
for x, s in ((KERB_R, -1), (KERB_L, 1)):
    box("kerb", (x+s*.09, (FAR+NEAR)/2, .05), (.18, NEAR-FAR, .16), kerb)
    strip("verge", *sorted((x+s*.18, x+s*90)), .1, verge)
nt = kerb.node_tree; pos = node("ShaderNodeNewGeometry").outputs["Position"]          # cast in 1.2 m lengths
joint = ramp(math("PINGPONG", node("ShaderNodeSeparateXYZ", Vector=pos).outputs[1], .6), .006, .016, .25, 1)
tone = math("MULTIPLY", math("MULTIPLY", joint, math("MULTIPLY_ADD", noise(14, 6), .9, .5)), .15)
nt.links.new(node("ShaderNodeCombineColor", Red=tone, Green=tone, Blue=tone).outputs[0], nt.nodes["Principled BSDF"].inputs["Base Color"])
# One 5 m patch of rough grass, repeated along both kerbs.
B = 22000; root = np.stack([rng.uniform(0, 1, B)**1.5*7, rng.uniform(0, 5, B), np.zeros(B)], 1); turn = rng.uniform(0, 2*pi, B); tall = rng.gamma(5, .017, B)
side = np.stack([np.cos(turn), np.sin(turn), 0*turn], 1)*.007; lean = rng.normal(size=(B, 3))*.45*tall[:, None]; lean[:, 2] = tall
blades = np.stack([root-side, root+side, root+lean], 1).reshape(-1, 3)
patch = mesh("grass", blades.tolist(), np.arange(3*B).reshape(-1, 3).tolist(), mat("grass", (.018, .028, .018), .6))
for x, s in ((KERB_R-.18, -1), (KERB_L+.18, 1)):
    for i in range(34):
        o = bpy.data.objects.new("grass", patch.data); sc.collection.objects.link(o); o.location = (x, NEAR-5-5*i, .1); o.scale.x = s
bpy.data.objects.remove(patch)

# Street lamps, staggered left and right.
SPACING, HEIGHT = 30, 7.4
steel = mat("steel", (.03, .032, .036), .45); lamp = mat("lamp", (1, .62, .3), emit=300)
for i in range(-3, 13):                        # the ones behind the camera are what the boot lid reflects
    for s, x, shift in ((1, KERB_R-1.1, 0), (-1, KERB_L+1.1, SPACING/2)):
        y = -9-shift-i*SPACING
        post = box("post", (x, y, HEIGHT/2), (.13, .13, HEIGHT), steel, bevel=.05)
        box("arm", (x+s*.95, y, HEIGHT), (2.0, .09, .09), steel); box("head", (x+s*2.0, y, HEIGHT), (.75, .3, .12), steel, bevel=.04)
        box("lens", (x+s*2.0, y, HEIGHT-.075), (.6, .22, .03), lamp).visible_volume_scatter = False
        l = bpy.data.lights.new("lamp", "SPOT"); l.energy = 8000; l.color = (1, .8, .58); l.volume_factor = .42; l.spot_size = radians(108); l.spot_blend = 1; l.shadow_soft_size = .18
        o = bpy.data.objects.new("lamp", l); sc.collection.objects.link(o); o.location = (x+s*2.0, y, HEIGHT-.12); o.visible_glossy = False     # the road mirrors the lens you see, not this stand-in

# Trees: a few shapes, reused. Limbs are square tubes and leaves two folded halves; they are only ever seen dark against haze.
bark = mat("bark", (.02, .018, .016), .9); leaf = mat("leaf", (.016, .019, .011), .8)
def tree(i):
    v, f, k = [], [], []
    def limb(a, b, ra, rb):
        n = len(v)
        for p, r in ((a, ra), (b, rb)): v.extend([p+Vector((dx*r, dy*r, 0)) for dx, dy in ((-1, -1), (1, -1), (1, 1), (-1, 1))])
        f.extend([(n+j, n+(j+1) % 4, n+4+(j+1) % 4, n+4+j) for j in range(4)]); k.extend([0]*4)
    def grow(p, d, length, r, depth):
        d.z = max(d.z, .12)                    # no limb hangs to the ground
        q = p+d*length; limb(p, q, r, r*.65)
        if depth <= 2:
            for c in rng.normal(size=(170, 3)):
                c = q-d*length*rng.uniform(0, .9)+Vector(c)*.42; a = Vector(rng.normal(size=3)).normalized(); b = a.orthogonal().normalized(); u = a.cross(b)*.22; n = len(v); w = rng.uniform(.035, .065)
                v.extend(c+q_*w for q_ in (-a, a*1.15, b*.42-a*.45+u, b*.40+a*.35+u, -b*.42-a*.45+u, -b*.40+a*.35+u)); f.extend([(n, n+2, n+3, n+1), (n+1, n+5, n+4, n)]); k.extend([1, 1])
        if depth:
            for _ in range(3 if depth > 1 else 2+int(rng.integers(2))):
                grow(q, (d+Vector(rng.normal(size=3))*.55+Vector((0, 0, .25))).normalized(), length*rng.uniform(.62, .85), r*.6, depth-1)
    grow(Vector((0, 0, -.2)), Vector((0, 0, 1)), 2.9, .17, 5)
    o = mesh(f"tree{i}", v, f, bark); o.data.materials.append(leaf); o.data.polygons.foreach_set("material_index", k)
    bpy.data.objects.remove(o); return bpy.data.meshes[f"tree{i}"]
shapes = [tree(i) for i in range(4)]
for side in (-1, 1):
    y = 0
    while y > -330:
        y -= rng.uniform(4, 10); x = (KERB_R-rng.uniform(6, 16)) if side < 0 else (KERB_L+rng.uniform(6, 16))
        o = bpy.data.objects.new("tree", shapes[rng.integers(4)]); sc.collection.objects.link(o)
        o.location = (x, y, 0); o.rotation_euler.z = rng.uniform(0, 2*pi); o.scale = [rng.uniform(.75, 1.25)]*3

# Soft light seen only in the paint, so the black car keeps an outline between lamps.
shell = bpy.data.collections.new("shell")
for o in body.children_recursive: shell.objects.link(o)
for x, power in ((-5, 260), (5, 160)):
    l = bpy.data.lights.new("sheen", "AREA"); l.shape = "RECTANGLE"; l.size, l.size_y, l.energy = .8, 14, power; l.color = (.75, .86, 1); l.volume_factor = 0
    o = bpy.data.objects.new("sheen", l); sc.collection.objects.link(o); o.parent = car; o.location = (x, 5, 5); o.visible_diffuse = o.visible_camera = False; o.light_linking.receiver_collection = shell
    o.rotation_euler = (Vector((0, 3, .8))-o.location).to_track_quat("-Z", "Y").to_euler()

# The sky is the page colour, so distance fades into the page.
sc.world = bpy.data.worlds.new("night"); sc.world.use_nodes = True             # car_look.py bends scene.py's sky for its reflections
bg = sc.world.node_tree.nodes["Background"].inputs; bg[0].default_value = (*PAGE, 1); bg[1].default_value = 1

# Haze is a real volume, so it dims reflections as it dims what they show, and lamps draw their cones in it. Its own faint
# glow is set so that any depth of it, unlit, is exactly the page colour.
HAZE = 95                                      # metres for the scene to fade to 37%
air = bpy.data.materials.new("haze"); air.use_nodes = True; nt = air.node_tree; nt.nodes.clear()
fog = node("ShaderNodeVolumePrincipled", Color=(.9, .9, .9, 1), Density=1/HAZE, Anisotropy=.35, Emission_Strength=1/HAZE, Emission_Color=(*PAGE, 1))
nt.links.new(fog.outputs[0], nt.nodes.new("ShaderNodeOutputMaterial").inputs["Volume"])
box("haze", (0, (FAR+NEAR)/2, 9), (190, NEAR-FAR-2, 20), air)
sc.cycles.volume_bounces = 0; sc.cycles.denoising_prefilter = "FAST"     # the accurate one reads the grain of the haze as detail and keeps it
for o in body.children:                        # dipped beams as strong against the street lamps as real ones, thrown down the road through the haze
    if o.type == "LIGHT" and o.data.type == "SPOT": o.data.energy *= 2.5; o.data.volume_factor = 1.5
for l in glows: l.volume_factor = .12            # or braking floods the whole picture red
# Bloom round the lamps, then a fade that makes the top edge exactly the page colour.
nt = bpy.data.node_groups.new("grade", "CompositorNodeTree"); sc.compositing_node_group = nt
nt.interface.new_socket("Image", in_out="OUTPUT", socket_type="NodeSocketColor")
rl = nt.nodes.new("CompositorNodeRLayers")
glare = node("CompositorNodeGlare", Image=rl.outputs["Image"], Type="Bloom", Quality="High", Threshold=1.0, Strength=.3, Size=.55)
up = node("ShaderNodeSeparateXYZ", Vector=node("CompositorNodeImageCoordinates", Image=rl.outputs["Image"]).outputs["Normalized"]).outputs[1]
nt.links.new(blend(ramp(up, .55, .985), glare.outputs[0], PAGE), nt.nodes.new("NodeGroupOutput").inputs[0])

# Motion. s is metres travelled down the road (towards -y).
TAP, GO = (14, 36), 38                         # brake lamps on between these; then it leaves
def cam_s(f): return 24*(1-(1-min(f/104, 1))**1.9)
leave = np.linspace(0, 1, 1000); leave = np.cumsum([ease(u/.4)*(1-.5*ease((u-.7)/.3)) for u in leave]); leave /= leave[-1]
def gap(f):                                    # rear bumper to camera; grows by a steady share per frame, so the car shrinks evenly
    return (6.9-.45*ease((f-TAP[0])/24))*exp(2.65*np.interp((f-GO)/(N-1-GO), np.linspace(0, 1, 1000), leave))
def tilt(f):                                   # positive is nose down; firm springs, no rebound
    return radians(.45*ease((f-TAP[0])/9)*(1-ease((f-TAP[1]+4)/9))-.45*ease((f-GO)/14)*(1-.7*ease((f-80)/30)))
cam.data.lens, cam.data.shift_y, cam.data.clip_end = 35, .075, 1000
fps_keys = range(-1, N+1)                      # one spare at each end for motion blur
glow = red.node_tree.nodes["Principled BSDF"].inputs["Emission Strength"]; sc.render.motion_blur_shutter = .18
sc.frame_start, sc.frame_end = 1, N
for f in fps_keys:
    k = f+1; rear = -cam_s(f)-gap(f); y = rear-WHEELBASE-1.05
    car.location = (0, y, 0); car.rotation_euler = (0, 0, 0); body.rotation_euler.x = tilt(f)
    car.keyframe_insert("location", frame=k); body.keyframe_insert("rotation_euler", frame=k)
    for w in wheels.values(): w.rotation_euler.x = -y/TYRE_R; w.keyframe_insert("rotation_euler", frame=k)
    on = ease((f-TAP[0]+2)/4)*(1-ease((f-TAP[1])/4))
    glow.default_value = mix(2, 8, on)*exp(gap(f)/HAZE)*(1+max(gap(f)-7, 0)/2.5); # lamps cut through haze better than the grade lets them
    glow.keyframe_insert("default_value", frame=k)
    for b in glows: b.energy = mix(2, 14, on); b.keyframe_insert("energy", frame=k)
    cam.location = (0, -cam_s(f), mix(.85, 1.5, ease((f-30)/80))); cam.rotation_quaternion = Matrix(((-1, 0, 0), (0, 0, 1), (0, 1, 0))).to_quaternion()
    cam.keyframe_insert("location", frame=k); cam.keyframe_insert("rotation_quaternion", frame=k)

if live := os.environ.get("LIVE"):
    from live import dump
    dump(bpy, sc, cam, list(range(1, N+1)), [(*p, int(i % 3 == 0)) for i, p in enumerate(rng.uniform((KERB_R+.1, -46), (KERB_L-.1, -1), (620, 2)))], live)
if save:
    sc.frame_set(1); sc.render.filepath = "//frames/"
    for a in (a for s in bpy.data.screens for a in s.areas if a.type == "VIEW_3D"): a.spaces[0].region_3d.view_perspective = "CAMERA"
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(OUT, "outro.blend"))
for f in only:
    sc.frame_set(f+1); sc.render.filepath = os.path.join(OUT, "frames", f"{f+1:04d}.png"); bpy.ops.render.render(write_still=True)
