"""CLS burnout. Run: blender -b --factory-startup -P scene.py -- OUTDIR [frame,frame,...|none]
Writes OUTDIR/marks (tyre-mark maps), OUTDIR/page (what the web page needs), OUTDIR/frames, and OUTDIR/burnout.blend when SAVE=1.
Smoke is read from OUTDIR/smoke, baked by smoke.py. 
Time f=0 is the parked car. Before it the car drives in (plays by itself on the page); after it scrolling drives the burnout.
Blender frame = f+1+INTRO. Smoke and mark files are numbered f+1."""
import bpy, glob, json, math, os, sys
import numpy as np
from math import cos, sin, pi, radians
from mathutils import Matrix, Vector
from bpy_extras.object_utils import world_to_camera_view

args = sys.argv[sys.argv.index("--") + 1:]
OUT = os.path.abspath(args[0]); os.makedirs(OUT, exist_ok=True)
FPS, N = 30, 180
INTRO, SETTLE = 78, 12                 # frames of drive-in, the last few of them already stopped
ARRIVE_V, BRAKE = 15.5, 10.5           # m/s, m/s2
STOP_FRAMES = ARRIVE_V/BRAKE*FPS       # braking takes this long
FRAMES = list(range(-INTRO, 0)) + list(range(0, N-1, 2)) + [N-1]  # what gets rendered
SPIN, LAUNCH, CAM_STOP = 45, 112, 80   # rear wheels start, car leaves, camera is still
TALL = bool(os.environ.get("TALL"))     # upright frames for phones: same final picture, opening shot further back
W, H = (900, 1440) if TALL else (2560, 1440)
WHEELBASE, TRACK, TYRE_R, TYRE_W = 2.874, 1.61, 0.3326, 0.29
SMOKE_LO, SMOKE_SIZE = Vector((-5, -5.6, 0)), Vector((10, 12.4, 3.6))   # simulation box, shared with smoke.py
FRONT_AXLE_Y = -0.9                    # car faces -Y, which is down the page

only = FRAMES if len(args) < 2 else [] if args[1] == "none" else [int(x) for x in args[1].split(",")]
bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene

def mat(name, color, rough=0.5, emit=0.0, coat=0.0):
    m = bpy.data.materials.new(name); m.use_nodes = True
    b = m.node_tree.nodes["Principled BSDF"].inputs
    b["Base Color"].default_value = (*color, 1); b["Roughness"].default_value = rough
    b["Emission Color"].default_value = (*color, 1); b["Emission Strength"].default_value = emit
    b["Coat Weight"].default_value = coat
    return m

def mesh(name, verts, faces, material, parent=None, bevel=0.0):
    me = bpy.data.meshes.new(name); me.from_pydata(verts, [], faces); me.update()
    o = bpy.data.objects.new(name, me); sc.collection.objects.link(o)
    me.materials.append(material); o.parent = parent
    if bevel:
        b = o.modifiers.new("b", "BEVEL"); b.width = bevel; b.segments = 4
        for p in me.polygons: p.use_smooth = True
    return o

def box(name, c, s, material, parent=None, bevel=0.0):
    v = [(c[0]+x*s[0]/2, c[1]+y*s[1]/2, c[2]+z*s[2]/2) for x in (-1,1) for y in (-1,1) for z in (-1,1)]
    return mesh(name, v, [(0,1,3,2),(4,6,7,5),(0,4,5,1),(2,3,7,6),(0,2,6,4),(1,5,7,3)], material, parent, bevel)

ground = mat("ground", (0.16, 0.175, 0.185), 1.0)
ground.node_tree.nodes["Principled BSDF"].inputs["Specular IOR Level"].default_value = 0
RUBBER = 0.08                          # a full tyre mark reflects this share of what bare asphalt does

paint = mat("paint", (0.004, 0.004, 0.005), 0.16)
window = mat("window", (0.006, 0.007, 0.008), 0.05)
lens = mat("lens", (1, 1, 1), 0.02); lens.node_tree.nodes["Principled BSDF"].inputs["Transmission Weight"].default_value = 1
trim = mat("trim", (0.012, 0.012, 0.013), 0.5)
rubber = mat("rubber", (0.02, 0.02, 0.02), 0.85)
satin = mat("satin", (0.5, 0.51, 0.52), 0.3); rim = mat("rim", (0.16, 0.165, 0.17), 0.3)
for m in (satin, rim): m.node_tree.nodes["Principled BSDF"].inputs["Metallic"].default_value = 1
white = mat("white", (1, 1, 1), emit=5)
red = mat("red", (0.75, 0.012, 0.008), 0.15, emit=1.5)
LOOKUP = {"PAINT": paint, "GLASS": window, "TIRES": rubber, "RUBBER": rubber, "METAL_SATIN": satin, "METAL_CHROME": satin,
          "WHEELS_FACE": rim, "WHEELS_METAL": rim, "WHEELS_CHROME": satin, "BRAKES": satin, "Gar_alu": satin, "METAL_PIANO": window}

# The car's origin is the front axle on the ground, so yaw swings only the tail.
car = bpy.data.objects.new("car", None); sc.collection.objects.link(car)
body = bpy.data.objects.new("body", None); sc.collection.objects.link(body); body.parent = car
PIVOT = Vector((0, WHEELBASE/2, 0.35)); body.location = PIVOT     # pitches on its suspension
wheels = {}
for axle, y in (("f", 0.0), ("r", WHEELBASE)):
    for s in (-1, 1):
        w = bpy.data.objects.new("wheel", None); sc.collection.objects.link(w)
        w.parent = car; w.location = (s*TRACK/2, y, TYRE_R); wheels[axle, s] = w

bpy.ops.import_scene.gltf(filepath=os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "model", "cls63.glb"))
bpy.context.view_layer.update()
parts = [o for o in bpy.context.selected_objects if o.type == "MESH"]
def bounds(objs):
    v = [o.matrix_world @ p.co for o in objs for p in o.data.vertices]
    return Vector([min(p[i] for p in v) for i in range(3)]), Vector([max(p[i] for p in v) for i in range(3)])
tyres = [o for o in parts if "TIRES" in o.name]
mid = [sum(bounds([o]), Vector())/2 for o in tyres]
front_y, rear_y = max(c.y for c in mid), min(c.y for c in mid)
k = WHEELBASE/(front_y-rear_y)
# The file faces +Y at toy scale; turn it to face -Y at real size with the tyres on the ground.
fit = Matrix.Rotation(pi, 4, "Z") @ Matrix.Scale(k, 4) @ Matrix.Translation((0, -front_y, -bounds(tyres)[0].z))
for o in parts:
    o.data = o.data.copy(); o.data.transform(fit @ o.matrix_world); o.parent = None; o.matrix_world = Matrix()
for o in parts:
    lo, hi = bounds([o]); c = (lo+hi)/2; kind = o.data.materials[0].name.split(".")[0]
    spins = "TIRES" in o.name or "_wheel" in o.name or "_rotor" in o.name
    if spins:
        key = ("r" if c.y > WHEELBASE/2 else "f", 1 if c.x > 0 else -1); w = wheels[key]
        o.data.transform(Matrix.Translation(-Vector(w.location))); o.parent = w
    else: o.data.transform(Matrix.Translation(-PIVOT)); o.parent = body
    m = LOOKUP.get(kind, trim)
    if kind == "GLASS" and hi.y < 0.75: m = lens                 # head lamp and bumper lamp covers
    if o.name.startswith("Object030"): m = white                 # bumper LED blades
    if kind == "GLASS" and lo.y > WHEELBASE+0.35 and lo.z > .45 and hi.z < 1.0: m = red   # tail lamps
    o.data.materials[0] = m
    if kind == "LIGHTS":                                         # one mesh holds front and rear lamp internals
        o.data.materials.append(red)
        o.data.materials[0] = white
        for p in o.data.polygons: p.material_index = int(p.center.y > 0)
    o.name = "cls "+o.name

mesh("ground", [(-1500,-1500,0),(1500,-1500,0),(1500,1500,0),(-1500,1500,0)], [(0,1,2,3)], ground)
world = bpy.data.worlds.new("w"); sc.world = world; world.use_nodes = True
world.node_tree.nodes["Background"].inputs[0].default_value = (0.55, 0.7, 1, 1)
world.node_tree.nodes["Background"].inputs[1].default_value = 0.26
def area(loc, size, size_y, power, diffuse=False):
    l = bpy.data.lights.new("a", "AREA"); l.shape = "RECTANGLE"; l.size = size; l.size_y = size_y; l.energy = power
    o = bpy.data.objects.new("a", l); sc.collection.objects.link(o); o.location = loc
    o.visible_diffuse = diffuse          # reflections only, so the ground stays even
    o.rotation_euler = (Vector((0, 0.5, 0)) - Vector(loc)).to_track_quat("-Z", "Y").to_euler()
area((-14, 6, 9), 3, 16, 1500)         # long strip: gives black paint an edge to reflect
area((12, 10, 6), 2, 12, 700)
# One street lamp: the pool of light the burnout happens in.
pool = bpy.data.lights.new("pool", "SPOT"); pool.energy = 2600; pool.spot_size = radians(75); pool.spot_blend = 1; pool.shadow_soft_size = 0.6
po = bpy.data.objects.new("pool", pool); sc.collection.objects.link(po); po.location = (0, 1.2, 9)

cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam")); sc.collection.objects.link(cam)
cam.data.sensor_fit, cam.data.sensor_height, cam.data.lens = "VERTICAL", 20.25, 50; cam.data.clip_end = 3000; sc.camera = cam
cam.data.dof.use_dof = True; cam.data.dof.aperture_fstop = 1.2      # softens the far background; everything near the car stays sharp

# Lamps that light the road: two dipped beams, and the red glow behind the car.
for s in (-1, 1):
    b = bpy.data.lights.new("beam", "SPOT"); b.energy = 260; b.spot_size = radians(62); b.spot_blend = 1; b.shadow_soft_size = .06; b.color = (.93, .96, 1)
    o = bpy.data.objects.new("beam", b); sc.collection.objects.link(o); o.parent = body; o.location = Vector((s*.68, -.98, .66))-PIVOT
    o.rotation_euler = Vector((s*.06, -1, -.13)).to_track_quat("-Z", "Z").to_euler()
glows = []
for s in (-1, 1):
    b = bpy.data.lights.new("brake glow", "AREA"); b.size = .3; b.color = (1, .03, .015); glows.append(b)
    o = bpy.data.objects.new("brake glow", b); sc.collection.objects.link(o); o.parent = body; o.location = Vector((s*.72, WHEELBASE+1.22, .82))-PIVOT
    o.rotation_euler = Vector((s*.25, 1, -.35)).to_track_quat("-Z", "Z").to_euler(); o.visible_camera = o.visible_glossy = False

def ease(x): x = min(max(x, 0), 1); return x*x*x*(x*(6*x-15)+10)
def mix(a, b, t): return a + (b-a)*t

def pose(f):
    """(front axle y, yaw, rear wheel angle, front wheel angle) at a possibly fractional frame."""
    if f < 0:
        left = max(0, -f-SETTLE)/FPS; tb = STOP_FRAMES/FPS       # seconds until it stands still
        away = .5*BRAKE*min(left, tb)**2+ARRIVE_V*max(0, left-tb)
        return FRONT_AXLE_Y+away, 0, -away/TYRE_R, -away/TYRE_R
    t = max(0, f-LAUNCH)/FPS
    dist = 0.5*11*t*t + 0.55*ease((f-SPIN)/(LAUNCH+10-SPIN))     # creeps forward while it spins
    hold = ease((f-SPIN-4)/16)
    fishtail = sin(pi*min(t/1.15, 1))**2                         # straight again before it leaves the picture
    yaw = radians(4.2*hold*math.exp(-3*t)+8.5*fishtail)*sin((f-SPIN)*0.15)
    return FRONT_AXLE_Y-dist, yaw, max(0, f-SPIN)*1.15, dist/TYRE_R

def pitch(f):
    """Nose dive under braking with a small rebound, and squat on launch. Positive is nose down."""
    since_stop, braking = (f+SETTLE)/FPS, ease((f+SETTLE+STOP_FRAMES)/8)
    dive = braking if since_stop < 0 else math.exp(-16*since_stop)*cos(22*since_stop)*(1-ease((f+3)/3))
    return radians(.55*dive-.5*ease((f-LAUNCH)/6))

def contact(f, side):
    y, yaw, *_ = pose(f)
    return Vector((side*TRACK/2*cos(yaw)-WHEELBASE*sin(yaw), y+side*TRACK/2*sin(yaw)+WHEELBASE*cos(yaw), 0))

OPEN_EL, OPEN_D, OPEN_Z = (float(x) for x in os.environ.get("CAM", "7,20,1.9" if TALL else "6,14,1.75").split(","))   # opening shot: degrees up, distance, aim height
def set_camera(f):
    k = ease(f/CAM_STOP)
    az, el, d = radians(mix(38, 0, k)), radians(mix(OPEN_EL, 90, k)), mix(OPEN_D, 29.6, k)
    target = Vector((0, mix(0.6, 0, k), mix(OPEN_Z, 0, k)))
    away = Vector((-sin(az)*cos(el), -cos(az)*cos(el), sin(el)))
    right = Vector((cos(az), -sin(az), 0)); up = right.cross(-away)
    m = Matrix((right, up, away)).transposed().to_4x4(); m.translation = target+away*d
    cam.matrix_world = m

# Rubber left on the road, as a top-down map of the ground (x across, y along). Slipping tyres add to it a little at a
# time, so the spot where the car sits and swings goes black while the launch leaves two streaked bands.
MAP_LO, MAP_SIZE, PPM = (-1.7, -9.0), (3.4, 13.0), 200      # metres, metres, pixels per metre
PERIOD = 2.0                                                # streaks repeat this often along y, so the page can tile them
rng = np.random.default_rng(63)
def noise(n, waves, wrap):                                  # smooth 1D noise, values about -1..1
    k = rng.normal(size=waves+(0 if wrap else 1)); x = np.arange(n)/n*waves; i = x.astype(int); t = x-i; t = t*t*(3-2*t)
    return k[i]*(1-t)+k[(i+1) % len(k)]*t
U = 128                                                     # samples across 1.2 tyre widths
u = np.linspace(-.6, .6, U); ROWS = int(PERIOD*PPM)
tread = np.clip((.5-np.abs(u))/.05, 0, 1)*(.62+.5*(np.abs(u)*2)**3)         # shoulders press hardest
for g in (-.27, -.08, .1, .28): tread *= 1-.5*np.exp(-((u-g)/.018)**2)    # grooves
tread *= 1+.38*noise(U, 24, False)
streaks = np.stack([noise(ROWS, 7, True)*.38+noise(ROWS, 50, True)*.22 for _ in range(33)], 1)
streaks = np.stack([np.interp(np.linspace(0, 32, U), np.arange(33), r) for r in streaks])
speckle = rng.normal(size=(ROWS, U))*.34                    # stones the rubber misses
speckle_map = np.clip(rng.normal(size=(ROWS, ROWS))*.4, -.9, 1.5)
WEAR = np.clip(tread*(1+streaks+speckle), 0, None)

def mark_maps():
    """Yield the map (0 bare, 1 solid rubber) for each frame 0..N-1. Row 0 is the lowest y."""
    w, h = int(MAP_SIZE[0]*PPM), int(MAP_SIZE[1]*PPM); D = np.zeros((h, w)); STEPS = 24
    for f in range(N):
        for g in (f-1+(i+1)/STEPS for i in range(STEPS)):
            if g < SPIN: continue
            y, yaw, *_ = pose(g); travel = pose(g-1/STEPS)[0]-y
            for s in (-1, 1):
                p = contact(g, s); cx, cy = (p.x-MAP_LO[0])*PPM, (p.y-MAP_LO[1])*PPM
                i0, i1, j0, j1 = max(int(cx)-150, 0), int(cx)+150, int(cy)-110, int(cy)+240
                if j0 < 0: continue
                Y, X = np.mgrid[j0:min(j1, h), i0:min(i1, w)]; dx, dy = (X-cx)/PPM, (Y-cy)/PPM
                across, along = (dx*cos(yaw)+dy*sin(yaw))/TYRE_W, -dx*sin(yaw)+dy*cos(yaw)
                col = np.clip(((across+.6)/1.2*(U-1)), 0, U-1).astype(int)
                foot = np.clip((.15-np.abs(along))/.12, 0, 1)*WEAR[(Y % ROWS), col]*(np.abs(across) < .6)
                scrub = np.exp(-(np.abs(across)/.8)**2.4-((along-.02)/.34)**2)*(1+speckle_map[(Y % ROWS), X % ROWS])   # the tyre hops about while it spins
                haze = np.exp(-(across/1.0)**2-((along-.34)/.34)**2)        # dust and crumbs thrown behind the tyre
                D[j0:min(j1, h), i0:min(i1, w)] += foot*travel*(9+16*math.exp(-max(g-LAUNCH, 0)/9))+(scrub*.062+haze*.018)/STEPS*(g < LAUNCH+4)
        yield 1-np.exp(-D)

def save_grey(a, path, alpha=False):
    h, w = a.shape; im = bpy.data.images.new("tmp", w, h, alpha=alpha); im.colorspace_settings.name = "Non-Color"
    px = np.ones((h, w, 4), np.float32)
    if alpha: px[..., :3] = 0; px[..., 3] = a
    else: px[..., :3] = a[..., None]
    im.pixels.foreach_set(px.ravel()); im.file_format = "PNG"; im.filepath_raw = path; im.save(); bpy.data.images.remove(im)

os.makedirs(os.path.join(OUT, "marks"), exist_ok=True); os.makedirs(os.path.join(OUT, "page"), exist_ok=True)
MARKS_DIR = os.environ.get("MARKS_DIR")          # quick looks can reuse an earlier run's maps; computing them takes a minute
mark_path = lambda f: os.path.join(MARKS_DIR or os.path.join(OUT, "marks"), f"mark_{f+1:04d}.png")
if not MARKS_DIR:
    for f, rubber_map in enumerate(mark_maps()): save_grey(rubber_map, mark_path(f))

nt = ground.node_tree; N_, L_ = nt.nodes.new, nt.links.new
def math_node(op, a, b):
    n = N_("ShaderNodeMath"); n.operation = op
    for sock, v in zip(n.inputs, (a, b)):
        if isinstance(v, (int, float)): sock.default_value = v
        else: L_(v, sock)
    return n.outputs[0]
pos = N_("ShaderNodeNewGeometry").outputs["Position"]
mp = N_("ShaderNodeMapping"); L_(pos, mp.inputs[0])
mp.inputs["Location"].default_value = (-MAP_LO[0]/MAP_SIZE[0], -MAP_LO[1]/MAP_SIZE[1], 0); mp.inputs["Scale"].default_value = (1/MAP_SIZE[0], 1/MAP_SIZE[1], 1)
tex = N_("ShaderNodeTexImage"); tex.extension = "CLIP"; tex.interpolation = "Cubic"; L_(mp.outputs[0], tex.inputs[0])
tex.image = bpy.data.images.load(mark_path(0)); tex.image.colorspace_settings.name = "Non-Color"; tex.image.source = "SEQUENCE"
tex.image_user.frame_duration = N; tex.image_user.frame_start = 1+INTRO; tex.image_user.use_auto_refresh = True
# Asphalt grain, fading out towards the bottom of the last frame where the page's flat colour takes over.
grain = 0
for scale, amount in ((130, .9), (45, .8), (9, .16), (.8, .08)):
    n = N_("ShaderNodeTexNoise"); n.inputs["Scale"].default_value = scale; L_(pos, n.inputs["Vector"])
    grain = math_node("ADD", math_node("MULTIPLY", math_node("SUBTRACT", n.outputs[0], .5), amount*2), grain)
xyz = N_("ShaderNodeSeparateXYZ"); L_(pos, xyz.inputs[0])
fade = N_("ShaderNodeMapRange"); fade.interpolation_type = "SMOOTHSTEP"; L_(xyz.outputs[1], fade.inputs[0])
fade.inputs[1].default_value, fade.inputs[2].default_value = -4.6, -1.5
bright = math_node("ADD", 1, math_node("MULTIPLY", grain, fade.outputs[0]))
# Yellow parking bays, open at the back where the car drives in. Paint is worn thin over the stones.
BAY, FRONT, BACK, LINE = 2.8, -2.35, 3.35, 0.11
def between(v, lo, hi): return math_node("MULTIPLY", math_node("GREATER_THAN", v, lo), math_node("LESS_THAN", v, hi))
X_, Y_ = xyz.outputs[0], xyz.outputs[1]
dividers = math_node("MULTIPLY", math_node("GREATER_THAN", math_node("PINGPONG", X_, BAY/2), BAY/2-LINE/2), between(Y_, FRONT, BACK))
paint_mask = math_node("MULTIPLY", math_node("MAXIMUM", dividers, between(Y_, FRONT-LINE, FRONT)), between(X_, -4.5*BAY-LINE/2, 4.5*BAY+LINE/2))
def patchy(scale, lo, hi):
    n = N_("ShaderNodeTexNoise"); n.inputs["Scale"].default_value = scale; n.inputs["Detail"].default_value = 6; L_(pos, n.inputs["Vector"])
    r_ = N_("ShaderNodeMapRange"); L_(n.outputs[0], r_.inputs[0]); r_.inputs[1].default_value, r_.inputs[2].default_value = lo, hi; return r_.outputs[0]
paint_mask = math_node("MULTIPLY", paint_mask, math_node("MULTIPLY", patchy(38, .30, .46), math_node("ADD", .55, math_node("MULTIPLY", .45, patchy(2.2, .35, .6)))))
surface = N_("ShaderNodeMix"); surface.data_type = "RGBA"; L_(paint_mask, surface.inputs["Factor"])
colour = [i for i in surface.inputs if i.type == "RGBA"]; colour[0].default_value = (0.16, 0.175, 0.185, 1); colour[1].default_value = (0.80, 0.47, 0.025, 1)
shade = math_node("MULTIPLY", bright, math_node("SUBTRACT", 1, math_node("MULTIPLY", tex.outputs[0], 1-RUBBER)))
vm = N_("ShaderNodeVectorMath"); vm.operation = "SCALE"; L_(next(o for o in surface.outputs if o.type == "RGBA"), vm.inputs[0]); L_(shade, vm.inputs["Scale"])
L_(vm.outputs[0], nt.nodes["Principled BSDF"].inputs["Base Color"])

r = sc.render
r.resolution_x, r.resolution_y, r.resolution_percentage = W, H, int(os.environ.get("PREVIEW", 100))   # PREVIEW=35 for quick looks
r.image_settings.file_format = "PNG"; r.use_persistent_data = True
sc.view_settings.view_transform = "Standard"
r.engine = "CYCLES"; sc.cycles.samples = int(os.environ.get("SAMPLES", 96)); sc.cycles.use_denoising = True
prefs = bpy.context.preferences.addons["cycles"].preferences
prefs.compute_device_type = "OPTIX"; prefs.get_devices()
for dev in prefs.devices: dev.use = dev.type == "OPTIX"
sc.cycles.device = "GPU"

r.use_motion_blur = True; r.motion_blur_shutter = 0.3

# What the page needs to carry the marks on: where they leave the last frame, and one repeat of their texture.
set_camera(N); bpy.context.view_layer.update()
def project(p): c = world_to_camera_view(sc, cam, p); return c.x*1600, (1-c.y)*900
a, b = project(Vector((0, 0, 0))), project(Vector((1, 0, 0)))
assert abs(a[0]-800) < .1 and abs(a[1]-450) < .1, "final camera is not centred overhead"
assert contact(N, 1).y+1.1 < -6.2, "car is still in the last frame"
if not MARKS_DIR:
    TILE_W = 0.36
    i0 = round((TRACK/2-TILE_W/2-MAP_LO[0])*PPM); j0 = round((-8.0-MAP_LO[1])*PPM)
    band = rubber_map[j0:j0+ROWS, i0:i0+round(TILE_W*PPM)]
    assert band.max() > .6 and band[:, 0].max() < .05, "the marks do not run straight off the map"
    srgb = lambda x: np.where(x > .0031308, 1.055*np.maximum(x, 1e-9)**(1/2.4)-.055, 12.92*x)
    PAGE = 0.7*0.26*0.175                  # green of unlit ground: world colour * strength * albedo
    save_grey(1-srgb(PAGE*(1-band*(1-RUBBER)))/srgb(np.array(PAGE)), os.path.join(OUT, "page", "mark.png"), alpha=True)
    json.dump({"frames": [f+1+INTRO for f in FRAMES], "intro": INTRO, "fps": FPS, "viewBox": [1600, 900], "metre": round(b[0]-a[0], 3), "track": TRACK, "tyre": TYRE_W,
               "tile": [TILE_W, PERIOD]}, open(os.path.join(OUT, "page", "marks.json"), "w"))

smoke_files = sorted(glob.glob(os.path.join(OUT, "smoke", "smoke_*.vdb")))
if smoke_files:
    vol = bpy.data.volumes.new("smoke"); smoke = bpy.data.objects.new("smoke", vol); sc.collection.objects.link(smoke)
    sm = bpy.data.materials.new("smoke"); sm.use_nodes = True; nt = sm.node_tree; nt.nodes.clear()
    pv = nt.nodes.new("ShaderNodeVolumePrincipled"); nt.links.new(pv.outputs[0], nt.nodes.new("ShaderNodeOutputMaterial").inputs["Volume"])
    pv.inputs["Color"].default_value = (0.95, 0.955, 0.96, 1); pv.inputs["Anisotropy"].default_value = 0.2
    vol.materials.append(sm); sc.cycles.volume_bounces = 4
    vol.filepath = smoke_files[0]; vol.is_sequence = True; vol.sequence_mode = "CLIP"
    first = int(smoke_files[0][-8:-4]); vol.frame_start, vol.frame_offset, vol.frame_duration = first+INTRO, first-1, len(smoke_files)
    smoke.location = SMOKE_LO          # files are in metres from the box corner
SMOKE_DENSITY = 16

# Each of these adds its own part of the scene through build(api), where api is this file's names. MODULES=a,b limits them.
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); sys.dont_write_bytecode = True
for name in os.environ.get("MODULES", "car_look,env_far,env_lot,env_trees,smoke_look").split(","):
    if os.path.exists(os.path.join(sys.path[0], name+".py")): __import__(name).build(globals())

# Everything is keyed on every frame, so burnout.blend plays exactly what gets rendered.
bpy.context.preferences.edit.keyframe_new_interpolation_type = "LINEAR"
cam.rotation_mode = "QUATERNION"; glow = red.node_tree.nodes["Principled BSDF"].inputs["Emission Strength"]
sc.render.fps, sc.frame_start, sc.frame_end = FPS, 1, N+INTRO
for f in range(-INTRO, N):
    y, yaw, rear, front = pose(f); k = f+1+INTRO
    body.rotation_euler.x = pitch(f); body.keyframe_insert("rotation_euler", frame=k)
    car.location = (0, y, 0); car.rotation_euler.z = yaw
    car.keyframe_insert("location", frame=k); car.keyframe_insert("rotation_euler", frame=k)
    for (axle, _), w in wheels.items():
        w.rotation_euler.x = rear if axle == "r" else front; w.keyframe_insert("rotation_euler", frame=k)
    braking = -SETTLE-STOP_FRAMES < f < LAUNCH      # on from the first touch of the pedal until the launch
    for b in glows: b.energy = 20 if braking else 2; b.keyframe_insert("energy", frame=k)
    glow.default_value = 9 if braking else 1.5; glow.keyframe_insert("default_value", frame=k)
    set_camera(f); cam.keyframe_insert("location", frame=k); cam.keyframe_insert("rotation_quaternion", frame=k)
    cam.data.dof.focus_distance = (cam.matrix_world.translation-Vector((0, .4, .6*(1-ease(f/CAM_STOP))))).length; cam.data.dof.keyframe_insert("focus_distance", frame=k)
    if smoke_files and f >= 0:         # clears before the last frame, where the page takes over
        d = pv.inputs["Density"]; d.default_value = SMOKE_DENSITY*(1-ease((f-LAUNCH-18)/42)); d.keyframe_insert("default_value", frame=k)

if os.environ.get("SAVE"):
    sc.frame_set(1); r.filepath = "//frames/"
    for screen in bpy.data.screens:
        for area_ in screen.areas:
            if area_.type == "VIEW_3D": area_.spaces[0].shading.type = "MATERIAL"; area_.spaces[0].region_3d.view_perspective = "CAMERA"
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(OUT, "burnout.blend"))
    bpy.ops.file.make_paths_relative(); bpy.ops.wm.save_mainfile()
assert all(abs(a-b) < 1e-6 for a, b in zip(pose(-1e-9), pose(0))) and abs(pitch(-1)) < 2e-4, "the drive-in must end exactly where the burnout starts"
for f in only:
    sc.frame_set(f+1+INTRO); r.filepath = os.path.join(OUT, "frames_tall" if TALL else "frames", f"{f+1+INTRO:04d}.png")
    bpy.ops.render.render(write_still=True)
