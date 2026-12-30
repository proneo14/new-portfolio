"""Look of the hero car: rounder geometry, clearcoat paint, see-through glass, lamps with parts inside, two-tone wheels.
Called by scene.py through build(api) before the animation is keyed. Lights added here are linked to the car alone, so the ground never sees them."""
import bmesh, bpy
import numpy as np
from math import pi
from mathutils import Matrix, Vector

def unit(v): return v/np.maximum(np.linalg.norm(v, axis=-1, keepdims=True), 1e-12)

def smoother(me, levels, relax=0):
    """Split every triangle in four, `levels` times, placing new points on curves that follow the custom normals.
    Corners and flat areas stay put; creases and open edges bend along themselves, so panels keep their outline.
    `relax` rounds of averaging then even out the normals, or a mirror-like coat shows a kink at every original edge."""
    me.calc_loop_triangles(); n = len(me.loop_triangles)
    get = lambda src, name, size, kind=np.float64: (lambda a: (src.foreach_get(name, a), a)[1])(np.empty(size, kind))
    loops = get(me.loop_triangles, "loops", n*3, np.int32); mats = get(me.loop_triangles, "material_index", n, np.int32)
    co = get(me.vertices, "co", len(me.vertices)*3).reshape(-1, 3)
    N = get(me.corner_normals, "vector", len(me.loops)*3).reshape(-1, 3)[loops].reshape(-1, 3, 3)
    uvs = [get(u.uv, "vector", len(me.loops)*2).reshape(-1, 2)[loops].reshape(-1, 3, 2) for u in me.uv_layers][:1]
    vi = get(me.loops, "vertex_index", len(me.loops), np.int32)[loops]
    _, first, weld = np.unique(np.round(co, 5), axis=0, return_index=True, return_inverse=True)   # the file splits points wherever normals or UVs differ
    P = co[first]; F = weld.ravel()[vi].reshape(-1, 3)
    ok = (F[:, 0] != F[:, 1]) & (F[:, 1] != F[:, 2]) & (F[:, 2] != F[:, 0]); F, N, mats, uvs = F[ok], N[ok], mats[ok], [u[ok] for u in uvs]
    for _ in range(levels):
        a, b = F, np.roll(F, -1, 1); na, nb = N, np.roll(N, -1, 1); flip = (a > b).ravel()
        key = np.sort(np.stack([a.ravel(), b.ravel()], 1), 1)
        lo = np.where(flip[:, None], nb.reshape(-1, 3), na.reshape(-1, 3)); hi = np.where(flip[:, None], na.reshape(-1, 3), nb.reshape(-1, 3))
        E, inv, count = np.unique(key, axis=0, return_inverse=True, return_counts=True); inv = inv.ravel(); m = len(E)
        def mean(x): s = np.zeros((m, 3)); np.add.at(s, inv, x); return s/count[:, None]
        nlo, nhi = mean(lo), mean(hi)
        crease = (count != 2) | (np.minimum(np.linalg.norm(nlo, axis=1), np.linalg.norm(nhi, axis=1)) < .985)   # normals about 20 degrees apart
        A, B = P[E[:, 0]], P[E[:, 1]]; e = B-A; size = np.linalg.norm(e, axis=1, keepdims=True)
        nlo, nhi = unit(nlo), unit(nhi)
        ta, tb = e-(e*nlo).sum(1, keepdims=True)*nlo, e-(e*nhi).sum(1, keepdims=True)*nhi
        # Along creases the direction at a point comes from the two crease edges meeting there.
        c = np.flatnonzero(crease); T = np.zeros_like(P); deg = np.zeros(len(P), int); d = e[c]/np.maximum(size[c], 1e-9)
        ref = np.zeros_like(P); ref[E[c, 0]] = d; ref[E[c, 1]] = d
        for end in (0, 1):
            p = E[c, end]; s = np.sign((d*ref[p]).sum(1, keepdims=True)); np.add.at(T, p, s*d/np.maximum(size[c], 1e-9)); np.add.at(deg, p, 1)
        T = unit(T)
        for end, t in ((0, ta), (1, tb)):
            p = E[c, end]; along = (d*T[p]).sum(1, keepdims=True)
            t[c] = np.where((deg[p][:, None] == 2) & (np.abs(along) > .93), size[c]*along*T[p], e[c])
        off = (ta-tb)/8; cap = .09*size; off *= np.minimum(1, cap/np.maximum(np.linalg.norm(off, axis=1, keepdims=True), 1e-12))
        M = len(P)+inv.reshape(-1, 3); P = np.concatenate([P, (A+B)/2+off])
        nm = unit(na+nb); um = [(u+np.roll(u, -1, 1))/2 for u in uvs]
        def split(x, y): return np.concatenate([np.stack(q, 1) for q in ((x[:, 0], y[:, 0], y[:, 2]), (y[:, 0], x[:, 1], y[:, 1]), (y[:, 2], y[:, 1], x[:, 2]), (y[:, 0], y[:, 1], y[:, 2]))])
        F, N, uvs, mats = split(F, M), split(N, nm), [split(u, v) for u, v in zip(uvs, um)], np.tile(mats, 4)
    if relax:
        _, g = np.unique(np.concatenate([F.reshape(-1, 1), np.round(N.reshape(-1, 3)*50)], 1).astype(int), axis=0, return_inverse=True); g = g.ravel()
        G = np.zeros((g.max()+1, 3)); np.add.at(G, g, N.reshape(-1, 3)); G = unit(G); g = g.reshape(-1, 3)
        e, inv, count = np.unique(np.sort(np.stack([g.ravel(), np.roll(g, -1, 1).ravel()], 1), 1), axis=0, return_inverse=True, return_counts=True)
        rim = count == 1; on_rim = np.zeros(len(G), bool); on_rim[e[rim].ravel()] = True
        e = e[rim | ~on_rim[e].all(1)]; i, j = np.concatenate([e, e[:, ::-1]]).T
        keep = ~on_rim[i] | on_rim[j]; i, j = i[keep], j[keep]                   # an edge listens only to itself, so neighbouring panels still match
        for _ in range(relax):
            near = np.stack([np.bincount(i, G[j, k], len(G)) for k in range(3)], 1); G = unit(G+near/np.maximum(np.bincount(i, minlength=len(G)), 1)[:, None])
        N = G[g]
    new = bpy.data.meshes.new(me.name)
    new.vertices.add(len(P)); new.vertices.foreach_set("co", P.ravel().astype(np.float32))
    new.loops.add(F.size); new.loops.foreach_set("vertex_index", F.ravel().astype(np.int32))
    new.polygons.add(len(F)); new.polygons.foreach_set("loop_start", np.arange(0, F.size, 3, dtype=np.int32))
    for u in uvs: new.uv_layers.new(name="UVMap").uv.foreach_set("vector", u.ravel().astype(np.float32))
    for m_ in me.materials: new.materials.append(m_)
    new.polygons.foreach_set("material_index", mats); new.polygons.foreach_set("use_smooth", np.ones(len(F), bool))
    new.update(calc_edges=True); new.normals_split_custom_set(N.reshape(-1, 3).astype(np.float32))
    return new

def islands(me):
    """Connected pieces of a mesh as lists of polygons; points at the same place count as connected."""
    root = list(range(len(me.vertices)))
    def find(a):
        while root[a] != a: root[a] = root[root[a]]; a = root[a]
        return a
    seen = {}
    for v in me.vertices: root[find(v.index)] = find(seen.setdefault(tuple(round(c, 4) for c in v.co), v.index))
    for p in me.polygons:
        for v in p.vertices: root[find(v)] = find(p.vertices[0])
    out = {}
    for p in me.polygons: out.setdefault(find(p.vertices[0]), []).append(p)
    return out.values()

def build(api):
    parts, mat, sc, body, paint, red, white = (api[k] for k in ("parts", "mat", "sc", "body", "paint", "red", "white"))
    PIVOT, WHEELBASE = api["PIVOT"], api["WHEELBASE"]
    bsdf = lambda m: m.node_tree.nodes["Principled BSDF"].inputs
    def put(m, **kw):
        for k, v in kw.items(): bsdf(m)[k.replace("_", " ")].default_value = (*v, 1) if isinstance(v, tuple) else v
    def node(m, kind, inputs=(), **props):
        n = m.node_tree.nodes.new("ShaderNode"+kind)
        for k, v in props.items(): setattr(n, k, v)
        for k, v in dict(inputs).items():
            if isinstance(v, bpy.types.NodeSocket): m.node_tree.links.new(v, n.inputs[k])
            else: n.inputs[k].default_value = v
        return n
    link = lambda m, a, b: m.node_tree.links.new(a, b)
    called = lambda *names: [o for o in parts if any(o.name.startswith("cls "+n) for n in names)]

    # Paint: near-black metallic base under a sharp clear coat. Each flake tilts the base a little; the coat stays flat.
    put(paint, Base_Color=(.013, .0145, .018), Metallic=1, Roughness=.36, Coat_Weight=1, Coat_Roughness=.006, Coat_IOR=1.7)
    cells = node(paint, "TexVoronoi", {"Vector": node(paint, "TexCoord").outputs["Object"], "Scale": 700})
    tilt = node(paint, "VectorMath", {0: cells.outputs["Color"], 1: (.5, .5, .5)}, operation="SUBTRACT")
    tilt = node(paint, "VectorMath", {0: tilt.outputs[0], "Scale": .22}, operation="SCALE")
    tilt = node(paint, "VectorMath", {0: tilt.outputs[0], 1: node(paint, "NewGeometry").outputs["Normal"]})
    link(paint, node(paint, "VectorMath", {0: tilt.outputs[0]}, operation="NORMALIZE").outputs[0], bsdf(paint)["Normal"])

    def sheet(name, tint):
        """Glass one polygon thick: tinted see-through plus a mirror reflection. The IOR is undone on back faces, which are seen through it too."""
        m = mat(name, tint)
        back = node(m, "Math", {0: node(m, "NewGeometry").outputs["Backfacing"], 1: -2, 2: 1}, operation="MULTIPLY_ADD")
        fres = node(m, "Fresnel", {"IOR": node(m, "Math", {0: 1.52, 1: back.outputs[0]}, operation="POWER").outputs[0]})
        both = node(m, "Math", {0: node(m, "Math", {0: fres.outputs[0], 1: 2}, operation="MULTIPLY").outputs[0], 1: node(m, "Math", {0: fres.outputs[0], 1: 1}).outputs[0]}, operation="DIVIDE")   # front and back surface together
        mix = node(m, "MixShader", {0: both.outputs[0],
                                    1: node(m, "BsdfTransparent", {"Color": (*tint, 1)}).outputs[0], 2: node(m, "BsdfGlossy", {"Roughness": 0}).outputs[0]})
        link(m, mix.outputs[0], m.node_tree.nodes["Material Output"].inputs["Surface"]); return m
    tinted, clear, ruby = sheet("tinted glass", (.80, .84, .85)), sheet("clear lens", (.93, .95, .97)), sheet("tail lens", (.86, .82, .82))

    def atlas(name, image, uv="UVMap", rough=.5, gain=1.0, colour=1.0):
        m = mat(name, (.02, .02, .02), rough); t = node(m, "TexImage", {"Vector": node(m, "UVMap", uv_map=uv).outputs[0]}); t.image = image; image.pack()
        link(m, node(m, "HueSaturation", {"Color": t.outputs[0], "Value": gain, "Saturation": colour}).outputs[0], bsdf(m)["Base Color"]); return m
    cabin = atlas("cabin", bpy.data.images["Image_0"], rough=.55, gain=1.5, colour=.25)      # quietens the orange burl wood
    disc = atlas("brake disc", bpy.data.images["Image_1"], rough=.34, gain=3); put(disc, Metallic=.6)
    caliper = mat("caliper", (.42, .012, .010), .25, coat=.6)

    # Lamps.
    drl = mat("light guide", (.86, .93, 1), .2, emit=.65); blade = mat("bumper light", (.86, .93, 1), .12, emit=1, coat=1); put(drl, Base_Color=(.08, .085, .09)); put(blade, Base_Color=(.03, .032, .035))
    out = node(blade, "Math", {0: node(blade, "SeparateXYZ", {0: node(blade, "TexCoord").outputs["Object"]}).outputs[0]}, operation="ABSOLUTE")      # lit from its outer end, so it fades towards the grille
    link(blade, node(blade, "MapRange", {0: out.outputs[0], 1: .52, 2: .88, 3: .015, 4: .30}).outputs[0], bsdf(blade)["Emission Strength"])
    unlit = mat("unlit lamp", (.03, .032, .036), .12, coat=1); chrome = mat("reflector", (.75, .77, .80), .1, emit=.03); put(chrome, Metallic=1)
    beam = mat("projector", (.90, .95, 1), .05, emit=1)      # one source per lamp, blinding in the middle and falling off towards its rim
    hot = node(beam, "Math", {0: node(beam, "Math", {0: 1, 1: node(beam, "LayerWeight", {"Blend": .5}).outputs["Facing"]}, operation="SUBTRACT").outputs[0], 1: 10}, operation="POWER")
    link(beam, node(beam, "Math", {0: hot.outputs[0], 1: 40, 2: .35}, operation="MULTIPLY_ADD").outputs[0], bsdf(beam)["Emission Strength"])
    optic = mat("projector glass", (1, 1, 1), 0); put(optic, Transmission_Weight=1, IOR=1.5)
    put(red, Base_Color=(.35, .004, .003), Emission_Color=(.85, .006, .004))
    centre = mat("tail lamp centre", (.010, .006, .006), .12, coat=1)      # smoked: only the outline round it lights up
    bowl = mat("tail reflector", (.05, .012, .012), .25); put(bowl, Metallic=1)
    marker = mat("rear reflector", (.22, .004, .004), .15, coat=1)
    def follow_brakes(socket, expression):
        d = socket.driver_add("default_value").driver; v = d.variables.new(); v.name = "s"; v.targets[0].id_type = "MATERIAL"; v.targets[0].id = red
        v.targets[0].data_path = "node_tree."+bsdf(red)["Emission Strength"].path_from_id("default_value"); d.expression = expression     # s is 1.5 rolling, 9 braking
    high = mat("high brake light", (.35, .004, .003), .2); put(high, Emission_Color=(.9, .10, .05)); follow_brakes(bsdf(high)["Emission Strength"], "max(s - 1.5, 0) * .5")

    def ball(name, material, where, size):
        me = bpy.data.meshes.new(name); b = bmesh.new(); bmesh.ops.create_uvsphere(b, u_segments=48, v_segments=24, radius=1); b.to_mesh(me); b.free()
        me.shade_smooth(); me.materials.append(material); out = []
        for s in (-1, 1):
            o = bpy.data.objects.new(name, me); sc.collection.objects.link(o); o.parent = body; o.location = Vector((s*where[0], *where[1:]))-PIVOT; o.scale = size; out.append(o)
        return out
    ball("projector glass", optic, (.705, -.562, .68), (.056, .036, .044))
    # A faint glow round each tail lamp: brightest where the ball faces the camera and nothing at its outline, from any angle.
    m = mat("halo", (1, .03, .015)); facing = node(m, "Math", {0: 1, 1: node(m, "LayerWeight", {"Blend": .5}).outputs["Facing"]}, operation="SUBTRACT")
    amount = node(m, "Math", {0: node(m, "Math", {0: facing.outputs[0], 1: 14}, operation="POWER").outputs[0]}, operation="MULTIPLY")
    front = node(m, "Math", {0: 1, 1: node(m, "NewGeometry").outputs["Backfacing"]}, operation="SUBTRACT")
    glow = node(m, "Emission", {"Color": (1, .03, .015, 1), "Strength": node(m, "Math", {0: amount.outputs[0], 1: front.outputs[0]}, operation="MULTIPLY").outputs[0]})
    link(m, node(m, "AddShader", {0: glow.outputs[0], 1: node(m, "BsdfTransparent").outputs[0]}).outputs[0], m.node_tree.nodes["Material Output"].inputs["Surface"])
    for o in ball("halo", m, (.76, 3.80, .82), (.2, .2, .2)): o.visible_diffuse = o.visible_glossy = o.visible_shadow = o.visible_transmission = o.visible_volume_scatter = False
    follow_brakes(amount.inputs[1], "s * .012")

    # What the lamps throw on the road. A lamp this low needs far more light just under the horizon than close by, so the
    # strength is worked out from the brightness wanted on level ground at each distance.
    def road_light(l, h, down, wanted, reach):
        """Multiplier that puts `wanted`(distance) on the ground; `down` is the downward slope of a ray, h the lamp's height."""
        op = lambda kind, a, b=0.0, c=0.0: node(l, "Math", {0: a, 1: b, 2: c}, operation=kind).outputs[0]
        ramp = lambda v, lo, hi: node(l, "MapRange", {0: v, 1: lo, 2: hi}, interpolation_type="SMOOTHSTEP").outputs[0]
        d = op("DIVIDE", h, op("MAXIMUM", down, h/reach)); away = op("POWER", op("MULTIPLY_ADD", d, d, h*h), 1.5)
        return op("MULTIPLY", op("DIVIDE", away, h), wanted(op, ramp, d)), op, ramp
    def lamp(name, kind, where, aim, color, energy):
        l = bpy.data.lights.new(name, kind); l.color = color; l.energy = energy; l.use_nodes = True
        o = bpy.data.objects.new(name, l); sc.collection.objects.link(o); o.parent = body; o.location = Vector(where)-PIVOT; o.rotation_euler = Vector(aim).to_track_quat("-Z", "Y").to_euler()
        return l, o
    TRUE = 200      # Cycles picks lamps by their nominal power and cannot see the pattern below, so the power says it and the pattern is divided by it; otherwise the beam is all grain
    for s in (-1, 1):
        # Dipped beam: a fan that starts dim at the bumper, is brightest 3 to 6 m out and reaches 20 m, with a soft edge at the horizon and a little stray light above it.
        l, o = lamp("beam", "SPOT", (s*.68, -.98, .66), (s*.05, -1, 0), (.90, .95, 1), 4*pi*TRUE); l.spot_size, l.spot_blend, l.shadow_soft_size = 2.6, .3, .05; o.visible_glossy = False      # wet ground mirrors the lamp you see, not this
        ray = node(l, "SeparateXYZ", {0: node(l, "TexCoord").outputs["Normal"]}).outputs
        ahead = node(l, "Math", {0: node(l, "Math", {0: ray[2], 1: -1}, operation="MULTIPLY").outputs[0], 1: .05}, operation="MAXIMUM").outputs[0]
        down = node(l, "Math", {0: node(l, "Math", {0: ray[1], 1: -1}, operation="MULTIPLY").outputs[0], 1: ahead}, operation="DIVIDE").outputs[0]
        power, op, ramp = road_light(l, .66, down, lambda op, ramp, d: op("MULTIPLY", op("POWER", op("DIVIDE", d, op("ADD", d, 1.4)), 1.3), op("DIVIDE", 4.4, op("MULTIPLY_ADD", op("POWER", op("DIVIDE", d, 5.5), 2.3), 1, 1))), 18)
        aside = op("DIVIDE", op("DIVIDE", ray[0], ahead), op("MULTIPLY_ADD", op("MAXIMUM", down, 0), .45, .62)); wide = op("EXPONENT", op("MULTIPLY", op("MULTIPLY", aside, aside), -1))
        stray = op("DIVIDE", 5, op("MULTIPLY_ADD", op("MULTIPLY", down, down), 40, 1))
        link(l, op("MULTIPLY", op("MULTIPLY", wide, op("MULTIPLY_ADD", power, ramp(down, -.015, .02), stray)), 1/TRUE), l.node_tree.nodes["Emission"].inputs["Strength"])
        # Tail lamps: nothing under the bumper, most a metre or two behind it, gone after five. scene.py keys the energy.
        l, o = lamp("brake glow", "AREA", (s*.70, WHEELBASE+1.22, .82), (s*.15, 1, 0), (1, .03, .015), 20); l.size = .3; o.visible_camera = o.visible_glossy = False; api["glows"].append(l)
        z = node(l, "SeparateXYZ", {0: node(l, "NewGeometry").outputs["Incoming"]}).outputs[2]
        flat = node(l, "Math", {0: node(l, "Math", {0: z, 1: z}, operation="MULTIPLY").outputs[0], 1: -1, 2: 1.0001}, operation="MULTIPLY_ADD").outputs[0]
        down = node(l, "Math", {0: node(l, "Math", {0: z, 1: -1}, operation="MULTIPLY").outputs[0], 1: node(l, "Math", {0: flat}, operation="SQRT").outputs[0]}, operation="DIVIDE").outputs[0]
        power, op, ramp = road_light(l, .82, down, lambda op, ramp, d: op("MULTIPLY", ramp(d, .2, 1.2), op("MULTIPLY", .75, op("EXPONENT", op("DIVIDE", d, -1.2)))), 6)
        link(l, op("MULTIPLY_ADD", power, ramp(down, -.05, .08), .08), l.node_tree.nodes["Emission"].inputs["Strength"])

    # Blinkers: a row of amber LEDs over each headlamp, one inside each tail lamp's outline, and the mirror repeaters. The car's "blinkers" property, 0 to 1, lights them all.
    car = api["car"]; car["blinkers"] = 0.0; AMBER = (1, .20, .004)
    def follow_blinkers(owner, path, full):
        d = owner.driver_add(path).driver; v = d.variables.new(); v.name = "b"; v.targets[0].id = car; v.targets[0].data_path = '["blinkers"]'; d.expression = f"b * {full}"; api["blinks"].append(d)
    led = mat("blinker", (.30, .20, .12), .12, coat=1); strip_ = mat("blinker strip", (.16, .13, .11), .25); put(strip_, Metallic=.8)
    for m, full in ((led, 14), (strip_, 1.3)): put(m, Emission_Color=AMBER); follow_blinkers(bsdf(m)["Emission Strength"], "default_value", full)
    for o in called("Object197"):                                                        # the channel between outline and centre: one LED every 15 degrees or so along it
        c = np.array([p.center for p in o.data.polygons])+np.array(PIVOT); c = c[c[:, 0] > 0]; mid, half = (c.max(0)+c.min(0))/2, (c.max(0)-c.min(0))/2
        t = np.arctan2((c[:, 2]-mid[2])/half[2], (c[:, 0]-mid[0])/half[0]); n = 26
        for i in range(n):
            near = np.abs((t-2*pi*i/n+pi) % (2*pi)-pi) < pi/n
            if near.any(): ball("blinker led", led, tuple(c[near].mean(0)+(.002, .006, 0)), (.0055, .004, .0045))
    for s in (-1, 1):                                                                    # inside the headlamp, then what each corner throws on the ground
        for name, at, watts in (("blinker inner", (s*.765, -.475, .762), .35), ("blinker front", (s*.90, -.60, .76), 24), ("blinker rear", (s*.80, WHEELBASE+1.16, .82), 30)):
            l = bpy.data.lights.new(name, "POINT"); l.color = AMBER; l.shadow_soft_size = .02 if "inner" in name else .06; follow_blinkers(l, "energy", watts)
            o = bpy.data.objects.new(name, l); sc.collection.objects.link(o); o.parent = body; o.location = Vector(at)-PIVOT; o.visible_camera = o.visible_glossy = False

    # The head lamps follow the car's "headlamps" property, 0 to 1: scene.py lets them flicker as the engine starts.
    car["headlamps"] = 1.0
    def dim(m_, socket):
        source = socket.links[0].from_socket if socket.is_linked else socket.default_value
        n = node(m_, "Math", {0: source, 1: 1}, operation="MULTIPLY"); link(m_, n.outputs[0], socket)
        d = n.inputs[1].driver_add("default_value").driver; v = d.variables.new(); v.name = "h"; v.targets[0].id = car; v.targets[0].data_path = '["headlamps"]'; d.expression = "h"; api["blinks"].append(d)
    api["dim"] = dim
    for m_ in (drl, blade, beam): dim(m_, bsdf(m_)["Emission Strength"])
    for l in bpy.data.lights:
        if l.name.startswith("beam"): dim(l, l.node_tree.nodes["Emission"].inputs["Strength"])

    lamp_kind = {118: drl, 87: beam, 14: led, 16: unlit, 17: unlit, 18: chrome, 42: blade}      # the lamp parts tell themselves apart by polygon count
    for o in called("Object167"):
        slots = [white, red, drl, beam, unlit, blade, chrome, bowl, marker, high, led]; o.data.materials.clear()
        for m in slots: o.data.materials.append(m)
        for piece in islands(o.data):
            c = sum((p.center for p in piece), Vector())/len(piece)+PIVOT
            if c.y < .5: m = lamp_kind.get(len(piece), chrome)
            elif c.y < 2: m = led                                                     # repeaters in the mirrors
            elif c.z < .5: m = marker
            elif c.z > 1.05: m = high
            else: m = bowl if len(piece) > 100 else white
            for p in piece: p.material_index = slots.index(m)
    for o in called("default028"):
        o.data.materials.append(centre)
        for piece in islands(o.data):
            for p in piece: p.material_index = int(len(piece) < 50)                      # the outline is the running and brake light, the leaf inside it stays dark
    for o in parts:
        n = o.name
        if n.startswith("cls Object030"): o.data.materials[0] = blade
        elif n.startswith(("cls Kar_skl001", "cls Object190")): o.data.materials[0] = clear
        elif n.startswith("cls Kar_skl006"): o.data.materials[0] = ruby
        elif n.startswith("cls Object197"): o.data.materials[0] = strip_
        elif n.startswith(("cls default006_GLASS", "cls Kar_skl_GLASS", "cls DLZ_skl", "cls DLP_skl")): o.data.materials[0] = tinted
        elif "_MCLS_tex" in n: o.data.materials[0] = cabin
        elif "_caliper" in n: o.data.materials[0] = caliper
        elif "_CARBON" in n: o.data.materials[0] = paint                                 # mirror caps
        elif "_rotor" in n and "_hub" not in n: o.data.materials[0] = disc

    # Wheels: faces that look outwards are machined, everything behind them is dark.
    rim = api["rim"]; put(rim, Roughness=.24, Coat_Weight=.5, Coat_Roughness=.03)
    side = node(rim, "SeparateXYZ", {0: node(rim, "TexCoord").outputs["Normal"]})
    face = node(rim, "MapRange", {0: node(rim, "Math", {0: side.outputs[0]}, operation="ABSOLUTE").outputs[0], 1: .90, 2: .975})
    tone = node(rim, "Mix", {0: face.outputs[0]}, data_type="RGBA"); tone.inputs[6].default_value, tone.inputs[7].default_value = (.035, .036, .04, 1), (.50, .51, .53, 1)
    link(rim, tone.outputs[2], bsdf(rim)["Base Color"])
    # Tyres: rings on the sidewall and grooves round the tread.
    rubber = api["rubber"]; tyre = rubber.copy(); tyre.name = "tyre"; put(tyre, Base_Color=(.022, .022, .023), Roughness=.62)
    at = node(tyre, "SeparateXYZ", {0: node(tyre, "TexCoord").outputs["Object"]})
    flat = node(tyre, "CombineXYZ", {1: at.outputs[1], 2: at.outputs[2]}); radius = node(tyre, "VectorMath", {0: flat.outputs[0]}, operation="LENGTH").outputs["Value"]
    ring = node(tyre, "Math", {0: node(tyre, "Math", {0: radius, 1: 420}, operation="MULTIPLY").outputs[0]}, operation="SINE")
    wall = node(tyre, "MapRange", {0: radius, 1: .318, 2: .312}); band = node(tyre, "MapRange", {0: radius, 1: .285, 2: .290})
    ring = node(tyre, "Math", {0: ring.outputs[0], 1: node(tyre, "Math", {0: wall.outputs[0], 1: band.outputs[0]}, operation="MULTIPLY").outputs[0]}, operation="MULTIPLY")
    groove = node(tyre, "Math", {0: at.outputs[0], 1: .021}, operation="PINGPONG"); groove = node(tyre, "MapRange", {0: groove.outputs[0], 1: .0025, 2: .0045, 3: -3, 4: 0})
    tread = node(tyre, "MapRange", {0: radius, 1: .322, 2: .325}); groove = node(tyre, "Math", {0: groove.outputs[0], 1: tread.outputs[0]}, operation="MULTIPLY")
    height = node(tyre, "Math", {0: ring.outputs[0], 1: groove.outputs[0]})
    link(tyre, node(tyre, "Bump", {"Height": height.outputs[0], "Distance": .0015, "Strength": .8}).outputs[0], bsdf(tyre)["Normal"])
    for o in parts:
        if "TIRES" in o.name: o.data.materials[0] = tyre

    for o in parts:
        n = o.name; levels = 3 if "_rotor" in n else 2 if "TIRES" in n or "_PAINT" in n or "_GLASS" in n else 1 if any(k in n for k in ("SATIN", "PIANO", "CARBON", "RUBBER", "LIGHTS", "_caliper", "WHEELS")) else 0
        if levels: o.data = smoother(o.data, levels, 36 if "_PAINT" in n or "_GLASS" in n else 0)

    # A little light under the roof, for the cabin only, so the glass has something behind it.
    inside = bpy.data.collections.new("cabin only")
    for o in parts:
        if "_MCLS_tex" in o.name: inside.objects.link(o)
    l = bpy.data.lights.new("cabin light", "AREA"); l.size = .9; l.energy = 8; l.color = (.80, .90, 1)
    o = bpy.data.objects.new("cabin light", l); sc.collection.objects.link(o); o.parent = body; o.location = Vector((0, 1.5, 1.28))-PIVOT
    o.visible_camera = o.visible_glossy = False; o.light_linking.receiver_collection = inside

    # Reflections: a dark sky over a brighter horizon, and strip lights only the car can see.
    only_car = bpy.data.collections.new("car only")
    for o in parts:
        if o.data.materials[0] not in (tinted, clear): only_car.objects.link(o)      # glass shows only what is really there
    def strip(loc, aim, long, wide, radiance, color=(1, 1, 1)):
        l = bpy.data.lights.new("car strip", "AREA"); l.shape = "RECTANGLE"; l.size, l.size_y = long, wide; l.energy = radiance*pi*long*wide; l.color = color
        # Fades out towards every edge, so the reflection is a soft sheen and not a drawn line.
        l.use_nodes = True; at = node(l, "SeparateXYZ", {0: node(l, "NewGeometry").outputs["Parametric"]}).outputs
        along, across = (node(l, "Math", {0: node(l, "Math", {0: v, 1: pi}, operation="MULTIPLY").outputs[0]}, operation="SINE").outputs[0] for v in (at[0], at[1]))
        across = node(l, "Math", {0: across, 1: 3}, operation="POWER").outputs[0]
        link(l, node(l, "Math", {0: along, 1: across}, operation="MULTIPLY").outputs[0], l.node_tree.nodes["Emission"].inputs["Strength"])
        o = bpy.data.objects.new("car strip", l); sc.collection.objects.link(o); o.location = loc; o.visible_diffuse = o.visible_camera = False
        z = (Vector(loc)-Vector(aim)).normalized(); x = Vector((0, 1, 0)); y = z.cross(x).normalized(); x = y.cross(z)
        o.matrix_world = Matrix((x, y, z)).transposed().to_4x4(); o.location = loc
        o.light_linking.receiver_collection = only_car
    for x in (-2.6, 2.6): strip((x, 1.5, 9), (x, 1.5, 0), 14, .5, 5)
    strip((-13, 9, 3.6), (0, 1, .8), 22, .8, 6, (.86, .93, 1))
    strip((9, 7, 9), (0, 0, 1), 11, .8, 3.4, (1, .97, .93))
    api["po"].visible_glossy = False      # its round bulb burned a white blot into the roof and bonnet
    for o in sc.objects:
        if o.type == "LIGHT" and o.data.type == "AREA" and o.data.name.startswith("a"): o.visible_glossy = False
    world = sc.world; wn, wl = world.node_tree.nodes, world.node_tree.links; bg = wn["Background"]; sky = tuple(bg.inputs[0].default_value)
    up = wn.new("ShaderNodeSeparateXYZ"); wl.new(wn.new("ShaderNodeTexCoord").outputs["Generated"], up.inputs[0])
    ramp = wn.new("ShaderNodeValToRGB"); wl.new(up.outputs[2], ramp.inputs[0]); e = ramp.color_ramp.elements
    e[0].color = tuple(c*.8 for c in sky[:3])+(1,); e[1].position = .55; e[1].color = tuple(c*.2 for c in sky[:3])+(1,)
    pick = wn.new("ShaderNodeMix"); pick.data_type = "RGBA"; wl.new(wn.new("ShaderNodeLightPath").outputs["Is Glossy Ray"], pick.inputs[0])
    pick.inputs[6].default_value = sky; wl.new(ramp.outputs[0], pick.inputs[7]); wl.new(pick.outputs[2], bg.inputs[0])
