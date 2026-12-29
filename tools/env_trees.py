"""Trees, hedge and grass behind the lot, and fallen leaves that the car stirs up. build(api) is called by scene.py."""
import bpy
import numpy as np
from math import pi, radians
from mathutils import Vector

VERGE_Y, VERGE_X, GATE = 9.2, 15.2, 3.7      # planting starts behind y, right of x; the car drives in through the gate
SOIL = .10                                   # top of the earth, just under the kerb (env_lot.py)
LEAF_END = -4.2                              # the page's flat colour takes over just below this in the last frame

def unit(v): return v/np.maximum(np.linalg.norm(v, axis=-1, keepdims=True), 1e-9)

def np_mesh(name, V, F, mats, tint=None, slot=None, smooth=False):
    """Mesh from arrays; every face has the same number of corners. tint is one 0..1 value per vertex."""
    me = bpy.data.meshes.new(name); F = np.asarray(F, np.int32); n, k = F.shape
    me.vertices.add(len(V)); me.vertices.foreach_set("co", np.asarray(V, np.float32).ravel())
    me.loops.add(n*k); me.loops.foreach_set("vertex_index", F.ravel())
    me.polygons.add(n); me.polygons.foreach_set("loop_start", np.arange(0, n*k, k, dtype=np.int32))
    me.polygons.foreach_set("use_smooth", np.full(n, smooth))
    for m in mats: me.materials.append(m)
    if slot is not None: me.polygons.foreach_set("material_index", np.asarray(slot, np.int32))
    if tint is not None: me.attributes.new("tint", "FLOAT", "POINT").data.foreach_set("value", np.asarray(tint, np.float32))
    me.update(calc_edges=True); return me

def leaf_cards(P, normal, size, rng, fold=.25):
    """Two triangles per leaf, folded along the midrib."""
    n = len(P); a = unit(np.cross(normal, rng.normal(size=(n, 3)))); b = np.cross(normal, a); s = (size*rng.uniform(.7, 1.25, n))[:, None]
    V = np.stack([P-a*s*.5, P+(b*.36+normal*fold*.4)*s, P+a*s*.55, P-(b*.36-normal*fold*.4)*s], 1).reshape(-1, 3)
    i = np.arange(n)[:, None]*4
    return V, np.concatenate([i+[0, 2, 1], i+[0, 3, 2]])

def foliage(mat, name, ramp, translucent=.55):
    """Leaf surface: colour picked per leaf from ramp, lets light through from behind."""
    m = mat(name, ramp[0][1], .55); nt = m.node_tree; new, link = nt.nodes.new, nt.links.new
    at = new("ShaderNodeAttribute"); at.attribute_name = "tint"
    cr = new("ShaderNodeValToRGB"); link(at.outputs["Fac"], cr.inputs[0]); e = cr.color_ramp.elements
    while len(e) < len(ramp): e.new(.5)
    for el, (p, c) in zip(e, ramp): el.position = p; el.color = (*c, 1)
    b = nt.nodes["Principled BSDF"]; link(cr.outputs[0], b.inputs["Base Color"]); b.inputs["Emission Strength"].default_value = 0
    b.inputs["Specular IOR Level"].default_value = 0        # one of the strips that shape the car hangs inside a crown and turned it white
    t = new("ShaderNodeBsdfTranslucent"); link(cr.outputs[0], t.inputs[0])
    mx = new("ShaderNodeMixShader"); mx.inputs[0].default_value = translucent; link(b.outputs[0], mx.inputs[1]); link(t.outputs[0], mx.inputs[2])
    link(mx.outputs[0], next(n for n in nt.nodes if n.type == "OUTPUT_MATERIAL").inputs[0]); return m

def tree(name, seed, mats, stems, height, crown, spread, droop, leaves):
    """crown is where the first boughs leave the stem, as a share of height."""
    rng = np.random.default_rng(seed); V, F, twigs, nv = [], [], [], 0
    todo = []
    for s in range(stems):
        a = 2*pi*(s+rng.uniform(0, .5))/stems; lean = .0 if stems == 1 else .32
        todo.append((np.array([np.cos(a), np.sin(a), 0])*.07*(stems > 1), unit(np.array([np.cos(a)*lean, np.sin(a)*lean, 1.])), height*rng.uniform(.85, 1), .085 if stems == 1 else .055, 0))
    while todo:
        p, d, length, rad, level = todo.pop(); n = (9, 6, 4, 3)[level]; pts, dirs = [p], [d]
        for i in range(n):
            pull = np.array([0, 0, (.05, .10-droop, -.02-droop, -droop)[level]])
            d = unit(d+rng.normal(size=3)*(.07, .13, .2, .25)[level]+pull); p = p+d*length/n; pts.append(p); dirs.append(d)
        pts, dirs = np.array(pts), np.array(dirs); t = np.linspace(0, 1, n+1); r = rad*(1-.75*t)
        if level == 0: r *= 1+.7*np.exp(-t*height/.18)                       # root flare
        sides = (9, 6, 4, 3)[level]; e1 = unit(np.cross(dirs, [.31, .95, .05])); e2 = np.cross(dirs, e1); a = np.arange(sides)*2*pi/sides
        V.append((pts[:, None]+r[:, None, None]*(e1[:, None]*np.cos(a)[:, None]+e2[:, None]*np.sin(a)[:, None])).reshape(-1, 3))
        i, j = np.mgrid[0:n, 0:sides]; q = lambda i, j: nv+i*sides+j % sides
        F.append(np.stack([q(i, j), q(i, j+1), q(i+1, j+1), q(i+1, j)], -1).reshape(-1, 4)); nv += len(V[-1])
        if level >= 2: twigs.append((pts, level))
        if level == 3: continue
        kids = (int(15/stems**.5), 7, 5)[level]; start = (crown, .25, .2)[level]
        for c in range(kids):
            u = start+(1-start)*(c+rng.uniform(0, .9))/kids; k = min(int(u*n), n-1); at = pts[k]+(pts[k+1]-pts[k])*(u*n-k)
            a = c*2.4+rng.uniform(-.5, .5); side = unit(np.cross(dirs[k], [np.cos(a), np.sin(a), .1]))
            out = unit(dirs[k]*(.45, .6, .7)[level]+side)
            size = (spread*(1.05-.55*max(u-start, 0)/(1-start)), length*.5*(1.1-.5*u), length*.55)[level]*rng.uniform(.75, 1.15)
            todo.append((at, out, size, max(r[k]*.5, .004), level+1))
    wood = np.concatenate(V); wf = np.concatenate(F)
    reach = np.array([np.linalg.norm(t[0][-1]-t[0][0]) for t in twigs]); pick = rng.choice(len(twigs), leaves, p=reach/reach.sum()); P = np.empty((leaves, 3))
    for i, w in enumerate(pick):
        pts = twigs[w][0]; u = rng.uniform(.15, 1)*(len(pts)-1); k = min(int(u), len(pts)-2); P[i] = pts[k]+(pts[k+1]-pts[k])*(u-k)
    P += rng.normal(size=P.shape)*.10; P[:, 2] = np.maximum(P[:, 2], .35)
    normal = unit(rng.normal(size=P.shape)*.75+[0, 0, .8])
    LV, LF = leaf_cards(P, normal, .105, rng)
    patch = rng.uniform(size=len(twigs))[pick]*.5+rng.uniform(size=leaves)*.5       # neighbours turn colour together
    LF = np.concatenate([LF, LF[:, :1]], 1)                                         # placeholder corner, split off below
    return np_mesh(name+" wood", wood, wf, [mats[0]], smooth=True), np_mesh(name+" leaves", LV, LF[:, :3], [mats[1]], np.repeat(patch, 4))

def fallen_leaf():
    """A five-lobed leaf, 1 unit across, slightly cupped."""
    r = np.array([.5, .27, .47, .2, .36, .12, .05, .12, .36, .2, .47, .27]); a = pi/2+np.arange(12)*2*pi/12
    rim = np.stack([r*np.cos(a), r*np.sin(a), .55*r**2+.05*np.sin(3*a)], 1)
    return np.concatenate([[[0, 0, 0]], rim]), np.array([[0, i+1, (i+1) % 12+1] for i in range(12)])

def surface(api, x0=-16, x1=24, y0=-5, y1=16, cell=.1):
    """Height of whatever stands on the lot (parked cars, posts, kerbs, puddles) as a lookup, without the CLS."""
    bpy, sc, car = api["bpy"], api["sc"], api["car"]; car.location.y = 200; bpy.context.view_layer.update(); dg = bpy.context.evaluated_depsgraph_get()
    X, Y = np.arange(x0, x1, cell)+cell/2, np.arange(y0, y1, cell)+cell/2; H = np.zeros((len(X), len(Y)))
    for i, x in enumerate(X):
        for j, y in enumerate(Y):
            hit = sc.ray_cast(dg, (x, y, 1.9), (0, 0, -1), distance=2.5)
            if hit[0]: H[i, j] = max(hit[1].z, 0)
    car.location.y = 0
    planted = (Y[None] > VERGE_Y) & (np.abs(X)[:, None] > GATE) | (X[:, None] > VERGE_X) & (Y[None] > 1); H[planted] = np.maximum(H[planted], SOIL+.05)
    return lambda x, y: H[np.clip(((x-x0)/cell).astype(int), 0, len(X)-1), np.clip(((y-y0)/cell).astype(int), 0, len(Y)-1)]

def blow(api, x, y, yaw0, rng, height):
    """Leaves carried by the air the car moves. Returns positions and rotations for every frame, (frames, leaves, 3)."""
    pose, contact, ease, FPS, N, INTRO, SPIN, LAUNCH = (api[k] for k in ("pose", "contact", "ease", "FPS", "N", "INTRO", "SPIN", "LAUNCH"))
    n, SUB = len(x), 3; dt = 1/FPS/SUB
    p = np.stack([x, y, height(x, y)], 1); v = np.zeros((n, 3)); flip = np.zeros(n); yaw = yaw0.copy(); tilt = np.zeros(n)
    grip, spin, ph, heavy = rng.uniform(1.6, 4.2, n), rng.choice([-1, 1], n)*rng.uniform(5, 13, n), rng.uniform(0, 2*pi, (n, 3)), rng.uniform(.6, 1.1, n)[:, None]
    POS, ROT = [], []
    for f in range(-INTRO, N):
        for s in range(SUB):
            g = f-1+(s+1)/SUB; cy = pose(g)[0]; speed = max(0, pose(g-.5)[0]-pose(g+.5)[0])*FPS
            floor = height(p[:, 0], p[:, 1]); X, Y, Z = p[:, 0], p[:, 1]-cy, p[:, 2]-floor; side = np.sign(X)+(X == 0); low = np.exp(-Z/1.4); t = g/FPS
            w = np.zeros((n, 3))
            bow = speed*np.exp(-((Y+.7)/.9)**2-((np.abs(X)-.95)/.65)**2)*low
            wake = speed*np.exp(-np.maximum(Y-3.7, 0)/4.5)*(Y > 3.3)*np.exp(-(X/1.7)**2)*low
            w[:, 0] += side*(bow*.6+wake*.16); w[:, 2] += bow*.3+wake*.5; w[:, 1] -= wake*.5
            under = speed*((Y > -.8) & (Y < 3.7) & (np.abs(X) < .95)); w[:, 1] -= .3*under
            high, lift = np.exp(-Z/2.4), 1-ease((g-LAUNCH-8)/12); burn, go = ease((g-SPIN)/18), ease((g-LAUNCH+4)/9); jet = 17*burn*(.17+.5*go)*(1-ease((g-LAUNCH-10)/16))   # rear tyres throw air backwards
            roll = burn*(1.5+4.5*go)*(1-ease((g-LAUNCH-12)/24))         # and it curls round to the sides, back towards the car
            for sd in (-1, 1):
                c = contact(g, sd); dx, dy = p[:, 0]-c.x, p[:, 1]-c.y
                j = jet*np.exp(-(dx/(.6+.42*np.maximum(dy, 0)))**2-np.maximum(dy, 0)/3.4)*(dy > -.3)*high
                w[:, 1] += j; w[:, 0] += j*(sd*(.42+.25*go)+dx*.35); w[:, 2] += j*(.5+.8*go)*lift
                c = contact(min(g, LAUNCH), sd); dx, dy = p[:, 0]-c.x-sd*(1.5+.8*go)-.3, p[:, 1]-c.y-1.9-sd*.5; q = np.hypot(dx, dy)/(1.7+.5*go-sd*.25); j = roll*(1+sd*.2)*np.exp(.5-.5*q*q)*high
                w[:, 0] += sd*j*dy/1.7; w[:, 1] -= sd*j*dx/1.7; w[:, 0] += sd*j*.25; w[:, 2] += j*(.5+.9*go)*lift*np.minimum(q, 1)
            w *= 1-ease((g-N+44)/14)                                  # still air for the last frame
            gust = np.linalg.norm(w, axis=1)                          # eddies as strong as the air that makes them
            for i in range(3): w[:, i] += gust*(.5, .5, .3)[i]*np.sin(ph[:, i]+t*(9+3*i)+2.1*p[:, (i+1) % 3])
            air = (Z > .004) | (gust > grip)
            v += np.where(air[:, None], (w*heavy-v-[0, 0, 1.9+1.6*ease((g-N+50)/18)])*dt/np.array([.13, .13, .10]), -v*min(1, dt/.05))
            step = p+v*dt; there = height(step[:, 0], step[:, 1]); wall = there > np.maximum(step[:, 2], floor)+.07
            step[wall, :2] = p[wall, :2]; v[wall, :2] *= -.25; floor = np.where(wall, floor, there); p = step              # stopped by whatever stands there
            down = p[:, 2] <= floor; p[down, 2] = floor[down]; v[down, 2] = np.maximum(v[down, 2], 0); v[down, :2] *= .8
            inside = (np.abs(X) < 1.0) & (Y > -.9) & (Y < 3.8); p[inside, 2] = np.minimum(p[inside, 2], .1)   # goes under the car, not through it
            fly = np.clip((p[:, 2]-floor)/.12, 0, 1); flip += spin*fly*dt; yaw += spin*.5*fly*dt
            flip += (np.round(flip/pi)*pi-flip)*(1-fly)*.3; tilt += (.6*np.sin(ph[:, 0]+t*7)*fly-tilt)*.3
        POS.append(p.copy()); ROT.append(np.stack([flip, tilt, yaw], 1))
    return np.array(POS), np.array(ROT)

def key(objects, POS, ROT, first):
    """One action for all leaves, with keys only while a leaf moves, which keeps the .blend small."""
    act = bpy.data.actions.new("leaves"); strip = act.layers.new("leaves").strips.new(type="KEYFRAME"); T = len(POS)
    for i, o in enumerate(objects):
        ch = np.concatenate([POS[:, i], ROT[:, i]], 1); step = np.abs(np.diff(ch, axis=0)).max(1) > 2e-4
        need = np.zeros(T, bool); need[0] = True; need[:-1] |= step; need[1:] |= step
        o.location, o.rotation_euler = POS[0, i], ROT[0, i]
        fr = np.flatnonzero(need)
        if len(fr) < 2: continue
        slot = act.slots.new(id_type="OBJECT", name=o.name); ad = o.animation_data_create(); ad.action = act; ad.action_slot = slot
        bag = strip.channelbag(slot, ensure=True)
        for c in range(6):
            fc = bag.fcurves.new(("location", "rotation_euler")[c//3], index=c % 3); fc.keyframe_points.add(len(fr))
            fc.keyframe_points.foreach_set("co", np.stack([fr+first, ch[fr, c]], 1).astype(np.float32).ravel())
            fc.keyframe_points.foreach_set("interpolation", np.ones(len(fr), np.int32)); fc.update()      # 1 is linear

def build(api):
    sc, mat, mesh, box, N, INTRO = (api[k] for k in ("sc", "mat", "mesh", "box", "N", "INTRO")); rng = np.random.default_rng(7); height = surface(api)
    def put(me, loc, turn=0, size=1, flip=1):
        o = bpy.data.objects.new(me.name, me); sc.collection.objects.link(o); o.location = loc; o.rotation_euler.z = turn; o.scale = (size*flip, size, size); return o
    bark = mat("bark", (.055, .045, .038), .9); bark.node_tree.nodes["Principled BSDF"].inputs["Specular IOR Level"].default_value = 0
    autumn = foliage(mat, "autumn leaves", [(.0, (.045, .075, .02)), (.45, (.12, .12, .022)), (.75, (.26, .13, .02)), (1, (.32, .085, .018))])
    green = foliage(mat, "hedge leaves", [(0, (.028, .06, .02)), (1, (.08, .13, .035))], .3)
    grass = foliage(mat, "grass", [(0, (.035, .06, .02)), (.8, (.08, .11, .035)), (1, (.17, .15, .07))], .3)
    soil = mat("soil", (.018, .017, .013), 1)

    kinds = [tree("maple", 3, (bark, autumn), 4, 3.6, .22, 1.9, .10, 19000),
             tree("rowan", 11, (bark, autumn), 1, 5.0, .26, 2.3, .05, 22000),
             tree("cherry", 23, (bark, autumn), 2, 4.2, .24, 2.2, .13, 20000),
             tree("birch", 31, (bark, autumn), 1, 7.4, .20, 1.7, .09, 22000)]
    spots = [(5.6, 10.3, 0, .95), (9.6, 10.6, 1, 1), (13.2, 10.2, 2, 1), (17.3, 8.6, 0, 1.1), (17.8, 4.0, 1, .95), (21.5, 11, 2, 1.15), (-5.9, 10.9, 2, 1.0), (-10.4, 10.7, 1, 1.05), (-15, 11.2, 0, 1.2),
             (6.6, 17.2, 2, .8), (9.0, 20.5, 3, .85), (12.8, 19.2, 1, 1.25), (16.2, 20.5, 3, 1), (20.0, 18.2, 2, 1.45), (24.5, 19.5, 3, .92), (27.5, 14, 1, 1.2)]     # a dark back row, so no sky shows through the front one
    for i, (x, y, k, s) in enumerate(spots):
        turn, a = rng.uniform(0, 2*pi), rng.uniform(0, 2*pi)
        for o in [put(me, (x, y, SOIL-.02), turn, s) for me in kinds[k]]:
            for f in range(-INTRO, N+12, 12):                       # the whole tree leans a few centimetres in the wind
                g = radians(.45); o.rotation_euler.x = g*np.sin(f*.061+a)+.4*g*np.sin(f*.17+2*a); o.rotation_euler.y = g*np.sin(f*.049+2*a)
                o.keyframe_insert("rotation_euler", frame=f+1+INTRO)

    for x0, x1, y0, y1 in ((GATE, 30, VERGE_Y, 26), (VERGE_X, 30, 1, VERGE_Y), (-30, -GATE, VERGE_Y, 26)):
        mesh("soil", [(x0, y0, SOIL), (x1, y0, SOIL), (x1, y1, SOIL), (x0, y1, SOIL)], [(0, 1, 2, 3)], soil)
    n = 1500; P = np.concatenate([rng.uniform(-.55, .55, (n, 2)), np.full((n, 1), .02)], 1); a = rng.uniform(0, 2*pi, n)
    w = np.stack([np.cos(a), np.sin(a), 0*a], 1)*.006; tip = P+np.concatenate([rng.normal(size=(n, 2))*.035, rng.uniform(.05, .13, (n, 1))], 1)
    tuft = np_mesh("grass", np.stack([P-w, P+w, tip], 1).reshape(-1, 3), np.arange(3*n).reshape(-1, 3), [grass], np.repeat(rng.uniform(0, 1, n), 3))
    for x in range(-14, 24):
        for y in range(1, 20):
            c = (x+.5, y+.5 if y < 9 else y+.7)
            if c[0] > VERGE_X+.4 or (c[1] > VERGE_Y+.4 and GATE+.4 < abs(c[0]) and (c[1] < 13 or abs(c[0]) < GATE+4)): put(tuft, (*c, SOIL-.02), rng.integers(4)*pi/2, 1, rng.choice([-1, 1]))

    L, D, HT, n = 1.6, .8, .85, 9000; q = rng.uniform(-1, 1, (n, 3)); ax = rng.choice(3, n, p=[.12, .5, .38]); q[np.arange(n), ax] = np.where(ax == 2, 1, np.sign(q[np.arange(n), ax]))
    q *= (1-.10*(np.abs(q)**4).sum(1, keepdims=True)/3)*rng.uniform(.84, 1.05, (n, 1)); q *= 1+.05*np.sin(q[:, [1]]*5+q[:, [2]]*4)
    P = q*[L/2*1.08, D/2, HT/2]+[0, 0, HT/2]; V, F = leaf_cards(P, unit(q+rng.normal(size=q.shape)*.7), .055, rng)
    hedge = np_mesh("hedge", V, F, [green], np.repeat(rng.uniform(0, 1, n), 4))
    row = [(x, 11.9, 0) for x in np.arange(GATE+1, 24, L)]+[(-x, 11.9, 0) for x in np.arange(GATE+1, 18, L)]+[(19.4, y, pi/2) for y in np.arange(2, 11, L)]+[(s*(GATE+.9), y, pi/2) for s in (-1, 1) for y in np.arange(13.4, 23, L)]
    for x, y, turn in row:
        put(hedge, (x, y, SOIL), turn+pi*rng.integers(2), rng.uniform(.96, 1.05))
        s = (L*.8, D*.6, HT*.75); box("hedge core", (x, y, HT*.42), s if not turn else (s[1], s[0], s[2]), soil)

    # Low lamps behind the trees: rim light, and leaf shadows on the asphalt. They fade out well before the flat strip.
    for loc, to, power, cone in (((9.5, 15.5, 6.5), (8.2, 10.8, 0), 4200, 62), ((20, 9, 6), (16.4, 7.2, 0), 1600, 60), ((-9, 16, 6.5), (-7.8, 11.4, 0), 1500, 62)):
        l = bpy.data.lights.new("tree rim", "SPOT"); l.energy = power; l.spot_size = radians(cone); l.spot_blend = 1; l.shadow_soft_size = .12; l.color = (1, .78, .5)
        o = bpy.data.objects.new("tree rim", l); sc.collection.objects.link(o); o.location = loc; o.rotation_euler = (Vector(to)-Vector(loc)).to_track_quat("-Z", "Y").to_euler()

    # Fallen leaves: the ones the car's air can reach are separate objects, the rest are one mesh.
    LV, LF = fallen_leaf(); dead = foliage(mat, "fallen leaves", [(0, (.24, .14, .045)), (.4, (.62, .26, .045)), (.8, (.76, .46, .09)), (1, (.44, .08, .028))], .5)
    m = 2400; x = rng.uniform(-15, 22, m); y = 9.15-np.abs(rng.exponential(.55, m))                    # drifted against the kerb
    clump = .5+.5*np.sin(x*1.7+np.sin(x*.6)*2); keep = (rng.uniform(size=m) < .12+.5*clump**2) & (np.abs(x) > GATE-.6); x, y = x[keep], y[keep]
    m = 560; gx = np.concatenate([rng.uniform(-15, 22, m), rng.normal(0, 2.4, 330)]); gy = np.concatenate([9-rng.exponential(3.2, m), rng.uniform(-1.5, 15, 330)])
    patch = lambda x, y: .5+.5*np.sin(x*.9+1.3*np.sin(y*.7)+1)*np.sin(y*.8+1.1*np.sin(x*.5))       # they gather in some places and leave others bare
    ok = rng.uniform(size=len(gx)) < .12+1.3*patch(gx, gy)**2; gx, gy = np.append(gx[ok], rng.normal(0, 2.1, 520)), np.append(gy[ok], rng.normal(4.4, 1.9, 520))     # the last ones lie where the car stops
    m = 1300; vx, vy = rng.uniform(-14, 23, m), rng.uniform(VERGE_Y, 12, m); ok = np.abs(vx) > GATE
    x, y = np.concatenate([x, gx, vx[ok]]), np.concatenate([y, gy, vy[ok]]); ok = (y > LEAF_END+.6) & ((height(x, y) < .1) | (y > VERGE_Y) & (height(x, y) < SOIL+.1)); x, y = x[ok], y[ok]
    size, yaw = rng.uniform(.11, .215, len(x)), rng.uniform(0, 2*pi, len(x)); near = (np.abs(x) < 5) & ((y < VERGE_Y) | (np.abs(x) < GATE-.1))
    i = ~near; c, s = np.cos(yaw[i])[:, None], np.sin(yaw[i])[:, None]; k = size[i][:, None]
    V = np.stack([x[i][:, None]+k*(LV[:, 0]*c-LV[:, 1]*s), y[i][:, None]+k*(LV[:, 0]*s+LV[:, 1]*c), (height(x[i], y[i])+.005)[:, None]+k*LV[:, 2]], -1)
    count = i.sum(); put(np_mesh("still leaves", V.reshape(-1, 3), (LF[None]+13*np.arange(count)[:, None, None]).reshape(-1, 3), [dead], np.repeat(rng.uniform(0, 1, count), 13)), (0, 0, 0))
    POS, ROT = blow(api, x[near], y[near], yaw[near], rng, height); POS[..., 2] += .006
    good = POS[-1, :, 1] > LEAF_END; size = size[near][good]; POS, ROT = POS[:, good], ROT[:, good]
    for name, a, b in (("parked", INTRO, INTRO+30), ("last", N+INTRO-5, N+INTRO)):
        moving = np.abs(np.diff(POS[a:b], axis=0)).max((0, 2)) > 2e-3
        print("PRINT", name, "still moving:", moving.sum(), "of", len(size), "dropped", (~good).sum())
    shapes = [np_mesh("leaf", LV, LF, [dead], np.full(13, t)) for t in np.linspace(0, 1, 7)]
    key([put(shapes[j % 7], (0, 0, 0), 0, s) for j, s in enumerate(size)], POS, ROT, 1)
