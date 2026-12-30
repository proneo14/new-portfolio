"""Small clouds that need no simulation: tyre smoke while braking and exhaust at the first scroll. scene.py calls build(api).
Each puff is a soft card that faces the camera, grows, drifts and thins out."""
import bpy, random
from mathutils import Vector

def smoke_material(mat):
    m = mat("puff", (.8, .8, .82)); nt = m.node_tree; new, link = nt.nodes.new, nt.links.new
    def math(op, a, b=0.0):
        n = new("ShaderNodeMath"); n.operation = op
        for s, v in zip(n.inputs, (a, b)):
            if isinstance(v, (int, float)): s.default_value = v
            else: link(v, s)
        return n.outputs[0]
    def ramp(v, lo, hi):
        n = new("ShaderNodeMapRange"); n.interpolation_type = "SMOOTHSTEP"; link(v, n.inputs[0]); n.inputs[1].default_value, n.inputs[2].default_value = lo, hi; return n.outputs[0]
    at, info = new("ShaderNodeTexCoord").outputs["Object"], new("ShaderNodeObjectInfo")
    n = new("ShaderNodeTexNoise"); n.noise_dimensions = "4D"; n.inputs["Scale"].default_value = 1.6; n.inputs["Detail"].default_value = 5; link(at, n.inputs["Vector"]); link(math("MULTIPLY", info.outputs["Random"], 90), n.inputs["W"])
    far = new("ShaderNodeVectorMath"); far.operation = "LENGTH"; link(at, far.inputs[0])
    soft = ramp(math("ADD", math("SUBTRACT", 1, far.outputs["Value"]), math("MULTIPLY", math("SUBTRACT", n.outputs[0], .5), 1.1)), .05, .85)      # noise eats into the round outline
    rim = ramp(far.outputs["Value"], 1, .6)                                          # and nothing is left where the card ends
    z = new("ShaderNodeSeparateXYZ"); link(new("ShaderNodeNewGeometry").outputs["Position"], z.inputs[0])
    alpha = math("MULTIPLY", math("MULTIPLY", math("MULTIPLY", soft, rim), ramp(z.outputs[2], 0, .16)), info.outputs["Alpha"])
    up = new("ShaderNodeCombineXYZ"); up.inputs[2].default_value = 1                 # lit from above and below alike, as a cloud is
    a, b, c = new("ShaderNodeBsdfDiffuse"), new("ShaderNodeBsdfTranslucent"), new("ShaderNodeBsdfTransparent"); lit, out = new("ShaderNodeAddShader"), new("ShaderNodeMixShader")
    for s in (a, b): s.inputs[0].default_value = (.42, .425, .44, 1); link(up.outputs[0], s.inputs["Normal"])
    link(a.outputs[0], lit.inputs[0]); link(b.outputs[0], lit.inputs[1]); link(alpha, out.inputs[0]); link(c.outputs[0], out.inputs[1]); link(lit.outputs[0], out.inputs[2])
    link(out.outputs[0], nt.nodes["Material Output"].inputs["Surface"]); return m

def build(api):
    sc, mesh, INTRO, N, FPS, pose, ease, WB, TRACK = (api[k] for k in "sc mesh INTRO N FPS pose ease WHEELBASE TRACK".split()); rnd = random.Random(5)
    card = mesh("puff", [(-1, -1, 0), (1, -1, 0), (1, 1, 0), (-1, 1, 0)], [(0, 1, 2, 3)], smoke_material(api["mat"])); shape = card.data; bpy.data.objects.remove(card)
    def puff(born, at, speed, size, grown, life, dense):
        """`speed` in m/s, slowed by the air within half a second; sizes are radii in metres; `life` in frames."""
        o = bpy.data.objects.new("puff", shape); sc.collection.objects.link(o); o.rotation_mode = "QUATERNION"; o.visible_shadow = o.visible_diffuse = o.visible_glossy = False
        turn = rnd.uniform(0, 6.28)
        for f in range(max(born-1, -INTRO), min(born+life+1, N-1)+1):
            t = min(max((f-born)/life, 0), 1); s = (f-born)/FPS; r = size+(grown-size)*t**.55; k = f+1+INTRO
            go = Vector(speed)*(.5*(1-2.718**(-s/.5))); go.z = speed[2]*s; at_ = Vector(at)+go
            m = api["camera_at"](f); o.location = (at_.x, at_.y, max(at_.z, r*.55)); o.rotation_quaternion = m.to_quaternion()
            o.scale = (r, r, r); o.color = (1, 1, 1, dense*ease(t/.12)*(1-ease((t-.15)/.85)))
            o.hide_render = not 0 < t < 1
            for path in ("location", "rotation_quaternion", "scale", "color", "hide_render"): o.keyframe_insert(path, frame=k)
    # Braking: thin at first, thickest just before the wheels stop, gone while the blinkers wait.
    stop, first = -api["SETTLE"], int(-api["SETTLE"]-api["STOP_FRAMES"])+4
    for f in range(first, stop+1, 2):
        y = pose(f)[0]; hard = ((f-first)/(stop-first))**1.6
        for s in (-1, 1):
            for axle in (0, WB):
                life = min(int(rnd.uniform(18, 26)), -2-f)
                puff(f, (s*(TRACK/2+.06), y+axle+.38, .12), (s*rnd.uniform(.2, .9), rnd.uniform(-1.2, .2), rnd.uniform(.15, .45)), .14, rnd.uniform(.45, .8), life, (.22+.62*hard)*(1 if axle == 0 else .7))
    # Start-up: two coughs from each pair of tailpipes as the engine catches, then a thin idle.
    for f, dense in [(f, .5) for f in (3, 5, 10, 12, 14)]+[(f, .22) for f in range(18, 44, 5)]:
        for s in (-1, 1):
            puff(f, (s*.60, pose(f)[0]+WB+1.12, .30), (s*rnd.uniform(-.1, .5), rnd.uniform(1.2, 2.6), rnd.uniform(.12, .4)), .09, rnd.uniform(.4, .75), int(rnd.uniform(16, 24)), dense)
