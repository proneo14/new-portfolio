"""The parking lot around the CLS: lamp posts, other parked cars, kerbs and small ground details. build(api) is called by scene.py."""
import bmesh, bpy
import numpy as np
from math import cos, sin, pi, radians
from types import SimpleNamespace
from mathutils import Matrix, Vector

# Generic, unbranded cars. Each station along the car, nose first: y, half width, shoulder height, height at the centre line.
# axles: y of both; doors: y of the shut lines; glass: y where windscreen starts and ends, rear window starts and ends.
CARS = {
    "sedan": dict(floor=.20, tyre=.335, axles=(.90, 3.70), doors=(1.52, 2.52, 3.42), glass=(1.62, 2.22, 3.50, 4.10), side=(1.86, 3.78), deck=4.16, st=[
        (0, .66, .56, .62), (.05, .76, .61, .69), (.2, .85, .67, .765), (.65, .895, .775, .87), (1.2, .91, .86, .955), (1.45, .915, .885, .985), (1.58, .915, .895, 1.02),
        (2.18, .915, .915, 1.35), (2.4, .915, .92, 1.41), (2.85, .915, .93, 1.44), (3.3, .915, .945, 1.41), (3.48, .912, .95, 1.375), (4.1, .905, .965, 1.10), (4.22, .90, .965, 1.065),
        (4.55, .88, .955, 1.045), (4.70, .84, .93, 1.02), (4.75, .77, .86, .93)]),
    "hatch": dict(floor=.20, tyre=.32, axles=(.82, 3.42), doors=(1.30, 2.32, 3.16), glass=(1.36, 1.98, 3.66, 3.98), side=(1.60, 3.55), deck=9, st=[
        (0, .64, .60, .66), (.05, .74, .65, .74), (.18, .83, .72, .82), (.55, .875, .82, .92), (1.0, .89, .885, .99), (1.2, .89, .90, 1.02), (1.32, .89, .91, 1.055),
        (1.94, .89, .94, 1.40), (2.15, .89, .945, 1.455), (2.6, .89, .955, 1.485), (3.2, .89, .975, 1.46), (3.6, .885, .985, 1.40), (3.70, .88, .985, 1.355), (3.98, .86, .965, 1.06),
        (4.05, .84, .92, .99), (4.10, .78, .80, .88)]),
    "suv": dict(floor=.27, tyre=.375, axles=(.92, 3.66), doors=(1.44, 2.46, 3.36), glass=(1.52, 2.12, 4.10, 4.42), side=(1.76, 4.16), deck=9, st=[
        (0, .70, .74, .80), (.05, .80, .80, .89), (.2, .885, .88, .975), (.6, .925, .96, 1.06), (1.15, .94, 1.01, 1.12), (1.36, .94, 1.02, 1.145), (1.48, .94, 1.03, 1.18),
        (2.08, .94, 1.05, 1.59), (2.3, .94, 1.055, 1.66), (2.8, .94, 1.065, 1.695), (3.6, .94, 1.08, 1.675), (4.02, .935, 1.085, 1.635), (4.14, .93, 1.085, 1.58), (4.46, .91, 1.07, 1.19),
        (4.55, .89, 1.02, 1.09), (4.62, .82, .90, .98)])}
SPREAD = 11                                # points from the floor centre (0) over shoulder (6), glass base (7), roof edge (8) to the roof centre

def section(w, b, t, floor):
    """Half cross-section of a body, floor centre first."""
    h = t-b; q = min(max((h-.09)/.37, 0), 1); m = floor+(b-floor)*.52
    return [(0, floor), (.80*w, floor), (.955*w, floor+.05), (.99*w, floor+.17), (w, m), (.985*w, b-.075), (.945*w, b-.005),
            (.885*w, b+.025), ((.74-.09*q)*w, b+h*(.62+.25*q)), (.52*w, b+h*(.87+.10*q)), (.28*w, b+h*.985), (0, t)]

def glass_mask(c, name):
    """Which part of a body is window (R), black trim or shut line (G), lamp (B), chrome or reflector (A). u runs along the section, v along the car."""
    L = c["st"][-1][0]; w, h = 96*SPREAD+1, int(L*250)
    out = np.zeros((h, w, 4), np.float32)
    def fill(ch, u0, u1, v0, v1, r=.02, slant=0):         # one section step is about 35 cm
        m = .02+abs(slant)*(u1-u0); i0, i1 = max(int((v0-m)/L*h), 0), min(int((v1+m)/L*h)+2, h); j0, j1 = max(int((u0-.05)*96), 0), min(int((u1+.05)*96)+2, w)
        V, U = np.mgrid[i0:i1, j0:j1].astype(np.float32); U /= 96; v = V/h*L-slant*(U-u0)
        dx, dy = np.abs(U-(u0+u1)/2)*.35-(u1-u0)*.175+r, np.abs(v-(v0+v1)/2)-(v1-v0)/2+r
        d = np.hypot(np.maximum(dx, 0), np.maximum(dy, 0))+np.minimum(np.maximum(dx, dy), 0)-r
        out[i0:i1, j0:j1, ch] = np.maximum(out[i0:i1, j0:j1, ch], np.clip(.5-d/.005, 0, 1))
    (w0, w1, r0, r1), (s0, s1), (d0, d1, d2) = c["glass"], c["side"], c["doors"]
    fill(1, 6.97, 7.96, s0-.05, s1+.05, .06); fill(1, 8.10, 12, w0-.04, w1+.03, .06); fill(1, 8.12, 12, r0-.03, r1+.03, .06)
    fill(0, 8.2, 12, w0, w1, .05); fill(0, 8.24, 12, r0, r1, .05)
    for a, b in ((s0, d1-.045), (d1+.045, d2-.02), (d2+.02, s1)): fill(0, 7.06, 7.88, a, b, .03)
    for d in (d0, d1, d2): fill(1, 2.3, 7, d-.006, d+.006, 0, .02)
    fill(1, 2.28, 2.32, d0, d2, 0); fill(1, 0, 1.95, 0, L, 0)
    fill(1, 7.1, 12, w0-.22, w0-.212, 0); fill(1, 7.08, 7.105, .35, w0-.21, 0)                                       # bonnet
    if c["deck"] < L: fill(1, 7.1, 12, c["deck"], c["deck"]+.008, 0); fill(1, 7.08, 7.105, c["deck"], L-.12, 0)       # boot
    for d in (d1-.30, d2-.24): fill(1, 5.22, 5.46, d-.02, d+.19, .03); fill(3, 5.33, 5.41, d, d+.17, .012)                     # handles over a recess
    fill(3, 6.90, 6.99, s0-.08, s1+.08, .01)                                                                          # bright strip under the windows
    fill(1, 4.45, 6.35, .0, .47, .05, .05); fill(2, 4.6, 6.2, .03, .43, .05, .05)                                    # head lamps: two reflectors and a light bar
    fill(3, 5.05, 5.75, .07, .17, .05, .05); fill(3, 5.05, 5.75, .21, .31, .05, .05); fill(3, 4.68, 4.78, .05, .40, .01, .05)
    fill(1, 4.5, 6.4, L-.45, L, .05, -.05); fill(2, 4.6, 6.3, L-.43, L-.01, .05, -.05); fill(3, 5.05, 5.35, L-.36, L-.06, .02, -.05)
    if c["deck"] > L: fill(1, 7.25, 7.29, r1, L, 0); fill(1, 6.45, 12, L-.10, L-.09, 0)                             # tailgate
    im = bpy.data.images.new(name+" mask", w, h, float_buffer=False); im.colorspace_settings.name = "Non-Color"; im.alpha_mode = "CHANNEL_PACKED"
    im.pixels.foreach_set(out.ravel()); im.pack(); return im

def loft(c):
    """Closed body cage as (vertices, faces, uv per face corner)."""
    n = 2*SPREAD; L = c["st"][-1][0]; V, F, UV = [], [], []
    for y, w, b, t in c["st"]:
        half = section(w, b, t, c["floor"]+(.12 if y < .1 or y > L-.1 else 0))
        V += [(x, y, z) for x, z in half]+[(-x, y, z) for x, z in half[-2:0:-1]]
    for s in range(len(c["st"])-1):
        for i in range(n):
            k = (i+1) % n; F.append((s*n+i, s*n+k, (s+1)*n+k, (s+1)*n+i)); v0, v1 = c["st"][s][0]/L, c["st"][s+1][0]/L
            UV += [(i/n, v0), ((i+1)/n, v0), ((i+1)/n, v1), (i/n, v1)]
    for s in (0, len(c["st"])-1):
        for i in range(SPREAD):
            f = list(dict.fromkeys((s*n+i, s*n+i+1, s*n+(n-i-1) % n, s*n+(n-i) % n))); F.append(tuple(f)); UV += [(0, .5)]*len(f)
    return V, F, UV

def lathe(profile, n=48):
    """Spin (radius, x) points around the x axis."""
    a = np.arange(n)*2*pi/n; m = len(profile)
    V = [(x, r*cos(t), r*sin(t)) for r, x in profile for t in a]
    return V, [(i*n+k, i*n+(k+1) % n, (i+1)*n+(k+1) % n, (i+1)*n+k) for i in range(m-1) for k in range(n)]

def build(api):
    g = SimpleNamespace(**api); mat, mesh, box = g.mat, g.mesh, g.box; rng = np.random.default_rng(4)
    before = set(bpy.data.objects); link = g.sc.collection.objects.link
    bsdf = lambda m: m.node_tree.nodes["Principled BSDF"].inputs
    black, tyre = mat("lot black", (.012, .012, .013), .45), mat("lot tyre", (.018, .018, .019), .8)
    alloy = mat("lot alloy", (.42, .43, .45), .28); bsdf(alloy)["Metallic"].default_value = 1
    plate = mat("lot plate", (.55, .55, .52), .4); steel = mat("lot steel", (.16, .165, .17), .42); bsdf(steel)["Metallic"].default_value = .8
    concrete = mat("lot concrete", (.30, .295, .28), .9); led = mat("lot led", (1, .82, .6), emit=30)

    def grain(m, scale, lo, hi, bump=0):
        """Break up a material's colour, so it does not read as plastic."""
        nt = m.node_tree; n = nt.nodes.new("ShaderNodeTexNoise"); n.inputs["Scale"].default_value = scale; n.inputs["Detail"].default_value = 8
        tc = nt.nodes.new("ShaderNodeNewGeometry"); nt.links.new(tc.outputs["Position"], n.inputs["Vector"])
        r = nt.nodes.new("ShaderNodeMapRange"); nt.links.new(n.outputs[0], r.inputs[0]); r.inputs[1].default_value, r.inputs[2].default_value, r.inputs[3].default_value, r.inputs[4].default_value = .3, .7, lo, hi
        h = nt.nodes.new("ShaderNodeVectorMath"); h.operation = "SCALE"; h.inputs[0].default_value = bsdf(m)["Base Color"].default_value[:3]; nt.links.new(r.outputs[0], h.inputs["Scale"]); nt.links.new(h.outputs[0], bsdf(m)["Base Color"])
        if bump:
            b = nt.nodes.new("ShaderNodeBump"); b.inputs["Distance"].default_value = bump; nt.links.new(n.outputs[0], b.inputs["Height"]); nt.links.new(b.outputs[0], bsdf(m)["Normal"])
    grain(concrete, 9, .55, 1.15, .004)

    def many(name, boxes, material, bevel=0, parent=None):
        """Many boxes (centre, size) in one mesh."""
        V, F = [], []
        for c, s in boxes:
            k = len(V); V += [(c[0]+x*s[0]/2, c[1]+y*s[1]/2, c[2]+z*s[2]/2) for x in (-1, 1) for y in (-1, 1) for z in (-1, 1)]
            F += [tuple(k+i for i in f) for f in ((0,1,3,2),(4,6,7,5),(0,4,5,1),(2,3,7,6),(0,2,6,4),(1,5,7,3))]
        return mesh(name, V, F, material, parent, bevel)
    def smooth(o, angle=40):
        o.data.shade_smooth(); o.data.set_sharp_from_angle(angle=radians(angle)); return o
    def tube(name, r0, r1, z0, z1, material, at, n=24):
        a = np.arange(n)*2*pi/n; V = [(at[0]+r*cos(t), at[1]+r*sin(t), z) for r, z in ((r0, z0), (r1, z1)) for t in a]
        return smooth(mesh(name, V, [(k, (k+1) % n, n+(k+1) % n, n+k) for k in range(n)]+[tuple(range(n, 2*n))], material))

    # Parked cars -------------------------------------------------------------------------------------------------------
    def body_paint(name, c):
        m = mat(name+" paint", (.5, .5, .5), .3, coat=1); nt = m.node_tree; new, lk = nt.nodes.new, nt.links.new; b = bsdf(m)
        b["Coat Roughness"].default_value = .04; b["Metallic"].default_value = .35
        t = new("ShaderNodeTexImage"); t.image = glass_mask(c, name); t.extension = "EXTEND"; s = new("ShaderNodeSeparateColor"); lk(t.outputs[0], s.inputs[0])
        uv = new("ShaderNodeSeparateXYZ"); lk(new("ShaderNodeTexCoord").outputs["UV"], uv.inputs[0]); back = new("ShaderNodeMath"); back.operation = "GREATER_THAN"; back.inputs[1].default_value = .5; lk(uv.outputs[1], back.inputs[0])
        fold = new("ShaderNodeMath"); fold.operation = "PINGPONG"; fold.inputs[1].default_value = .5; lk(uv.outputs[0], fold.inputs[0])       # both sides share the mask
        both = new("ShaderNodeMath"); both.operation = "MULTIPLY"; both.inputs[1].default_value = 2; lk(fold.outputs[0], both.inputs[0])
        at = new("ShaderNodeCombineXYZ"); lk(both.outputs[0], at.inputs[0]); lk(uv.outputs[1], at.inputs[1]); lk(at.outputs[0], t.inputs["Vector"])
        def mixed(fac, a, b_, kind="RGBA"):
            x = new("ShaderNodeMix"); x.data_type = kind; lk(fac, x.inputs[0]); i = [q for q in x.inputs if q.type == ("RGBA" if kind == "RGBA" else "VALUE")][-2:]
            for q, v in zip(i, (a, b_)):
                if hasattr(v, "is_output"): lk(v, q)
                else: q.default_value = v
            return next(o for o in x.outputs if o.type == ("RGBA" if kind == "RGBA" else "VALUE"))
        lamp = mixed(t.outputs["Alpha"], mixed(back.outputs[0], (.05, .052, .056, 1), (.42, .010, .007, 1)), mixed(back.outputs[0], (.75, .76, .78, 1), (.55, .30, .28, 1)))
        col = new("ShaderNodeObjectInfo").outputs["Color"]
        body = mixed(s.outputs[2], mixed(s.outputs[1], col, (.008, .008, .009, 1)), lamp); bright = mixed(s.outputs[2], (.62, .63, .65, 1), lamp)
        lk(mixed(s.outputs[0], mixed(t.outputs["Alpha"], body, bright), (.006, .007, .008, 1)), b["Base Color"])
        lk(mixed(s.outputs[0], mixed(t.outputs["Alpha"], mixed(s.outputs[1], .35, 0., "FLOAT"), 1., "FLOAT"), 0., "FLOAT"), b["Metallic"])
        lk(mixed(s.outputs[0], mixed(s.outputs[2], .32, .12, "FLOAT"), .08, "FLOAT"), b["Roughness"]); lk(mixed(s.outputs[0], 1., .0, "FLOAT"), b["Coat Weight"]); return m

    def make_wheel(name, R):
        t = mesh(name+" tyre", *lathe([(r*R, x) for r, x in ((.62, -.10), (.70, -.112), (.88, -.118), (.965, -.10), (1, -.07), (1, .07), (.965, .10), (.88, .118), (.70, .112), (.66, .10))]), tyre)
        V, F = lathe([(r*R, x) for r, x in ((.665, .100), (.675, .109), (.64, .108), (.615, .085), (.60, .03))]); F = list(F)
        for s in range(5):                                     # five split spokes
            for off in (-.13, .13):
                a = 2*pi*s/5; k = len(V)
                for r, wide, x, o in ((.10, .035, .085, off*.35), (.63, .026, .088, off)):
                    for sx in (0, -.035):
                        for e in (-1, 1): V.append((x+sx, R*r*cos(a+o)-e*wide*sin(a+o), R*r*sin(a+o)+e*wide*cos(a+o)))
                F += [tuple(k+i for i in f) for f in ((0, 1, 5, 4), (2, 6, 7, 3), (0, 4, 6, 2), (1, 3, 7, 5))]
        h, hf = lathe([(.001, .095), (.05, .095), (.06, .08)], 24); F += [tuple(len(V)+i for i in f) for f in hf]; V += h
        rimo = mesh(name+" rim", V, F, alloy)
        d = mesh(name+" well", *lathe([(.001, .015), (.62*R, .015)], 32), black)
        disc = mesh(name+" disc", *lathe([(.06, .035), (.42*R, .035), (.42*R, .02)], 32), steel)
        return [smooth(o, 35) for o in (t, rimo, d, disc)]

    parts = {}
    for name, c in CARS.items():
        L = c["st"][-1][0]; V, F, UV = loft(c); m = body_paint(name, c); o = mesh(name+" body", V, F, m); o.data.materials.append(black)
        o.data.uv_layers.new(name="uv").data.foreach_set("uv", np.array(UV, np.float32).ravel())
        bm = bmesh.new(); bm.from_mesh(o.data); bmesh.ops.recalc_face_normals(bm, faces=bm.faces); bm.to_mesh(o.data); bm.free()
        sub = o.modifiers.new("s", "SUBSURF"); sub.levels = 3
        cuts = []
        for y in c["axles"]:
            for s in (-1, 1):
                a = np.linspace(0, 2*pi, 48, endpoint=False); R = c["tyre"]+.05; x0, x1 = s*.60, s*1.2
                k = mesh("cut", [(x, y+R*cos(t), c["tyre"]+R*sin(t)) for x in (x0, x1) for t in a], [(i, (i+1) % 48, 48+(i+1) % 48, 48+i) for i in range(48)]+[tuple(range(47, -1, -1)), tuple(range(48, 96))], black)
                bm = bmesh.new(); bm.from_mesh(k.data); bmesh.ops.recalc_face_normals(bm, faces=bm.faces); bm.to_mesh(k.data); bm.free()
                b = o.modifiers.new("arch", "BOOLEAN"); b.object = k; b.solver = "MANIFOLD"; b.material_mode = "TRANSFER"; cuts.append(k)
        me = bpy.data.meshes.new_from_object(o.evaluated_get(bpy.context.evaluated_depsgraph_get())); o.modifiers.clear(); o.data = me; smooth(o, 38)
        for k in cuts: bpy.data.objects.remove(k)
        z0, belt = c["floor"], c["st"][3][2]; hi = c["st"][0][2]
        slats = [((0, .002, z), (.98, .05, .012)) for z in np.linspace(hi-.17, hi-.045, 5)]
        bits = [many(name+" grille", [((0, .012, hi-.105), (1.02, .05, .16)), ((0, .02, z0+.19), (1.2, .05, .11)), ((0, L-.02, z0+.17), (1.25, .06, .16))], black, .02),
                many(name+" slats", slats, steel), many(name+" plates", [((0, -.02, z0+.27), (.52, .012, .11)), ((0, L+.008, hi+.08 if name != "sedan" else .66), (.52, .012, .11))], plate, .004)]
        if name != "sedan": bits.append(many(name+" garnish", [((0, L-.005, hi+.17), (.66, .03, .035))], steel, .008))
        mir_y, mir_z = c["side"][0]+.08, c["st"][7][2]+.09
        mirrors = many(name+" mirrors", [((s*1.0, mir_y, mir_z), (.19, .11, .13)) for s in (-1, 1)], m, .045); mirrors.data.uv_layers.new(name="uv").data.foreach_set("uv", np.tile([.17, .5], 48).astype(np.float32))
        bits.append(many(name+" mirror arms", [((s*.89, mir_y, mir_z-.055), (.14, .05, .03)) for s in (-1, 1)], black, .01))
        if name == "suv": bits.append(many("suv rails", [((s*.60, 3.05, 1.655), (.035, 1.9, .035)) for s in (-1, 1)], steel, .015))
        parts[name] = (L, c, [o, mirrors], bits, make_wheel(name, c["tyre"]))

    def park(kind, x, y, turn, colour, steer=0):
        L, c, painted, bits, wheel = parts[kind]; root = bpy.data.objects.new(kind, None); link(root)
        root.location = (x, y, 0); root.rotation_euler.z = turn
        def add(src, loc=(0, -L/2, 0), rot=0, roll=0):
            o = bpy.data.objects.new(src.name, src.data); link(o); o.parent = root; o.location = loc; o.rotation_euler = (roll, 0, rot); o.color = (*colour, 1)
            for md in src.modifiers: n = o.modifiers.new("b", "BEVEL"); n.width, n.segments = md.width, md.segments
        for o in painted+bits: add(o)
        for i, ay in enumerate(c["axles"]):
            for s in (-1, 1):
                for o in wheel: add(o, (s*(c["st"][8][1]-.125), ay-L/2, c["tyre"]), (0 if s > 0 else pi)+(steer if i == 0 else 0), rng.uniform(0, 6))

    park("sedan", 8.45, .62, radians(-.8), (.11, .118, .13))
    park("suv", -8.45, .66, radians(.7), (.035, .05, .075))
    park("hatch", -11.1, .95, radians(-.5), (.22, .225, .23))
    park("hatch", 9.4, 7.95, radians(90.6), (.085, .008, .009), .12)
    for _, _, painted, bits, wheel in parts.values():
        for o in painted+bits+wheel: bpy.data.objects.remove(o)

    # The strip lights exist to shape the CLS; on the other cars' windows they would be white rectangles.
    calm = bpy.data.collections.new("parked"); [calm.objects.link(o) for o in set(bpy.data.objects)-before if o.type == "MESH"]
    for o in before:
        if o.type == "LIGHT" and o.data.name.startswith("a"): o.light_linking.receiver_collection = calm
    for c in calm.collection_objects: c.light_linking.link_state = "EXCLUDE"

    # A car under a fitted cover: its height field with the hollows filled, then cloth hanging in folds from the edge.
    def covered(x, y, turn, c, colour):
        st = np.array(c["st"]); L = st[-1, 0]; yy = np.linspace(0, L, 96); xx = np.linspace(-1.0, 1.0, 41); Z = np.empty((96, 41))
        for i, v in enumerate(yy):
            sec = np.array(section(*[np.interp(v, st[:, 0], st[:, k]) for k in (1, 2, 3)], .2))[5:]; Z[i] = np.interp(np.abs(xx), sec[::-1, 0], sec[::-1, 1])
        for _ in range(3):
            p = np.pad(Z, 1, mode="edge"); Z = np.maximum((p[:-2, 1:-1]+p[2:, 1:-1]+p[1:-1, :-2]+p[1:-1, 2:])/4, Z-.012)      # taut over the hollows
        for s in (-1, 1): Z += .055*np.exp(-((xx[None]-s*.93)/.10)**2-((yy[:, None]-c["side"][0]-.08)/.13)**2)             # mirrors push out
        n, top, skirt = 420, 34, 20; t = np.arange(n)*2*pi/n; k = 2/5.0
        ox, oy = .955*np.sign(np.cos(t))*np.abs(np.cos(t))**k, (L/2+.02)*np.sign(np.sin(t))*np.abs(np.sin(t))**k
        arc = np.concatenate([[0], np.cumsum(np.hypot(np.diff(ox), np.diff(oy)))])
        def at(px, py):
            u, v = np.clip((px+1)/2*40, 0, 39.999), np.clip((py+L/2)/L*95, 0, 94.999); i, j = v.astype(int), u.astype(int); a, b = v-i, u-j
            return (Z[i, j]*(1-b)+Z[i, j+1]*b)*(1-a)+(Z[i+1, j]*(1-b)+Z[i+1, j+1]*b)*a
        folds = sum(a*np.sin(arc*f+p) for a, f, p in zip((.5, .35, .3, .2), (5.1, 8.7, 13.9, 21), rng.uniform(0, 6, 4))); folds = np.abs(folds)**.8*np.sign(folds)
        V = []
        for s in np.linspace(0, 1, top)[1:]**.8: V.append(np.stack([ox*s, oy*s, at(ox*s, oy*s)+.02-.02*s**8], 1))
        ze = V[-1][:, 2]
        for s in np.linspace(0, 1, skirt)[1:]:
            out = 1+.035*np.sin(min(s*4, pi/2))-.05*s+folds*.028*s**1.3; V.append(np.stack([ox*out, oy*(1+(out-1)*.5), ze+(.07+.025*np.abs(folds)-ze)*s], 1))
        V = np.concatenate([[[0, 0, at(np.zeros(1), np.zeros(1))[0]+.02]], *V]); rows = (len(V)-1)//n
        F = [(0, 1+i, 1+(i+1) % n) for i in range(n)]+[(1+r*n+i, 1+(r+1)*n+i, 1+(r+1)*n+(i+1) % n, 1+r*n+(i+1) % n) for r in range(rows-1) for i in range(n)]
        cloth = mat("car cover", colour, .62); bsdf(cloth)["Sheen Weight"].default_value = .25; 
        nt = cloth.node_tree; new, lk = nt.nodes.new, nt.links.new; co = new("ShaderNodeTexCoord").outputs["Object"]
        h = 0
        def m_(op, a, b):
            q = new("ShaderNodeMath"); q.operation = op
            for sock, v in zip(q.inputs, (a, b)):
                if isinstance(v, (int, float)): sock.default_value = v
                else: lk(v, sock)
            return q.outputs[0]
        for scale, turn_, amount in (((3.2, .7, 1), .5, .5), ((2.6, .6, 1), -.8, .5), ((60, 60, 60), 0, .02)):       # creases run both ways across the cloth
            mp = new("ShaderNodeMapping"); lk(co, mp.inputs[0]); mp.inputs["Scale"].default_value = scale; mp.inputs["Rotation"].default_value = (0, 0, turn_)
            q = new("ShaderNodeTexNoise"); q.inputs["Scale"].default_value = 1; q.inputs["Detail"].default_value = 1; lk(mp.outputs[0], q.inputs["Vector"])
            h = m_("ADD", h, m_("MULTIPLY", m_("ABSOLUTE", m_("SUBTRACT", q.outputs[0], .5), 0), amount))
        sx = new("ShaderNodeSeparateXYZ"); lk(co, sx.inputs[0])
        seam = m_("MAXIMUM", m_("COMPARE", m_("ABSOLUTE", sx.outputs[0], 0), .56), m_("COMPARE", m_("ABSOLUTE", sx.outputs[1], 0), 1.05))
        for q in nt.nodes:
            if q.type == "MATH" and q.operation == "COMPARE": q.inputs[2].default_value = .006
        h = m_("SUBTRACT", h, m_("MULTIPLY", seam, .12))
        b = new("ShaderNodeBump"); b.inputs["Distance"].default_value = .16; lk(h, b.inputs["Height"]); lk(b.outputs[0], bsdf(cloth)["Normal"])
        o = mesh("covered car", V.tolist(), F, cloth); o.data.shade_smooth(); o.location = (x, y, 0); o.rotation_euler.z = turn
        for ay in c["axles"]:
            for s in (-1, 1): w = mesh("cover tyre", *lathe([(.2, -.1), (.33, -.1), (.33, .1), (.2, .1)], 32), tyre); w.location = (x+s*.78, y+ay-L/2, .33)
    covered(11.25, .70, radians(.9), CARS["hatch"], (.21, .22, .235))

    # Lamp posts --------------------------------------------------------------------------------------------------------
    def post(x, y, head, height, power=0, aim=None, colour=(1, .70, .40), size=96, base=.62):
        tube("post base", .24, .24, 0, base, concrete, (x, y)); box("post foot", (x, y, base+.012), (.30, .30, .024), steel)
        tube("post", .085, .058, base, height, steel, (x, y))
        d = Vector((head[0]-x, head[1]-y, 0)); turn = Matrix.Rotation(d.to_track_quat("Y", "Z").to_euler().z, 4, "Z")
        many("post bolts", [((x+a*.115, y+b*.115, base+.04), (.03, .03, .05)) for a in (-1, 1) for b in (-1, 1)], steel)
        lamp = [many("lamp arm", [((0, d.length/2-.1, height-.06), (.06, d.length-.2, .07))], steel, .015), box("lamp head", (0, d.length, height-.05), (.34, .74, .085), steel, None, .03),
                many("lamp fins", [((k*.045, d.length-.08, height+.012), (.012, .42, .05)) for k in range(-3, 4)], steel)]
        glow = many("lamp led", [((a*.08, d.length+b*.13, height-.097), (.12, .10, .01)) for a in (-1, 1) for b in (-2, -1, 0, 1, 2)], led); glow.visible_diffuse = False
        for o in lamp+[glow]: o.matrix_world = Matrix.Translation((x, y, 0)) @ turn
        if not power: return
        l = bpy.data.lights.new("lot lamp", "SPOT"); l.energy = power; l.spot_size = radians(size); l.spot_blend = 1; l.shadow_soft_size = .25; l.color = colour
        o = bpy.data.objects.new("lot lamp", l); link(o); o.location = (*head[:2], height-.13); o.rotation_euler = (Vector((*aim, 0))-o.location).to_track_quat("-Z", "Y").to_euler(); return l

    post(7.0, 4.3, (4.9, 3.2), 8.9)                                              # stands for the "pool" spot over the CLS
    post(7.4, 9.75, (7.4, 8.75), 7.5, 1250, (7.6, 7.2), size=84)
    far = post(15.7, 6.6, (14.7, 6.4), 7.5, 1100, (12.6, 4.9), size=84)
    post(-7.6, 9.75, (-7.6, 8.75), 7.5, 420, (-7.8, 6.8), size=80)
    post(16.6, 13.8, (16.0, 12.8), 7.5)
    for f, v in ((-60, 1), (-59, .35), (-57, 1), (-22, 1), (-21, .5), (-20, .9), (-19, .3), (-17, 1), (22, 1), (23, .4), (24, 1), (61, 1), (62, .45), (64, 1)):
        far.energy = 1100*v; far.keyframe_insert("energy", frame=f+1+g.INTRO)     # a tired ballast

    for x in (4.9, 8.0, 11.1, 14.2, -4.9, -8.0):                                  # path lights on the verge
        tube("path light", .055, .055, 0, .74, black, (x, 9.62), 20); tube("path light cap", .062, .058, .86, .93, black, (x, 9.62), 20); tube("path light glow", .045, .045, .74, .86, led, (x, 9.62), 20).visible_diffuse = False
        l = bpy.data.lights.new("path light", "POINT"); l.energy = 9; l.color = (1, .74, .46); l.shadow_soft_size = .05; o = bpy.data.objects.new("path light", l); link(o); o.location = (x, 9.62, 1.02)

    # Kerb, wheel stops, sign, drain --------------------------------------------------------------------------------------
    kerb = lambda x0, x1, y: [((x, y, .06), (.905, .15, .13)) for x in np.arange(x0+.455, x1, .912)]
    many("kerb", kerb(3.7, 15.2, 9.2)+kerb(-24, -3.75, 9.2)+[((15.2, y, .06), (.15, .905, .13)) for y in np.arange(1.4, 9.2, .912)]
         +[((s*3.72, y, .06), (.15, .905, .13)) for s in (-1, 1) for y in np.arange(9.6, 26, .912)], concrete, .018)
    many("wheel stops", [((x+rng.uniform(-.05, .05), -1.86+rng.uniform(-.03, .03), .052), (1.75, .15, .105)) for x in (-11.2, -8.4, -5.6, 5.6, 8.4, 11.2)], concrete, .025)
    g.sc.view_layers[0].update()

    many("drain frame", [((6.7+a, 5.9+b, .004), s) for a, b, s in ((-.27, 0, (.05, .59, .012)), (.27, 0, (.05, .59, .012)), (0, .27, (.59, .05, .012)), (0, -.27, (.59, .05, .012)))], steel)
    many("drain bars", [((6.7+k*.055, 5.9, .003), (.026, .5, .01)) for k in range(-4, 5)], steel); many("drain hole", [((6.7, 5.9, .001), (.5, .5, .002))], mat("lot hole", (.001, .001, .001), 1))

    tar = mat("lot tar", (.035, .037, .04), .75); bsdf(tar)["Specular IOR Level"].default_value = .1                                  # crack sealing: thin glossy ribbons over the asphalt
    V, F = [], []
    for x, y, a, n in ((4.6, 7.9, -.25, 60), (13.8, 5.2, 2.75, 50), (-4.9, 4.6, 2.9, 70), (9.9, 5.0, 1.75, 22), (-9.0, 7.6, -.2, 34), (5.5, 3.1, -1.4, 26)):
        p = np.array([x, y]); a0 = a
        for i in range(n):
            a += rng.normal(0, .22)+(a0-a)*.12; d = np.array([cos(a), sin(a)]); w = .02*(1+.35*sin(i*.9+x)*sin(i*.37))*min(1, (n-i)/5, (i+1)/3); q = np.array([-d[1], d[0]])*max(w, .004)
            V += [(*(p+q), .003), (*(p-q), .003)]; p = p+d*.12
            if i: k = len(V); F.append((k-4, k-3, k-1, k-2))
    mesh("tar", V, F, tar)

    # Oil under where engines have stood. It goes into the asphalt's own colour, so it has no edge to catch the light.
    base = next(l for l in g.ground.node_tree.links if l.to_socket.name == "Base Color"); clean, target = base.from_socket, base.to_socket
    new, lk = g.ground.node_tree.nodes.new, g.ground.node_tree.links.new; dirt = 0
    wob = new("ShaderNodeTexNoise"); wob.inputs["Scale"].default_value = 4.5; wob.inputs["Detail"].default_value = 5; lk(g.pos, wob.inputs["Vector"])
    for x, y, r, k in ((5.55, -.75, .42, .55), (5.8, .1, .16, .5), (-5.5, -.6, .36, .55), (-5.75, .35, .13, .45), (8.3, 5.2, .30, .35), (-3.0, -.9, .20, .35)):
        d = new("ShaderNodeVectorMath"); d.operation = "DISTANCE"; lk(g.pos, d.inputs[0]); d.inputs[1].default_value = (x, y, 0)
        m = new("ShaderNodeMapRange"); m.interpolation_type = "SMOOTHSTEP"; lk(g.math_node("ADD", d.outputs["Value"], g.math_node("MULTIPLY", wob.outputs[0], r*1.6)), m.inputs[0])
        for i, v in zip((1, 2, 3, 4), (r*.85, r*1.6, k, 0)): m.inputs[i].default_value = v
        dirt = g.math_node("ADD", dirt, m.outputs[0])
    s = new("ShaderNodeVectorMath"); s.operation = "SCALE"; lk(clean, s.inputs[0]); lk(g.math_node("SUBTRACT", 1, dirt), s.inputs["Scale"]); lk(s.outputs[0], target)

    # Puddles in shallow hollows: x, y, radius across and along, turn, placed for what they mirror (an object h high shows at 3.2/(3.2+h) of its distance). Clear of the rear tyres' burnout and of the strip the page continues from.
    # Water mirrors through a ray portal, because the reflected ray then still counts as the camera's: it meets the sky, skyline
    # and lamps exactly as the camera sees them, not the brighter set the car's paint is given.
    PUDDLES = ((8.2, 5.7, 2.9, .75, -.25),      # along the gutter to the drain; from the opening camera: path light and hatch
               (4.1, 2.1, .62, 2.0, -.25),       # the hatch's bright sill, warm trees and lamp post; from above: the lamp itself
               (-2.1, -.5, .70, 1.75, .45),   # tail lamp and the CLS's side
               (-1.05, -2.55, 1.35, .60, -.15),  # bumper lights
               (-2.35, 6.1, .55, 1.9, .12))     # head lamps on the way in
    mn = g.math_node; low = -9.
    def ripple(scale, detail):
        n = new("ShaderNodeTexNoise"); n.inputs["Scale"].default_value = scale; n.inputs["Detail"].default_value = detail; lk(g.pos, n.inputs["Vector"]); return n
    for x, y, rx, ry, turn in PUDDLES:
        q = [mn("ADD", mn("MULTIPLY", mn("SUBTRACT", g.X_, x), a/k), mn("MULTIPLY", mn("SUBTRACT", g.Y_, y), b/k)) for a, b, k in ((cos(turn), sin(turn), rx), (-sin(turn), cos(turn), ry))]
        low = mn("MAXIMUM", low, mn("SUBTRACT", 1, mn("SQRT", mn("ADD", mn("MULTIPLY", q[0], q[0]), mn("MULTIPLY", q[1], q[1])), 0)))
    shape = mn("ADD", mn("MULTIPLY", mn("SUBTRACT", ripple(1.7, 4).outputs[0], .5), 1.3), mn("MULTIPLY", mn("SUBTRACT", ripple(60, 2).outputs[0], .5), .16))      # hollows, then single stones
    depth = mn("ADD", low, shape)
    def step(lo, hi):
        m = new("ShaderNodeMapRange"); m.interpolation_type = "SMOOTHSTEP"; lk(depth, m.inputs[0]); m.inputs[1].default_value, m.inputs[2].default_value = lo, hi; return m.outputs[0]
    inside = mn("MULTIPLY", mn("GREATER_THAN", low, -1.4), mn("GREATER_THAN", g.Y_, -4.1))
    water, damp = mn("MULTIPLY", step(.08, .13), inside), mn("MULTIPLY", step(-.10, .10), inside)
    wet = new("ShaderNodeVectorMath"); wet.operation = "SCALE"; lk(s.outputs[0], wet.inputs[0]); lk(mn("SUBTRACT", 1, mn("ADD", mn("MULTIPLY", damp, .18), mn("ADD", mn("MULTIPLY", water, .22), mn("MULTIPLY", mn("MULTIPLY", step(.10, .7), inside), .10)))), wet.inputs["Scale"]); lk(wet.outputs[0], target)
    # A slow swell, plus a new random tilt for every camera sample: that is roughness, which the portal lacks. At a low angle it
    # draws a lamp out into one soft upright streak.
    tilt = new("ShaderNodeVectorMath"); tilt.operation = "MULTIPLY_ADD"; lk(ripple(1.5, 0).outputs["Color"], tilt.inputs[0]); tilt.inputs[1].default_value = (.012, .012, 0); tilt.inputs[2].default_value = (-.006, -.006, 1)
    for k in (7919., 5231.):               # two of them, so the streak thins out towards its ends
        far_ = new("ShaderNodeVectorMath"); far_.operation = "SCALE"; far_.inputs["Scale"].default_value = k; lk(g.pos, far_.inputs[0])
        dice = new("ShaderNodeTexWhiteNoise"); lk(far_.outputs[0], dice.inputs["Vector"]); more = new("ShaderNodeVectorMath"); more.operation = "MULTIPLY_ADD"
        lk(dice.outputs["Color"], more.inputs[0]); more.inputs[1].default_value = (.012, .012, 0); more.inputs[2].default_value = (-.006, -.006, 0)
        both_ = new("ShaderNodeVectorMath"); lk(tilt.outputs[0], both_.inputs[0]); lk(more.outputs[0], both_.inputs[1]); tilt = both_
    flat = new("ShaderNodeVectorMath"); flat.operation = "NORMALIZE"; lk(tilt.outputs[0], flat.inputs[0])
    ray = new("ShaderNodeVectorMath"); ray.operation = "SCALE"; ray.inputs["Scale"].default_value = -1; lk(new("ShaderNodeNewGeometry").outputs["Incoming"], ray.inputs[0])
    away = new("ShaderNodeVectorMath"); away.operation = "REFLECT"; lk(ray.outputs[0], away.inputs[0]); lk(flat.outputs[0], away.inputs[1])
    above = new("ShaderNodeVectorMath"); lk(g.pos, above.inputs[0]); above.inputs[1].default_value = (0, 0, .0005)
    mirror = new("ShaderNodeBsdfRayPortal"); lk(above.outputs[0], mirror.inputs["Position"]); lk(away.outputs[0], mirror.inputs["Direction"])
    fres = new("ShaderNodeFresnel"); fres.inputs["IOR"].default_value = 1.6      # water is 1.33; the lot is lit brighter than a real night, so the mirror is helped to keep up
    see = new("ShaderNodeSeparateXYZ"); lk(new("ShaderNodeNewGeometry").outputs["Incoming"], see.inputs[0]); steep = see.outputs[2]      # from above the lamp may only glow
    out = next(n for n in g.ground.node_tree.nodes if n.type == "OUTPUT_MATERIAL").inputs["Surface"]; dry = out.links[0].from_socket
    both = new("ShaderNodeMixShader"); lk(mn("MULTIPLY", mn("MULTIPLY", water, fres.outputs[0]), mn("SUBTRACT", 1, mn("MULTIPLY", mn("MULTIPLY", steep, steep), .8))), both.inputs[0]); lk(dry, both.inputs[1]); lk(mirror.outputs[0], both.inputs[2]); lk(both.outputs[0], out)

    bpy.context.view_layer.update()
    for o in set(bpy.data.objects)-before:                                        # the ways the CLS drives, and the strip the page continues from, stay clear
        if o.type != "MESH": continue
        P = np.array([o.matrix_world @ v.co for v in o.data.vertices]); x, y, z = np.abs(P[:, 0]), P[:, 1], P[:, 2]
        assert not ((x < 1.6) & (y > -2) & (y < 27) | (x < 2.5) & (y < 3) | (x < 15) & (y < -4.2)).any(), o.name+" is in the way"
