"""Controllo dello sfarfallio tra pezzi accostati come in gioco (Blender 5.2, in background).

    blender -b --factory-startup -P check_snap.py -- [filtro varianti] [--vanilla <cartella asset_vanilla>]

Ogni fondazione e tetto (le 9 finiture e le 20 serie, mesh come in export_unreal.py: export_mesh, remove_covered,
spostamento dz) viene messo accanto a ogni altro pezzo della stessa variante: sopra (centrato e spostato di 4 m),
di fianco nelle quattro direzioni con le quattro rotazioni e dislivelli da -4 a +4 m (cime o fondi allineati).
Poi tra varianti diverse le fondazioni 8xN impilate e affiancate, e con i pezzi del gioco (fondazioni, rampe,
parete arancione) e con le pareti e i blocchi di Super Walls (FBX in Art/Meshes), se ci sono.

Sfarfalla una coppia di facce di pezzi diversi rivolte dallo stesso lato, parallele, a meno di TOL l'una
dall'altra e sovrapposte per più di MIN_AREA. Le facce rivolte l'una contro l'altra (pezzi che si toccano) no.
Stampa le coppie trovate e alla fine «SNAPCHECK <scene> scene, <n> con sfarfallio»."""
import math
import os
import sys
from collections import defaultdict

import bpy
from mathutils import Vector
from mathutils.bvhtree import BVHTree
from mathutils.geometry import tessellate_polygon

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import superwalls_found as sf      # noqa: E402
import superwalls_mesh as sw       # noqa: E402
import superwalls_sets as ss       # noqa: E402

TOL = 0.002          # facce parallele più vicine di 2 mm: per la profondità di Unreal sono lo stesso piano
MIN_AREA = 1e-4      # 1 cm²
NEAR = 0.06          # le facce che contano in un accostamento stanno a meno di 6 cm dal piano di contatto
ARGS = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
VANILLA = ARGS[ARGS.index("--vanilla") + 1] if "--vanilla" in ARGS else None
FILTER = [a for i, a in enumerate(ARGS)
          if not a.startswith("--") and (i == 0 or ARGS[i - 1] not in ("--vanilla", "--stage", "--wallchunk", "--wallfilter"))]
# --stage var,cross,walls,game,vroofs: solo queste parti (per dividere il controllo in più processi)
STAGES = set(ARGS[ARGS.index("--stage") + 1].split(",")) if "--stage" in ARGS else {"var", "cross", "walls", "game",
                                                                                      "vroofs"}


# ---------------------------------------------------------------- triangoli

class Tri:
    __slots__ = ("p", "n", "d", "lo", "hi")

    def __init__(self, p, n):
        self.p, self.n = p, n
        self.d = n.dot(p[0])
        self.lo = Vector((min(q.x for q in p), min(q.y for q in p), min(q.z for q in p)))
        self.hi = Vector((max(q.x for q in p), max(q.y for q in p), max(q.z for q in p)))


def _newell(pts):
    n = Vector((0.0, 0.0, 0.0))
    for a, b in zip(pts, pts[1:] + pts[:1]):
        n.x += (a.y - b.y) * (a.z + b.z)
        n.y += (a.z - b.z) * (a.x + b.x)
        n.z += (a.x - b.x) * (a.y + b.y)
    return n


def tris_of_polys(polys):
    out = []
    for pts in polys:
        n = _newell(pts)
        if n.length < 1e-9:
            continue
        n.normalize()
        if len(pts) == 3:
            out.append(Tri(pts, n))
            continue
        for t in tessellate_polygon([pts]):
            tri = [pts[i] for i in t]
            if _newell(tri).length > 1e-9:
                out.append(Tri(tri, n))
    return out


def rot_z(v, k):
    x, y, z = v
    for _ in range(k % 4):
        x, y = -y, x
    return Vector((x, y, z))


class Piece:
    """Triangoli e ingombro (lo, hi) nel sistema del pezzo del gioco, girato di k quarti di giro."""

    def __init__(self, name, polys, box, kind):
        self.name, self.kind = name, kind
        self.base = polys
        self.box = (Vector(box[0]), Vector(box[1]))
        self._rot = {}
        self._bvh = {}

    def bvh(self, k):
        """Albero dei triangoli girati: serve a dire se un punto è dentro il solido (faccia più vicina)."""
        if k not in self._bvh:
            tris = self.rot(k)[0]
            verts, faces = [], []
            for t in tris:
                faces.append([len(verts), len(verts) + 1, len(verts) + 2])
                verts.extend(t.p)
            self._bvh[k] = BVHTree.FromPolygons(verts, faces, epsilon=0.0) if faces else None
        return self._bvh[k]

    def rot(self, k):
        if k not in self._rot:
            polys = [[rot_z(q, k) for q in f] for f in self.base]
            c = [rot_z(self.box[0], k), rot_z(self.box[1], k)]
            lo = Vector([min(c[0][i], c[1][i]) for i in range(3)])
            hi = Vector([max(c[0][i], c[1][i]) for i in range(3)])
            tris = tris_of_polys(polys)
            rlo = Vector([min([lo[i]] + [t.lo[i] for t in tris]) for i in range(3)])
            rhi = Vector([max([hi[i]] + [t.hi[i] for t in tris]) for i in range(3)])
            self._rot[k] = (tris, lo, hi, rlo, rhi)
        return self._rot[k]


def our_piece(variant, pid):
    spec = sf.ue_spec(pid)
    mb = sf.export_mesh(None, pid, variant) if variant in ss.THEMES else sf.export_mesh(variant, pid)
    mb = sw.remove_covered(mb)
    dz = spec["dz"]
    polys = [[Vector((mb.verts[i].x, mb.verts[i].y, mb.verts[i].z + dz)) for i in f] for f in mb.faces]
    return Piece(f"{variant}_{pid}", polys, spec["box"], sf.PIECE[pid]["cls"])


def file_piece(path, box=None, kind="file"):
    """Mesh da FBX (Super Walls, in metri) o glb (gioco); box None: i limiti nominali della mesh."""
    bpy.ops.wm.read_factory_settings(use_empty=True)
    if path.endswith(".glb"):
        bpy.ops.import_scene.gltf(filepath=path)
    else:
        bpy.ops.import_scene.fbx(filepath=path)
    polys = []
    for ob in bpy.context.scene.objects:
        if ob.type != "MESH":
            continue
        M = ob.matrix_world
        for p in ob.data.polygons:
            polys.append([M @ ob.data.vertices[i].co for i in p.vertices])
    if box is None:
        vs = [q for f in polys for q in f]
        # misure nominali: i limiti al passo di 5 cm (le pareti di Super Walls escono di 1-2 cm sopra e sotto)
        box = ([round(min(v[i] for v in vs) * 20) / 20 for i in range(3)],
               [round(max(v[i] for v in vs) * 20) / 20 for i in range(3)])
    return Piece(os.path.splitext(os.path.basename(path))[0], polys, box, kind)


# ---------------------------------------------------------------- sovrapposizione

def _basis(n):
    a = Vector((1, 0, 0)) if abs(n.x) < 0.9 else Vector((0, 1, 0))
    u = n.cross(a).normalized()
    return u, n.cross(u)


def _area(p):
    return 0.5 * abs(sum(p[i][0] * p[i - 1][1] - p[i - 1][0] * p[i][1] for i in range(len(p))))


def _clip(subject, clipper):
    s = sum(clipper[i][0] * clipper[i - 1][1] - clipper[i - 1][0] * clipper[i][1] for i in range(len(clipper)))
    cl = clipper if s < 0 else clipper[::-1]
    out = subject
    for i in range(len(cl)):
        a, b = cl[i - 1], cl[i]
        inp, out = out, []
        if not inp:
            break

        def inside(p):
            return (b[0] - a[0]) * (p[1] - a[1]) - (b[1] - a[1]) * (p[0] - a[0]) > 1e-10

        for j in range(len(inp)):
            p, q = inp[j - 1], inp[j]
            if inside(q):
                if not inside(p):
                    out.append(_inter(p, q, a, b))
                out.append(q)
            elif inside(p):
                out.append(_inter(p, q, a, b))
    return out


def _inter(p, q, a, b):
    x1, y1, x2, y2 = p[0], p[1], q[0], q[1]
    x3, y3, x4, y4 = a[0], a[1], b[0], b[1]
    d = (x1 - x2) * (y3 - y4) - (y1 - y2) * (x3 - x4)
    if abs(d) < 1e-14:
        return q
    t = ((x1 - x3) * (y3 - y4) - (y1 - y3) * (x3 - x4)) / d
    return (x1 + t * (x2 - x1), y1 + t * (y2 - y1))


def _nkey(n):
    return (round(n.x, 3), round(n.y, 3), round(n.z, 3))


def near_box(tris, off, lo, hi, pad=NEAR):
    """Triangoli (spostati di off) che toccano la scatola lo-hi allargata di pad."""
    out = []
    for t in tris:
        if (t.hi.x + off.x < lo.x - pad or t.lo.x + off.x > hi.x + pad or t.hi.y + off.y < lo.y - pad or
                t.lo.y + off.y > hi.y + pad or t.hi.z + off.z < lo.z - pad or t.lo.z + off.z > hi.z + pad):
            continue
        out.append(t)
    return out


def overlap(A, offA, B, offB, parts=None):
    """Area (m²) e un esempio delle coppie di facce di A e B (spostati) parallele, rivolte dallo stesso lato,
    a meno di TOL e sovrapposte."""
    idx = defaultdict(list)
    for t in B:
        idx[_nkey(t.n)].append(t)
    tot, example = 0.0, None
    for ta in A:
        cand = idx.get(_nkey(ta.n))
        if not cand:
            continue
        n = ta.n
        da = ta.d + n.dot(offA)
        u, v = _basis(n)
        pa = None
        for tb in cand:
            if abs(tb.d + n.dot(offB) - da) > TOL:
                continue
            if (ta.hi.x + offA.x < tb.lo.x + offB.x - 1e-6 or tb.hi.x + offB.x < ta.lo.x + offA.x - 1e-6 or
                    ta.hi.y + offA.y < tb.lo.y + offB.y - 1e-6 or tb.hi.y + offB.y < ta.lo.y + offA.y - 1e-6 or
                    ta.hi.z + offA.z < tb.lo.z + offB.z - 1e-6 or tb.hi.z + offB.z < ta.lo.z + offA.z - 1e-6):
                continue
            if pa is None:
                pa = [((q + offA).dot(u), (q + offA).dot(v)) for q in ta.p]
            pb = [((q + offB).dot(u), (q + offB).dot(v)) for q in tb.p]
            c = _clip(pa, pb)
            if len(c) >= 3:
                ar = _area(c)
                if ar > 1e-7:
                    if parts is not None:
                        cx, cy = sum(x for x, _ in c) / len(c), sum(y for _, y in c) / len(c)
                        da0 = ta.d + n.dot(offA)
                        pts = [u * (cx + (x - cx) * f) + v * (cy + (y - cy) * f) + n * (da0 + VIS_D)
                               for f in (0.0, 0.7) for x, y in (c if f else [(cx, cy)])]
                        parts.append((ar, pts))
                    tot += ar
                    if example is None or ar > example[0]:
                        example = (ar, tuple(round(x, 3) for x in (ta.p[0] + offA)), tuple(round(x, 3) for x in n))
    return tot, example


# ---------------------------------------------------------------- scene

DIRS = {"+x": Vector((1, 0, 0)), "-x": Vector((-1, 0, 0)), "+y": Vector((0, 1, 0)), "-y": Vector((0, -1, 0))}
RESULTS = []
SCENES = [0]


def test(label, A, ka, B, kb, place):
    """place(loA, hiA, loB, hiB) -> lista di spostamenti di B (A resta all'origine)."""
    ta, loA, hiA, rloA, rhiA = A.rot(ka)
    tb, loB, hiB, rloB, rhiB = B.rot(kb)
    zero = Vector((0, 0, 0))
    for off in place(loA, hiA, loB, hiB):
        SCENES[0] += 1
        a = near_box(ta, zero, rloB + off, rhiB + off)     # limiti veri: le gronde escono dall'ingombro
        if not a:
            continue
        b = near_box(tb, off, rloA, rhiA)
        if not b:
            continue
        parts = []
        ar, ex = overlap(a, zero, b, off, parts)
        if ar > MIN_AREA:
            vis = visible_area(A, ka, B, kb, off, parts)
            if vis > MIN_AREA:
                RESULTS.append((label, A.name, ka, B.name, kb, tuple(round(x, 2) for x in off), vis, ex, ar))


VIS_D = 0.003      # punto di prova 3 mm davanti alla faccia comune


RAYS = [Vector(v).normalized() for v in ((1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0), (0, 0, 1), (0, 0, -1),
                                          (1, 1, 1), (1, 1, -1), (1, -1, 1), (1, -1, -1), (-1, 1, 1), (-1, 1, -1),
                                          (-1, -1, 1), (-1, -1, -1))]


def inside(piece, k, p):
    """p dentro il solido (anche fatto di più scatole chiuse sovrapposte): almeno 3 dei 14 raggi da p incontrano per
    prima una faccia che gli volta le spalle (uscita da una scatola). Da fuori la prima faccia è sempre di fronte."""
    t = piece.bvh(k)
    if t is None:
        return False
    tris = piece.rot(k)[0]
    back = 0
    for d in RAYS:
        hit = t.ray_cast(p, d, 50.0)
        if hit[0] is not None and tris[hit[2]].n.dot(d) > 1e-6:
            back += 1
            if back >= 3:
                return True
    return False


def visible_area(A, ka, B, kb, off, parts):
    """Parte della sovrapposizione che si vede: i punti di prova davanti alla faccia non stanno dentro A o B
    (altrimenti la zona comune è coperta da uno dei due pezzi e non sfarfalla)."""
    vis = 0.0
    for ar, pts in parts:
        ok = [not inside(A, ka, q) and not inside(B, kb, q - off) for q in pts]
        vis += ar * sum(ok) / len(ok)
    return vis


def stack_centre(loA, hiA, loB, hiB):
    return stack(loA, hiA, loB, hiB)[:1]


def stack_shift(loA, hiA, loB, hiB):
    """Spostato di mezza cella (4 m): un tetto del gioco su scale e quarter pipe così è raro."""
    return stack(loA, hiA, loB, hiB)[1:]


def stack(loA, hiA, loB, hiB):
    z = hiA.z - loB.z
    cx = (loA.x + hiA.x) / 2 - (loB.x + hiB.x) / 2
    cy = (loA.y + hiA.y) / 2 - (loB.y + hiB.y) / 2
    return [Vector((cx + dx, cy + dy, z)) for dx, dy in ((0, 0), (4, 0), (0, 4), (4, 4))]


def beside(d, fine=False):
    """fine: passi di 25 cm (tetti: il piano ha l'ingombro di ±0,25, i diritti di ±h/2)."""
    def place(loA, hiA, loB, hiB):
        out = []
        for o in ([k / 4 for k in range(-16, 17)] if fine else range(-4, 5)):
            for zb in (loA.z - loB.z + o, hiA.z - hiB.z + o):
                if d == "+x":
                    off = Vector((hiA.x - loB.x, (loA.y + hiA.y - loB.y - hiB.y) / 2, zb))
                elif d == "-x":
                    off = Vector((loA.x - hiB.x, (loA.y + hiA.y - loB.y - hiB.y) / 2, zb))
                elif d == "+y":
                    off = Vector(((loA.x + hiA.x - loB.x - hiB.x) / 2, hiA.y - loB.y, zb))
                else:
                    off = Vector(((loA.x + hiA.x - loB.x - hiB.x) / 2, loA.y - hiB.y, zb))
                out.append(off)
        return list({tuple(round(c, 4) for c in v): v for v in out}.values())
    return place


def diag(loA, hiA, loB, hiB):
    """B nei quattro angoli di A (vicino in diagonale: angolo interno di un tetto a L), alle quote di beside."""
    out = []
    for sx in (1, -1):
        for sy in (1, -1):
            x = hiA.x - loB.x if sx > 0 else loA.x - hiB.x
            y = hiA.y - loB.y if sy > 0 else loA.y - hiB.y
            for o in [k / 4 for k in range(-16, 17)]:
                for zb in (loA.z - loB.z + o, hiA.z - hiB.z + o):
                    out.append(Vector((x, y, zb)))
    return list({tuple(round(c, 4) for c in v): v for v in out}.values())


def on_edge(loA, hiA, loB, hiB):
    """Parete B (spessa lungo x) sul bordo +x di A, con l'asse sul bordo: il fondo o la cima della parete a ogni
    metro intero dalla cima o dal fondo di A (davanzali, architravi, cime sui piani di gradini e fasce)."""
    x = hiA.x                    # asse della parete (origine del pezzo) sul bordo, non il centro dell'ingombro
    y = (loA.y + hiA.y - loB.y - hiB.y) / 2
    out = []
    for o in range(-5, 6):
        for z in (hiA.z - loB.z, hiA.z - hiB.z, loA.z - loB.z, loA.z - hiB.z):
            out.append(Vector((x, y, z + o)))
    return list({tuple(round(c, 4) for c in v): v for v in out}.values())


def roof_on_wall(loA, hiA, loB, hiB):
    """Tetto B su una parete A (spessa lungo x): il lato del tetto sull'asse della parete o sulle sue facce, il fondo
    o la cima dell'ingombro del tetto all'altezza della cima della parete, più o meno fino a 40 cm."""
    out = []
    y = (loA.y + hiA.y - loB.y - hiB.y) / 2
    for side in (1, -1):
        for x in (0.0,):                # lato del tetto sull'asse della parete (come si aggancia in gioco)
            cx = x + side * (hiB.x - loB.x) / 2 - (loB.x + hiB.x) / 2
            for o in sorted({-0.4, -0.3, -0.2, -0.1, 0.0, 0.1, 0.2} | set(range(-5, 6))):
                out.append(Vector((cx, y, hiA.z - loB.z + o)))
                out.append(Vector((cx, y, hiA.z - hiB.z + o)))
    return list({tuple(round(c, 4) for c in v): v for v in out}.values())


def vanilla_roofs():
    """Tetti del gioco nel sistema dei nostri: diritti con l'ingombro di ±h/2 (mesh abbassata di h/2), piani di
    ±0,25 m, angoli da 0 a h. 01 piano, 02/03/04 da 1/2/4 m."""
    out = []
    H = {"01": 0, "02": 1, "03": 2, "04": 4}
    for fam in ("Orange", "Steel", "Tar", "Window"):
        for k, h in H.items():
            f = os.path.join(VANILLA, "fondazioni_tetti", f"SM_Roof_{fam}_{k}.glb")
            if os.path.exists(f):
                p = file_piece(f, kind="vroof")
                if h:
                    p.base = [[q - Vector((0, 0, h / 2)) for q in poly] for poly in p.base]
                    p.box = (Vector((-4, -4, -h / 2)), Vector((4, 4, h / 2)))
                else:
                    p.box = (Vector((-4, -4, -0.25)), Vector((4, 4, 0.25)))
                out.append(p)
            if not h:
                continue
            for suf in ("Inwards_01", "Inwards", "Outwards_01", "Outwards"):
                f = os.path.join(VANILLA, "fondazioni_tetti", f"SM_Roof_{fam}_{k}_{suf}.glb")
                if os.path.exists(f):
                    p = file_piece(f, kind="vcorner")
                    p.box = (Vector((-4, -4, 0)), Vector((4, 4, h)))
                    out.append(p)
    return out


def report():
    if os.environ.get("SNAP_DUMP"):
        import json
        with open(os.environ["SNAP_DUMP"], "w", encoding="utf-8") as f:
            for r in RESULTS:
                f.write(json.dumps([r[0], r[1], r[2], r[3], r[4], list(r[5]), r[6], r[7], r[8]]) + chr(10))
    worst = defaultdict(float)
    for r in RESULTS:
        key = (r[0], r[1].split("_", 1)[-1], r[3].split("_", 1)[-1])
        worst[key] = max(worst[key], r[6])
    print(f"SNAPCHECK {SCENES[0]} scene, {len(RESULTS)} con sfarfallio, {len(worst)} combinazioni di pezzi")
    for r in sorted(RESULTS, key=lambda r: -r[6])[:60]:
        print("FLICKER", r[0], r[1], f"rot{r[2]}", "|", r[3], f"rot{r[4]}", "off", r[5], f"{r[6]:.4f} m2", "es.", r[7])
    byk = defaultdict(int)
    for k in worst:
        byk[k[0]] += 1
    print("PER TIPO", dict(byk))
    bylab = defaultdict(list)
    for (lab, a, b), ar in worst.items():
        bylab[lab].append((ar, a, b))
    for lab, items in sorted(bylab.items()):
        for ar, a, b in sorted(items, reverse=True)[:12]:
            ex = max((r for r in RESULTS if r[0] == lab and r[1].endswith(a) and r[3].endswith(b)), key=lambda r: r[6])
            print("COMBO", lab, a, f"rot{ex[2]}", "|", b, f"rot{ex[4]}", "off", ex[5], f"{ar:.4f} m2", "es.", ex[7])


def main():
    variants = list(sw.STYLE_ORDER) + list(ss.THEMES)
    if FILTER:
        variants = [v for v in variants if any((f == v) if "--exact" in ARGS else (f in v) for f in FILTER)]
    pids = [p["id"] for p in sf.PIECES]
    found_ids = [p["id"] for p in sf.FOUNDATIONS]
    roof_ids = [p["id"] for p in sf.ROOFS]
    cache = {}

    def P(v, pid):
        if (v, pid) not in cache:
            cache[(v, pid)] = our_piece(v, pid)
        return cache[(v, pid)]

    for v in (variants if "var" in STAGES else []):
        n0 = len(RESULTS)
        # impilati: ogni fondazione sopra ogni altra, quattro rotazioni, centrata e spostata di 4 m
        for a in found_ids:
            for b in found_ids:
                for kb in range(4):
                    test("sopra", P(v, a), 0, P(v, b), kb, stack)
        # affiancati: fondazioni con fondazioni, tetti con tetti (quote a passi di 25 cm, e in diagonale)
        for group in (found_ids, roof_ids):
            for a in group:
                for b in group:
                    for kb in range(4):
                        for d in DIRS:
                            test("accanto" + d, P(v, a), 0, P(v, b), kb, beside(d, group is roof_ids))
                        if group is roof_ids:
                            test("tetto-diagonale", P(v, a), 0, P(v, b), kb, diag)
        # tetti accanto alle fondazioni (in ogni direzione e rotazione: basta un verso) e sopra/sotto
        for a in roof_ids:
            for b in found_ids:
                for kb in range(4):
                    for d in DIRS:
                        test("tetto-accanto-fondazione" + d, P(v, a), 0, P(v, b), kb, beside(d, True))
                    test("tetto-diagonale-fondazione", P(v, a), 0, P(v, b), kb, diag)
                    test("tetto-su-fondazione", P(v, b), 0, P(v, a), kb, stack)
                    test("fondazione-su-tetto", P(v, a), kb, P(v, b), 0, stack)
        print(f"VARIANTE {v}: {len(RESULTS) - n0} scene con sfarfallio (scene finora {SCENES[0]})", flush=True)
    # varianti diverse: fondazioni 8xN impilate e affiancate
    for n in ((1, 2, 4) if "cross" in STAGES else ()):
        pid = f"Foundation8x{n}"
        for va in variants:
            for vb in variants:
                if va == vb:
                    continue
                test("sopra-varianti", P(va, pid), 0, P(vb, pid), 0, stack)
                test("sopra-varianti", P(va, pid), 0, P(vb, f"Ramp8x{n}"), 0, stack)
                for d in ("+x", "+y"):
                    test("accanto-varianti" + d, P(va, pid), 0, P(vb, pid), 0, beside(d))
    # varianti diverse: tetti affiancati (liscio, listelli, vetro, luce, greco) e in diagonale
    rv = [v for v in variants if any(v.startswith(c) for c in ("Concrete", "Industrial", "Glass", "Cyberpunk", "Roman"))
          and "cross" in STAGES]
    for va in rv:
        for vb in rv:
            if va == vb:
                continue
            for a in ("RoofFlat", "Roof1m", "Roof4m", "RoofOut1m", "RoofIn1m"):
                for b in ("RoofFlat", "Roof1m", "Roof4m", "RoofOut1m", "RoofIn1m"):
                    for kb in range(4):
                        for d in DIRS:
                            test("tetti-varianti" + d, P(va, a), 0, P(vb, b), kb, beside(d, True))
                        test("tetti-varianti-diagonale", P(va, a), 0, P(vb, b), kb, diag)
    print(f"VARIANTI INCROCIATE fatte (scene finora {SCENES[0]})", flush=True)
    # pareti e blocchi di Super Walls (FBX esportati), sul bordo delle fondazioni e accanto
    meshes = os.path.join(os.path.dirname(HERE), "Art", "Meshes")
    walls = []
    wall_ids = {p["id"] for p in sw.PIECES if p["shape"] not in ("post", "corner")}
    for f in sorted(os.listdir(meshes)):
        m = f[len("SM_SuperWalls_"):-4].split("_", 1) if f.startswith("SM_SuperWalls_") and f.endswith(".fbx") else None
        if m and len(m) == 2 and m[1] in wall_ids and not m[0].startswith("Door") and                 (m[0].endswith("Light") or m[0].startswith("SciFi0") or m[0].startswith("SciFi1")):
            walls.append(file_piece(os.path.join(meshes, f), kind="wall"))
    for nm in (() if walls else ("ConcreteLight_Wall8x4", "CyberpunkDark_Wall8x4", "GreekLight_Window8x4", "FuturisticLight_Wall8x4",
               "IndustrialDark_Wall8x1", "RomanDark_Wall8x2", "GlassLight_Wall8x4", "ConcreteLight_Block8x8x4",
               "ConcreteDark_Block8x8x4", "GreekLight_Gate8x4", "GreekLight_Door8x4", "GreekLight_SideDoor8x4",
               "ModernLight_Gate8x4", "ModernLight_Door8x4", "RomanLight_Window8x4", "SecurityLight_Window8x4",
               "FuturisticLight_Window8x4", "IndustrialLight_Window8x4", "CyberpunkLight_Window8x4",
               "ConcreteLight_Angular8x4", "ConcreteLight_Tris8x4", "ConcreteLight_Wall8x8",
               "ShutterLight_Window8x4", "GlassSlidingLight_Gate8x4")):
        f = os.path.join(meshes, f"SM_SuperWalls_{nm}.fbx")
        if os.path.exists(f):
            walls.append(file_piece(f, kind="wall"))
    if VANILLA:
        for nm in ("SM_WallSet_Orange_8x4.glb",):
            f = os.path.join(VANILLA, nm)
            if os.path.exists(f):
                walls.append(file_piece(f, kind="wall"))
    if "--wallchunk" in ARGS:              # --wallchunk i/n: solo una parte delle pareti (controllo diviso in processi)
        ci, cn = (int(x) for x in ARGS[ARGS.index("--wallchunk") + 1].split("/"))
        walls = walls[ci::cn]
    if "--wallfilter" in ARGS:             # --wallfilter testo: solo le pareti col testo nel nome
        walls = [w for w in walls if ARGS[ARGS.index("--wallfilter") + 1] in w.name]
    print(f"PARETI {len(walls)}", flush=True)
    for w in (walls if "walls" in STAGES else []):
        for v in variants:
            for pid in found_ids:
                for ka in range(4):
                    if "Block" not in w.name:          # i blocchi si mettono accanto, non a cavallo del bordo
                        for kw in (0, 2):
                            test("parete-sul-bordo", P(v, pid), ka, w, kw, on_edge)
                    test("parete-accanto", P(v, pid), ka, w, 0, beside("+x"))
            if "Block" not in w.name:
                for pid in roof_ids:
                    for kb in range(4):
                        test("tetto-su-parete", w, 0, P(v, pid), kb, roof_on_wall)
    print(f"PARETI fatte (scene finora {SCENES[0]})", flush=True)
    # pezzi del gioco: impilati e affiancati alle nostre fondazioni
    if VANILLA:
        vp = []
        for nm in ("SM_Foundation_FicsitSet_8x4_01.glb", "SM_Foundation_Concrete_8x4.glb",
                   "fondazioni_tetti/SM_Foundation_Concrete_8x1.glb", "fondazioni_tetti/SM_Foundation_Concrete_8x2.glb",
                   "fondazioni_tetti/SM_ConcreteRamp_8x2_01.glb"):
            f = os.path.join(VANILLA, nm)
            if os.path.exists(f):
                p = file_piece(f, kind="vanilla")
                lo, hi = p.box
                h = round(hi.z - max(lo.z, 0.0))       # le fondazioni del gioco hanno l'origine sul fondo
                p.base = [[q - Vector((0, 0, h / 2)) for q in f] for f in p.base]
                p.box = (Vector((-4, -4, -h / 2)), Vector((4, 4, h / 2)))
                vp.append(p)
        for g in (vp if "game" in STAGES else []):
            for v in variants:
                for pid in found_ids + roof_ids:
                    for kb in range(4):
                        test("gioco-sotto", g, 0, P(v, pid), kb, stack)
                        test("gioco-sopra", P(v, pid), kb, g, 0, stack)
                        for d in DIRS:
                            test("gioco-accanto" + d, g, 0, P(v, pid), kb, beside(d))
        print(f"GIOCO fatto (scene finora {SCENES[0]})", flush=True)
        for g in (vanilla_roofs() if "vroofs" in STAGES else []):
            for v in variants:
                for pid in found_ids + roof_ids:
                    for kb in range(4):
                        for d in DIRS:
                            test("tetto-gioco-accanto" + d, g, 0, P(v, pid), kb, beside(d, True))
                        test("tetto-gioco-diagonale", g, 0, P(v, pid), kb, diag)
                        if pid in found_ids:
                            test("tetto-gioco-su-fondazione", P(v, pid), kb, g, 0, stack_centre)
                            test("tetto-gioco-su-fondazione-mezza-cella", P(v, pid), kb, g, 0, stack_shift)
            print(f"TETTO DEL GIOCO {g.name} fatto (scene finora {SCENES[0]})", flush=True)
    report()


main()
