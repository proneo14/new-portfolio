"""How the tyre smoke is shaded. scene.py calls build(api) with its own names."""
import bpy
from mathutils import Vector

def dissolve(f, api):
    """(density eaten away, share of the rest still there) at page time f. smoke.py drops what is eaten from the files."""
    t = api["ease"]((f-api["LAUNCH"]-6)/53)
    return .025+.075*t, 1-t

def build(api):
    if not api["smoke_files"]: return
    sc, sm, pv, INTRO, N = (api[k] for k in ("sc", "sm", "pv", "INTRO", "N"))
    nt = sm.node_tree; new, link = nt.nodes.new, nt.links.new
    def m(op, a, b=0):
        n = new("ShaderNodeMath"); n.operation = op
        for s, v in zip(n.inputs, (a, b)):
            if isinstance(v, (int, float)): s.default_value = v
            else: link(v, s)
        return n.outputs[0]
    pv.inputs["Density Attribute"].default_value = ""          # the curve below reads the grid itself
    raw = new("ShaderNodeAttribute"); raw.attribute_name = "density"
    # Dissolving eats the thin parts first, so the cloud breaks into wisps instead of fading like a picture.
    bite, gain = new("ShaderNodeValue"), new("ShaderNodeValue")
    full = sc.cycles.samples
    for f in range(N):
        eaten, left = dissolve(f, api); bite.outputs[0].default_value, gain.outputs[0].default_value = eaten, 30*left
        for n in (bite, gain): n.outputs[0].keyframe_insert("default_value", frame=f+1+INTRO)
        sc.cycles.samples = min(full, 40) if f >= api["SPIN"] and left else full      # smoke is slow and denoises well: twice as fast, same picture
        sc.cycles.keyframe_insert("samples", frame=f+1+INTRO)
    sc.cycles.samples = full; sc.cycles.keyframe_insert("samples", frame=1); sc.cycles.keyframe_insert("samples", frame=INTRO)
    link(m("MULTIPLY", m("MAXIMUM", m("SUBTRACT", raw.outputs["Fac"], bite.outputs[0])), gain.outputs[0]), pv.inputs["Density"])
    pv.inputs["Color"].default_value = (.86, .865, .875, 1); pv.inputs["Anisotropy"].default_value = .25
    sm.cycles.volume_interpolation = "CUBIC"; sc.cycles.volume_bounces = 4      # more bounces wash the creases out
    for b in api["glows"]: b.size = .8         # a small lamp inside smoke shows as a detached red ball
    # The lamp and the camera are both overhead, which flattens the cloud. Two low lamps that touch only the smoke give its billows a lit and a dark side.
    only = bpy.data.collections.new("smoke only"); only.objects.link(api["smoke"])
    for at, power, size, colour in (((-9, 6, 4.5), 800, 1.2, (1, .93, .84)), ((9, 9, 3), 160, 3, (.6, .75, 1))):
        l = bpy.data.lights.new("smoke rim", "AREA"); l.energy, l.size, l.color = power, size, colour
        o = bpy.data.objects.new("smoke rim", l); sc.collection.objects.link(o); o.location = at
        o.rotation_euler = (Vector((0, 3, .8))-o.location).to_track_quat("-Z", "Y").to_euler(); o.visible_camera = False
        o.light_linking.receiver_collection = only
