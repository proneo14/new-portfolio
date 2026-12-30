"""What the page needs to draw rain over the rendered frames: the camera of every frame, and spots on the ground where drops may land, with the frames in which each is in sight.
scene.py and outro.py call dump(...) when LIVE names the file to write."""
import json, os
import numpy as np
from bpy_extras.object_utils import world_to_camera_view
from mathutils import Vector

def dump(bpy, sc, cam, frames, spots, path, smoke=None):
    """`spots` is a list of (x, y, 1 in a puddle else 0). `smoke(blender_frame)` gives a function that tells how much smoke lies between two points."""
    for o in sc.objects:                       # rays must only meet solid things
        if o.name.split(".")[0] in ("haze", "haze back", "haze front", "smoke", "puff", "halo") or o.name.startswith(("leaf", "cls Kar_skl", "projector glass")): o.hide_viewport = True
    cams, seen = [], np.zeros((len(frames), len(spots)), bool)
    for i, k in enumerate(frames):
        sc.frame_set(k); dg = bpy.context.evaluated_depsgraph_get(); m = cam.matrix_world; at = m.translation.copy()
        right, up, back = (m.to_3x3().col[j].normalized() for j in range(3)); ahead = world_to_camera_view(sc, cam, at-back); above = world_to_camera_view(sc, cam, at-back+up*.01)
        cams.append([round(v, 4) for v in (*at, *right, *up, 100*(above.y-ahead.y), ahead.y)])             # last two: picture heights per unit of slope, and where the axis meets the picture
        cloud = smoke(k) if smoke else None
        for j, (x, y, _) in enumerate(spots):
            p = Vector((x, y, .02)); c = world_to_camera_view(sc, cam, p)
            if c.z < .3 or c.z > 45 or not (-.02 < c.x < 1.02 and -.02 < c.y < 1.02): continue
            d = at-p; hit = sc.ray_cast(dg, p, d.normalized(), distance=d.length-.05)[0]
            seen[i, j] = not hit and not (cloud and cloud(p, at))
    pts = []
    for j, (x, y, wet) in enumerate(spots):    # the frames, as places in the list, at which each spot comes into sight or leaves it
        flips = np.flatnonzero(np.diff(np.concatenate([[False], seen[:, j]]).astype(int))).tolist()
        if flips: pts.append([round(x, 2), round(y, 2), wet, flips])
    json.dump({"cam": cams, "spots": pts}, open(path, "w"), separators=(",", ":")); print("PRINT live", len(cams), "cameras", len(pts), "spots", os.path.getsize(path)//1024, "KB")

def in_smoke(folder, corner, first):
    """For dump(): reads the baked smoke. `first` is the Blender frame of file number 0."""
    import openvdb
    def at(k):
        path = os.path.join(folder, f"smoke_{k-first:04d}.vdb")
        if not os.path.exists(path): return None
        g = openvdb.read(path, "density"); get, where = g.getConstAccessor(), g.transform
        def thick(p, cam):
            d = cam-p; n = d.length; d = d/n; total = 0
            for s in np.arange(.1, min(n, 9), .22): q = p+d*s-corner; total += get.getValue(tuple(int(round(v)) for v in where.worldToIndex(tuple(q))))
            return total > .25
        return thick
    return at
