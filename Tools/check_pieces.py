"""Controllo dentro ogni pezzo (fondazioni e tetti esportati con export_mesh):
- facce dello stesso pezzo sullo stesso piano, rivolte dallo stesso lato e sovrapposte (più di 1 cm²);
- buchi e facce rovesciate lasciati da sink_flat: raggi verticali (dall'alto e dal basso, griglia di 2 cm più punti
  a 1 mm dai lati delle facce piane) devono colpire per prima una faccia rivolta verso il raggio dove la mesh senza
  sink_flat la colpiva.
Uso: blender -b --factory-startup -P check_pieces.py -- [filtro varianti...]"""
import os
import sys
from collections import defaultdict

from mathutils import Vector
from mathutils.bvhtree import BVHTree

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
if os.environ.get("SF_DIR"):
    sys.path.insert(0, os.environ["SF_DIR"])
import superwalls_found as sf      # noqa: E402
import superwalls_mesh as sw       # noqa: E402
import superwalls_sets as ss       # noqa: E402

ARGS = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
TOL, MIN_AREA = 0.002, 1e-4


def export(v, pid, sink=True):
    real = sf.sink_flat
    if not sink:
        sf.sink_flat = lambda mb, h, d: sw.remove_covered(mb)
    try:
        return sf.export_mesh(None, pid, v) if v in ss.THEMES else sf.export_mesh(v, pid)
    finally:
        sf.sink_flat = real


def _snap_helpers():
    """Le funzioni di check_snap senza eseguirne main()."""
    src = open(os.path.join(HERE, "check_snap.py"), encoding="utf-8").read()
    src = src[:src.rindex("main()")]
    g = {"__name__": "check_snap_lib", "__file__": os.path.join(HERE, "check_snap.py")}
    exec(compile(src, "check_snap.py", "exec"), g)
    return g


CS = _snap_helpers()


def self_overlap(mb):
    T = []
    for fi, f in enumerate(mb.faces):
        for t in CS["tris_of_polys"]([[Vector(mb.verts[k]) for k in f]]):
            T.append((fi, t))
    by = defaultdict(list)
    for fi, t in T:
        by[CS["_nkey"](t.n)].append((fi, t))
    tot, ex = 0.0, None
    for lst in by.values():
        lst.sort(key=lambda e: e[1].d)
        for i in range(len(lst)):
            fi, ta = lst[i]
            u, v = CS["_basis"](ta.n)
            pa = [(q.dot(u), q.dot(v)) for q in ta.p]
            for j in range(i + 1, len(lst)):
                fj, tb = lst[j]
                if tb.d - ta.d > TOL:
                    break
                if fi == fj or (ta.hi.x < tb.lo.x - 1e-6 or tb.hi.x < ta.lo.x - 1e-6 or ta.hi.y < tb.lo.y - 1e-6 or
                                tb.hi.y < ta.lo.y - 1e-6 or ta.hi.z < tb.lo.z - 1e-6 or tb.hi.z < ta.lo.z - 1e-6):
                    continue
                c = CS["_clip"](pa, [(q.dot(u), q.dot(v)) for q in tb.p])
                if len(c) >= 3:
                    ar = CS["_area"](c)
                    if ar > 1e-7:
                        tot += ar
                        if ex is None or ar > ex[0]:
                            ex = (round(ar, 6), tuple(round(x, 3) for x in ta.p[0]), tuple(round(x, 3) for x in ta.n))
    return tot, ex


def bvh(mb):
    return BVHTree.FromPolygons([tuple(v) for v in mb.verts], [list(f) for f in mb.faces], epsilon=0.0)


def samples(pre):
    pts = set()
    xs = [i * 0.04 - 4.02 + 0.00137 for i in range(202)]
    for x in xs:
        for y in xs:
            pts.add((round(x, 5), round(y + 0.00071, 5)))
    for f in pre.faces:
        P = [pre.verts[k] for k in f]
        n = sw.newell(P)
        if n.length < 1e-12 or abs(n.normalized().z) < 0.9999:
            continue
        for i in range(len(P)):
            a, b = P[i], P[(i + 1) % len(P)]
            e = Vector((b.x - a.x, b.y - a.y))
            L = e.length
            if L < 1e-6:
                continue
            side = Vector((-e.y, e.x)) / L
            for k in range(1, max(2, int(L / 0.01))):
                c = Vector((a.x, a.y)) + e * (k / max(2, int(L / 0.01)))
                for o in (0.001, -0.001, 0.003, -0.003, 0.006, -0.006):
                    q = c + side * o + Vector((0.00013, 0.00029))
                    pts.add((round(q.x, 5), round(q.y, 5)))
    return pts


def ray_check(pre, post):
    A, B = bvh(pre), bvh(post)
    bad = []
    for (x, y) in samples(pre):
        for z0, d in ((50.0, Vector((0, 0, -1))), (-50.0, Vector((0, 0, 1)))):
            o = Vector((x, y, z0))
            ha = A.ray_cast(o, d)
            if ha[0] is None or ha[1].dot(d) >= 0:
                continue                     # prima la mesh non mostrava una faccia davanti: niente da confrontare
            hb = B.ray_cast(o, d)
            if hb[0] is None or hb[1].dot(d) >= 0:
                bad.append((x, y, "giù" if d.z < 0 else "su", None if hb[0] is None else round(hb[0].z, 4)))
    return bad


def main():
    variants = list(sw.STYLE_ORDER) + list(ss.THEMES)
    if ARGS:
        variants = [v for v in variants if any(a in v for a in ARGS)]
    nbad = 0
    for v in variants:
        for p in sf.PIECES:
            pid = p["id"]
            post = export(v, pid)
            ar, ex = self_overlap(post)
            if ar > MIN_AREA:
                nbad += 1
                print("SOVRAPPOSTE", v, pid, f"{ar:.5f} m2", ex, flush=True)
            if p["cls"] in ("Roof", "RoofCorner"):
                continue
            pre = export(v, pid, sink=False)
            bad = ray_check(pre, post)
            if bad:
                nbad += 1
                print("BUCHI", v, pid, len(bad), bad[:6], flush=True)
        print("VARIANTE", v, "fatta", flush=True)
    print("CHECKPIECES problemi", nbad)


main()
