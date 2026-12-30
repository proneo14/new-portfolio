"""What lies beyond the lot: night sky, horizon glow and a distant skyline. Only the camera sees it, so the lot's light is unchanged."""
import random
from math import cos, sin, radians

def build(api):
    bpy, sc, mesh = api["bpy"], api["sc"], api["mesh"]
    nt = sc.world.node_tree; new, link = nt.nodes.new, nt.links.new
    out = next(n for n in nt.nodes if n.type == "OUTPUT_WORLD"); lit = out.inputs[0].links[0].from_socket      # whatever car_look set up
    height = new("ShaderNodeSeparateXYZ"); link(new("ShaderNodeNewGeometry").outputs["Incoming"], height.inputs[0])
    up = new("ShaderNodeMath"); up.operation = "MULTIPLY"; up.inputs[1].default_value = -1; link(height.outputs[2], up.inputs[0])
    ramp = new("ShaderNodeValToRGB"); link(up.outputs[0], ramp.inputs[0]); r = ramp.color_ramp
    r.elements[0].position, r.elements[0].color = 0.0, (0.0229, 0.0319, 0.0481, 1)     # meets the ground without a line
    e = r.elements.new(0.035); e.color = (0.046, 0.043, 0.049, 1)                      # town glow
    r.elements[-1].position, r.elements[-1].color = 0.32, (0.006, 0.009, 0.016, 1)
    e = r.elements.new(0.085); e.color = (0.026, 0.031, 0.043, 1)
    seen = new("ShaderNodeBackground"); link(ramp.outputs[0], seen.inputs[0])
    pick = new("ShaderNodeMixShader"); link(new("ShaderNodeLightPath").outputs["Is Camera Ray"], pick.inputs[0])
    link(lit, pick.inputs[1]); link(seen.outputs[0], pick.inputs[2]); link(pick.outputs[0], out.inputs[0])

    m = bpy.data.materials.new("skyline"); m.use_nodes = True; nt = m.node_tree; nt.nodes.clear(); new, link = nt.nodes.new, nt.links.new
    def op(kind, a, b):
        n = new("ShaderNodeMath"); n.operation = kind
        for s, v in zip(n.inputs, (a, b)):
            if isinstance(v, (int, float)): s.default_value = v
            else: link(v, s)
        return n.outputs[0]
    uv = new("ShaderNodeSeparateXYZ"); link(new("ShaderNodeUVMap").outputs[0], uv.inputs[0]); u, v = uv.outputs[0], uv.outputs[1]
    cell = new("ShaderNodeCombineXYZ"); link(op("FLOOR", u, 0), cell.inputs[0]); link(op("FLOOR", v, 0), cell.inputs[1])
    chance = new("ShaderNodeTexWhiteNoise"); chance.noise_dimensions = "2D"; link(cell.outputs[0], chance.inputs["Vector"])
    pane = op("MULTIPLY", op("COMPARE", op("FRACT", u, 0), .5), op("COMPARE", op("FRACT", v, 0), .5))
    for n in nt.nodes:
        if n.type == "MATH" and n.operation == "COMPARE": n.inputs[2].default_value = .27
    on = op("MULTIPLY", pane, op("GREATER_THAN", chance.outputs[0], .74))
    bright = new("ShaderNodeSeparateColor"); link(chance.outputs[1], bright.inputs[0])      # no two windows equally lit
    mix = new("ShaderNodeMix"); mix.data_type = "RGBA"; link(op("MULTIPLY", on, bright.outputs[1]), mix.inputs["Factor"])
    c = [i for i in mix.inputs if i.type == "RGBA"]; c[0].default_value = (0.0115, 0.0145, 0.021, 1); c[1].default_value = (0.19, 0.125, 0.062, 1)
    haze = new("ShaderNodeMapRange"); link(new("ShaderNodeNewGeometry").outputs["Position"], (z := new("ShaderNodeSeparateXYZ")).inputs[0]); link(z.outputs[2], haze.inputs[0])
    haze.inputs[1].default_value, haze.inputs[2].default_value, haze.inputs[3].default_value, haze.inputs[4].default_value = 0, 40, 1, .25
    fog = new("ShaderNodeMix"); fog.data_type = "RGBA"; link(haze.outputs[0], fog.inputs["Factor"]); f = [i for i in fog.inputs if i.type == "RGBA"]
    link(next(o for o in mix.outputs if o.type == "RGBA"), f[0]); f[1].default_value = (0.0229, 0.0319, 0.0481, 1)      # unlit ground, so the city melts into it
    glow = new("ShaderNodeEmission"); link(next(o for o in fog.outputs if o.type == "RGBA"), glow.inputs[0]); link(glow.outputs[0], new("ShaderNodeOutputMaterial").inputs[0])
    behind = m.copy(); behind.name = "skyline behind"; next(n for n in behind.node_tree.nodes if n.type == "EMISSION").inputs[1].default_value = 7

    # Flat fronts facing the opening camera, near ones lower than far ones.
    # The rest of the ring stands behind the camera, with bigger and brighter windows, and only shows in the paint and glass of the cars.
    for name, first, last, size in (("skyline", 0, 85, 1), ("skyline front", 95, 265, 1), ("skyline behind", 95, 355, 3)):
      rng = random.Random(8); verts, faces, uvs = [], [], []
      for ring, (dist, low, high) in enumerate(((1000, 45, 105), (720, 18, 52))):
        a = first
        while a < last:
            w, h = rng.uniform(26, 62), rng.uniform(low, high); span = w/dist*57.3
            if rng.random() < .86:
                n = len(verts); seed = rng.randrange(1000)*7
                for t, z in ((a, 0), (a+span, 0), (a+span, h), (a, h)): verts.append((-8+dist*sin(radians(t)), -10+dist*cos(radians(t)), z))
                faces.append((n, n+1, n+2, n+3)); cols, rows = round(w/3.4/size), round(h/3.6/size)
                uvs += [(seed, 0), (seed+cols, 0), (seed+cols, rows), (seed, rows)]
            a += span*rng.uniform(.95, 1.25)
      o = mesh(name, verts, faces, m if size == 1 else behind); layer = o.data.uv_layers.new(name="UVMap")
      for i, p in enumerate(uvs): layer.data[i].uv = p
      for ray in ("diffuse", "glossy" if size == 1 else "camera", "transmission", "volume_scatter", "shadow"): setattr(o, "visible_"+ray, False)
