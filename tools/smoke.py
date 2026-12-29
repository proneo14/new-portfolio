"""Bake the tyre smoke. Run: blender -b --factory-startup -P smoke.py -- OUTDIR none
Writes OUTDIR/smoke/smoke_####.vdb (density only). SMOKE_RES sets the detail (noise doubles it), SMOKE_CACHE where the big raw bake goes."""
import bpy, glob, os, random, runpy, sys
import openvdb
from mathutils import Matrix, Vector
os.environ["MODULES"] = ""        # nothing but the car matters here
g = runpy.run_path(os.path.join(os.path.dirname(os.path.abspath(__file__)), "scene.py"))
from smoke_look import dissolve     # scene.py put this folder on the path
sc, N, SPIN, LAUNCH, WB = bpy.context.scene, g["N"], g["SPIN"], g["LAUNCH"], g["WHEELBASE"]
FIRST, LAST = SPIN, LAUNCH+61      # no smoke before, fully faded after
sc.frame_start, sc.frame_end, sc.render.fps = FIRST, LAST, g["FPS"]     # page frame f is Blender frame f+1

def cube(name, c, size):
    bpy.ops.mesh.primitive_cube_add(size=1, location=c); o = bpy.context.object; o.name = name; o.scale = size
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True); return o

for s in (-1, 1):
    e = cube("emit", (0, 0, 0), (0.36, 0.5, 0.26))
    m = e.modifiers.new("f", "FLUID"); m.fluid_type = "FLOW"; fl = m.flow_settings
    fl.flow_type, fl.flow_behavior = "SMOKE", "INFLOW"; fl.density, fl.temperature = 1, 1.6; fl.subframes = 2
    fl.use_initial_velocity = True; rnd = random.Random(s)
    for f in range(SPIN, LAUNCH+15, 3):       # thrown back and outwards, in uneven puffs
        k = rnd.uniform(.55, 1.35)*g["mix"](.6, 1, g["ease"]((f-SPIN)/16)); up = g["mix"](.4, 1, g["ease"]((f-SPIN)/30))      # first wisps, then the full cloud
        fl.velocity_coord = (s*3.7*rnd.uniform(-.1, 1.6), 4.5*k, 1.5*rnd.uniform(.4, 1.8)); fl.density = .9*up*up*rnd.uniform(.6, 1.3)
        fl.keyframe_insert("velocity_coord", frame=f+1); fl.keyframe_insert("density", frame=f+1)
    for f in range(SPIN, N):
        p = g["contact"](f, s); e.location = (p.x, p.y+0.25, 0.16); e.keyframe_insert("location", frame=f+1)
    for f, on in ((0, False), (SPIN+3, True), (LAUNCH+14, False)):
        fl.use_inflow = on; fl.keyframe_insert("use_inflow", frame=f+1)
body = cube("body", (0, 0, 0), (1.62, 4.7, 0.95))
body.data.transform(Matrix.Translation((0, WB/2+0.05, 0.75)))
m = body.modifiers.new("f", "FLUID"); m.fluid_type = "EFFECTOR"; m.effector_settings.effector_type = "COLLISION"; m.effector_settings.subframes = 2
for f in range(N):
    y, yaw, *_ = g["pose"](f); body.location.y = y; body.rotation_euler.z = yaw
    body.keyframe_insert("location", frame=f+1); body.keyframe_insert("rotation_euler", frame=f+1)

# Slow gusts, so the two plumes lean, fold into each other and never match.
bpy.ops.object.effector_add(type="TURBULENCE", location=(1.3, 2, 1)); t = bpy.context.object.field
t.strength, t.size, t.noise, t.flow = 2, 1.6, 1, 0; t.seed = 7
bpy.ops.object.effector_add(type="WIND", rotation=(-1.5708, 0, 0)); w = bpy.context.object.field; w.strength, w.flow = .12, 0     # a light breeze up the picture keeps the bonnet clear

lo, size = g["SMOKE_LO"], g["SMOKE_SIZE"]
d = cube("domain", lo+size/2, size)
m = d.modifiers.new("f", "FLUID"); m.fluid_type = "DOMAIN"; ds = m.domain_settings
ds.domain_type = "GAS"; ds.resolution_max = int(os.environ.get("SMOKE_RES", 136)); ds.use_adaptive_domain = False   # the files store no position, so keep the box fixed
ds.use_collision_border_bottom = True
ds.alpha, ds.beta, ds.vorticity = 0.4, 0.8, 0.35
ds.use_noise = True; ds.noise_scale, ds.noise_strength, ds.noise_pos_scale, ds.noise_time_anim = 2, 1.2, 1.6, .12
ds.use_dissolve_smoke = True; ds.dissolve_speed = 75; ds.use_dissolve_smoke_log = True
ds.cache_type = "ALL"; ds.cache_data_format = "OPENVDB"; ds.cache_frame_start, ds.cache_frame_end = FIRST, LAST
ds.cache_directory = os.path.abspath(os.environ["SMOKE_CACHE"])
bpy.context.view_layer.objects.active = d; d.select_set(True)
print("BAKE", bpy.ops.fluid.bake_all())

out = os.path.join(g["OUT"], "smoke"); os.makedirs(out, exist_ok=True)
raw = sorted(glob.glob(os.path.join(ds.cache_directory, "noise", "*.vdb"))); assert len(raw) == LAST-FIRST+1, len(raw)
for path in raw:                              # keep density alone, as half floats, in steps that compress well, without what smoke_look.py hides anyway
    d = openvdb.read(path, "density_noise"); d.name = "density"; d.prune(0.0); d.saveFloatAsHalf = True
    low = dissolve(int(path[-8:-4])-1, g)[0]; d.mapOn(lambda v: round(v*64)/64 if v > low else 0.0); d.prune(0.0)
    openvdb.write(os.path.join(out, "smoke_"+os.path.basename(path)[-8:]), grids=[d])
print("KEPT", sum(os.path.getsize(x) for x in glob.glob(os.path.join(out, "*.vdb")))//2**20, "MB")
