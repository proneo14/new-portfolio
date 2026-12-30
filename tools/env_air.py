"""Night air and lens: thin haze that shows the light cones, glare round bright lamps and a little contrast. scene.py calls build(api) last, once every lamp exists.
The haze and the contrast are gone by the last frame, because the page continues that picture in a flat colour."""
import bpy
from math import radians
from mathutils import Vector

DENSITY = .004                          # share of the light scattered per metre
PAGE = (0.0242, 0.0331, 0.0467)         # #2b313d in linear light: the contrast turns around it, so open ground keeps its colour

def lens(sc):
    """Glare and contrast in the compositor. Returns the contrast's value: 1 changes nothing."""
    nt = bpy.data.node_groups.new("lens", "CompositorNodeTree"); sc.compositing_node_group = nt
    nt.interface.new_socket("Image", in_out="OUTPUT", socket_type="NodeSocketColor")
    def node(kind, *inputs, **named):
        n = nt.nodes.new(kind)
        for k, v in [*enumerate(inputs), *named.items()]:
            s = n.inputs[k]
            if isinstance(v, bpy.types.NodeSocket): nt.links.new(v, s)
            else: s.default_value = v
        return n
    layer = node("CompositorNodeRLayers"); picture = layer.outputs["Image"]
    def glare(source, **named): return node("CompositorNodeGlare", source, Quality="High", Clamp=True, **named).outputs
    def maths(op, a, b): n = node("ShaderNodeVectorMath", a, b); n.operation = op; return n.outputs[0]
    # A small star on the car's own headlamps only, picked out by material. Its length counts in pixels and is set for 1440p.
    lamps = maths("MULTIPLY", picture, layer.outputs["Material Index"])
    star = glare(lamps, Type="Streaks", Threshold=6.0, Maximum=30.0, Strength=.12, Streaks=6, Iterations=4, Fade=.94, **{"Streaks Angle": radians(15), "Color Modulation": 0.0})["Glare"]
    # A soft round glow on everything bright. The cap keeps a single sparkling pixel from flashing.
    picture = maths("ADD", glare(picture, Type="Fog Glow", Threshold=.9, Maximum=14.0, Strength=3.0, Size=.45)["Image"], star)
    power = node("ShaderNodeValue").outputs[0]
    for op, by in (("DIVIDE", PAGE), ("POWER", power), ("MULTIPLY", PAGE)): picture = maths(op, picture, by)
    nt.links.new(picture, nt.nodes.new("NodeGroupOutput").inputs[0])
    return power

def build(api):
    sc, body, PIVOT, WHEELBASE, INTRO, N, LAUNCH, SPIN, ease, mix = (api[k] for k in "sc body PIVOT WHEELBASE INTRO N LAUNCH SPIN ease mix".split())
    key = lambda owner, path, f: owner.keyframe_insert(path, frame=f+1+INTRO)

    # One even volume over the whole lot, starting below the ground so that its floor is never seen. It is cut in two in front of the car:
    # where haze and tyre smoke overlap Cycles lights the smoke as if it were haze, so the back part has to be gone before the wheels spin.
    def volume(name, y0, y1):
        m = bpy.data.materials.new(name); m.use_nodes = True; nt = m.node_tree; nt.nodes.clear()
        s = nt.nodes.new("ShaderNodeVolumeScatter"); s.inputs["Color"].default_value = (1, 1, 1, 1); s.inputs["Anisotropy"].default_value = .3
        seen = nt.nodes.new("ShaderNodeMixShader"); nt.links.new(nt.nodes.new("ShaderNodeLightPath").outputs["Is Camera Ray"], seen.inputs[0]); nt.links.new(s.outputs[0], seen.inputs[2])
        nt.links.new(seen.outputs[0], nt.nodes.new("ShaderNodeOutputMaterial").inputs["Volume"])
        o = api["box"](name, (5, (y0+y1)/2, 4.9), (44, y1-y0, 10.2), m); o.visible_shadow = o.visible_diffuse = o.visible_glossy = o.visible_transmission = False; return o, s.inputs["Density"]
    air = volume("haze back", -2.4, 28), volume("haze front", -16, -2.401)
    sc.world.cycles_visibility.scatter = False           # the sky would only turn it milky
    # No lamp of the scene lights the haze, only the twins below, so the shafts can be tuned without changing the ground.
    others = bpy.data.collections.new("not haze")
    for o in [o for o in sc.objects if o.type == "LIGHT"]:
        c = o.light_linking.receiver_collection
        if c is None: c = o.light_linking.receiver_collection = others
        elif not any(x.light_linking.link_state == "EXCLUDE" for x in c.collection_objects): continue      # lists what it lights, so the haze is out already
        for haze, _ in air:
            if haze.name not in c.objects: c.objects.link(haze); c.collection_objects[-1].light_linking.link_state = "EXCLUDE"
    only = bpy.data.collections.new("haze only"); clear = bpy.data.collections.new("casts no shadow in haze")      # shadows in the shafts cost time and noise
    for haze, _ in air: only.objects.link(haze); clear.objects.link(haze)
    def lamp(at, aim, power, angle, colour, rise, end, parent=None):
        """`rise` is the distance over which the shaft fades in, so it never starts as a hard cone in front of the car. It has faded out again at `end`."""
        l = bpy.data.lights.new("haze lamp", "SPOT"); l.energy = power; l.spot_size = radians(angle); l.spot_blend = 1; l.shadow_soft_size = .1; l.color = colour; l.use_nodes = True
        nt = l.node_tree; fall = nt.nodes.new("ShaderNodeLightFalloff"); fall.inputs["Strength"].default_value = 1
        far, value = nt.nodes.new("ShaderNodeLightPath").outputs["Ray Length"], fall.outputs["Linear"]
        for span in (rise, (end, end*.3)):
            fade = nt.nodes.new("ShaderNodeMapRange"); fade.interpolation_type = "SMOOTHERSTEP"; fade.inputs["From Min"].default_value, fade.inputs["From Max"].default_value = span
            both = nt.nodes.new("ShaderNodeMath"); both.operation = "MULTIPLY"; nt.links.new(far, fade.inputs["Value"]); nt.links.new(value, both.inputs[0]); nt.links.new(fade.outputs[0], both.inputs[1]); value = both.outputs[0]
        nt.links.new(value, nt.nodes["Emission"].inputs["Strength"])
        o = bpy.data.objects.new("haze lamp", l); sc.collection.objects.link(o); o.parent = parent; o.location = Vector(at)-(PIVOT if parent else Vector())
        o.rotation_euler = Vector(aim).to_track_quat("-Z", "Z").to_euler(); o.light_linking.receiver_collection = only; o.light_linking.blocker_collection = clear; return l
    for s in (-1, 1): l = lamp((s*.70, -.66, .69), (s*.26, -1, -.02), 800, 50, (.86, .93, 1), (1.1, 3.4), 11, body); api["dim"](l, l.node_tree.nodes["Emission"].inputs["Strength"])
    tails = [lamp((s*.76, WHEELBASE+.95, .84), (s*.2, 1, -.05), 0, 115, (1, .04, .02), (0, .6), 5, body) for s in (-1, 1)]
    # Broad warm shafts under the street lamps on the right. The left stays clear for the heading. They flicker with their lamp.
    for o in [o for o in sc.objects if o.type == "LIGHT" and o.data.name.startswith("lot lamp") and o.location.x > 0]:
        l = lamp(o.location, (0, -.12, -1), 0, 76, (1, .74, .46), (0, 2), 14); d = l.driver_add("energy").driver; v = d.variables.new(); v.name = "e"
        v.targets[0].id_type, v.targets[0].id, v.targets[0].data_path = "LIGHT", o.data, "energy"; d.expression = "e*1.2"

    # Balance: the lamp over the car a little warm against the cool night, and path lights that do not outshine the headlamps. Material index 1 marks what gets a star.
    api["pool"].color = (1, .92, .80)
    if led := bpy.data.materials.get("lot led"): led.node_tree.nodes["Principled BSDF"].inputs["Emission Strength"].default_value = 5
    sc.view_layers[0].use_pass_material_index = True
    for name in ("projector", "projector glass"):
        if m := bpy.data.materials.get(name): m.pass_index = 1
    power = lens(sc); full, bounces = sc.cycles.samples, sc.cycles.volume_bounces
    for f in range(-INTRO, N):
        for (haze, density), gone in zip(air, (ease(f/(SPIN-1)), ease((f-LAUNCH)/14))):
            density.default_value = DENSITY*(1-gone); key(density, "default_value", f); haze.hide_render = gone == 1; key(haze, "hide_render", f)
        power.default_value = mix(1.12, 1, ease((f-LAUNCH)/(N-1-LAUNCH))); key(power, "default_value", f)
        braking = -api["SETTLE"]-api["STOP_FRAMES"] < f < LAUNCH
        for l in tails: l.energy = 60 if braking else 6; key(l, "energy", f)
        if f < SPIN:               # haze costs as much as the rest of the picture: one bounce and fewer samples pay for it
            sc.cycles.samples = round(full*.65); key(sc.cycles, "samples", f)
        sc.cycles.volume_bounces = bounces if f >= SPIN else 0; key(sc.cycles, "volume_bounces", f)
