"""How the tyre smoke is shaded. scene.py calls build(api) with its own names."""
import bpy
from mathutils import Vector

def dissolve(f, api):
    """(density eaten away, share of the rest still there) at page time f. smoke.py drops what is eaten from the files."""
    t = api["ease"]((f-api["LAUNCH"]-6)/50)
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
        sc.cycles.samples = min(full, 28) if f >= api["SPIN"] and left else full      # smoke is slow and denoises well, so fewer do
        sc.cycles.keyframe_insert("samples", frame=f+1+INTRO)
    sc.cycles.samples = full; sc.cycles.keyframe_insert("samples", frame=1); sc.cycles.keyframe_insert("samples", frame=INTRO)
    link(m("MULTIPLY", m("MAXIMUM", m("SUBTRACT", raw.outputs["Fac"], bite.outputs[0])), gain.outputs[0]), pv.inputs["Density"])
    pv.inputs["Anisotropy"].default_value = .25
    sm.cycles.volume_interpolation = "CUBIC"; sc.cycles.volume_bounces = 4      # more bounces wash the creases out
    # Brake light in smoke this bright clips to pink. So the real lamps skip the smoke, dimmer wide ones light it, and it is dyed red near them.
    others = bpy.data.collections.new("not smoke"); others.objects.link(api["smoke"]); others.collection_objects[0].light_linking.link_state = "EXCLUDE"
    only = bpy.data.collections.new("smoke only"); only.objects.link(api["smoke"])
    for o in [o for o in sc.objects if o.type == "LIGHT" and o.data in api["glows"]]:
        o.light_linking.receiver_collection = others
        l = o.data.copy(); l.size, l.color = .8, [c*.3 for c in l.color]; api["glows"].append(l)      # scene.py keys the energy
        o = o.copy(); o.data = l; sc.collection.objects.link(o); o.light_linking.receiver_collection = only
    tail = bpy.data.objects.new("brake light in smoke", None); sc.collection.objects.link(tail); tail.parent = api["body"]
    tail.location = Vector((0, api["WHEELBASE"]+1.5, .7))-api["PIVOT"]; tail.scale = 1.5, 1.4, 1.3
    at = new("ShaderNodeTexCoord"); at.object = tail; far = new("ShaderNodeVectorMath"); far.operation = "LENGTH"; link(at.outputs["Object"], far.inputs[0])
    near = new("ShaderNodeMapRange"); near.interpolation_type = "SMOOTHERSTEP"; link(far.outputs["Value"], near.inputs[0])
    near.inputs[2].default_value, near.inputs[4].default_value = 1, 0
    for f in range(N):
        near.inputs[3].default_value = .8*(1-api["ease"]((f-api["LAUNCH"]+1)/6)); near.inputs[3].keyframe_insert("default_value", frame=f+1+INTRO)
    dye = new("ShaderNodeMix"); dye.data_type = "RGBA"; link(near.outputs[0], dye.inputs["Factor"]); link(dye.outputs[2], pv.inputs["Color"])
    dye.inputs[6].default_value, dye.inputs[7].default_value = (.86, .865, .875, 1), (.80, .10, .07, 1)
    # The lamp and the camera are both overhead, which flattens the cloud. Two low lamps that touch only the smoke give its billows a lit and a dark side.
    for at, power, size, colour in (((-9, 6, 4.5), 800, 1.2, (1, .93, .84)), ((9, 9, 3), 160, 3, (.6, .75, 1))):
        l = bpy.data.lights.new("smoke rim", "AREA"); l.energy, l.size, l.color = power, size, colour
        o = bpy.data.objects.new("smoke rim", l); sc.collection.objects.link(o); o.location = at
        o.rotation_euler = (Vector((0, 3, .8))-o.location).to_track_quat("-Z", "Y").to_euler(); o.visible_camera = False
        o.light_linking.receiver_collection = only
