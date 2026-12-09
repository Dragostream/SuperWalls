"""Forme e materiali delle pareti di Super Walls (Blender 5.2).

Convenzioni come le pareti del gioco (SM_WallSet_Orange_8x4, estratta con FModel):
  X = spessore (0,5 m, da -0,25 a +0,25), Y = larghezza (8 m, da -4 a +4), Z = altezza (da 0 in su), origine
  al centro della base. Le facce sono dettagliate uguali sui due lati (tranne la pensilina dello stile Moderno).
Gli UV sono in metri / 4: le texture di make_textures.py coprono 4 x 4 m e i giunti cadono sulla griglia da 8 m.

Slot materiale: Body (texture dello stile), Trim (profili, telai, modanature), Glass (vetro), Glow (luci e neon).
I blocchi hanno base 8 x 8 m (X e Y da -4 a +4) e l'origine al centro della base.
"""
import itertools
import math
from pathlib import Path

import bpy
from mathutils import Matrix, Vector

TOOLS = Path(__file__).resolve().parent
ART = TOOLS.parent / "Art"
PREFIX = "SuperWalls"
T = 0.25          # metà spessore
W = 4.0           # metà larghezza
UV_M = 4.0        # metri per unità di UV
SLOTS = ("Body", "Trim", "Glass", "Glow")

STYLES = {
    "Concrete": {"it": "Cemento", "rough": 0.86, "metal": 0.0, "trim_rough": 0.45, "trim_metal": 0.6,
                 "trim": {"Light": (0.20, 0.21, 0.22), "Dark": (0.075, 0.075, 0.08)}},
    "Road": {"it": "Strada", "rough": 0.9, "metal": 0.0, "trim_rough": 0.5, "trim_metal": 0.7,
             "trim": {"Light": (0.52, 0.53, 0.54), "Dark": (0.13, 0.13, 0.14)}},
    "Industrial": {"it": "Industriale", "rough": 0.42, "metal": 0.65, "trim_rough": 0.5, "trim_metal": 0.55,
                   "trim": {"Light": (0.27, 0.30, 0.34), "Dark": (0.055, 0.055, 0.06)}},
    "Glass": {"it": "Vetro", "rough": 0.32, "metal": 0.85, "trim_rough": 0.4, "trim_metal": 0.5,
              "trim": {"Light": (0.36, 0.38, 0.40), "Dark": (0.04, 0.04, 0.045)}},
    "Cyberpunk": {"it": "Cyberpunk", "rough": 0.38, "metal": 0.75, "trim_rough": 0.35, "trim_metal": 0.8,
                  "trim": {"Light": (0.16, 0.17, 0.19), "Dark": (0.035, 0.035, 0.04)},
                  "glow": {"Light": (0.0, 0.85, 1.0), "Dark": (1.0, 0.08, 0.62)}},
    "Futuristic": {"it": "Futuristico", "rough": 0.22, "metal": 0.1, "trim_rough": 0.3, "trim_metal": 0.5,
                   "trim": {"Light": (0.62, 0.64, 0.67), "Dark": (0.05, 0.05, 0.055)},
                   "glow": {"Light": (0.35, 0.85, 1.0), "Dark": (1.0, 0.45, 0.08)}},
    "Modern": {"it": "Moderno", "rough": 0.9, "metal": 0.0, "trim_rough": 0.4, "trim_metal": 0.6,
               "trim": {"Light": (0.03, 0.03, 0.032), "Dark": (0.42, 0.31, 0.20)}},
    "Roman": {"it": "Romano", "rough": 0.88, "metal": 0.0, "trim_rough": 0.8, "trim_metal": 0.0,
              "trim": {"Light": (0.80, 0.74, 0.62), "Dark": (0.76, 0.70, 0.58)}},
    "Greek": {"it": "Greco", "rough": 0.5, "metal": 0.0, "trim_rough": 0.45, "trim_metal": 0.0,
              "trim": {"Light": (0.84, 0.81, 0.74), "Dark": (0.25, 0.25, 0.26)}},
}
STYLE_ORDER = ["Concrete", "Road", "Industrial", "Glass", "Cyberpunk", "Futuristic", "Modern", "Roman", "Greek"]
TONES = {"Light": "chiaro", "Dark": "scuro"}
GLASS_TINT = {"Light": (0.80, 0.90, 0.95), "Dark": (0.52, 0.55, 0.58)}

PIECES = [
    dict(id="Wall8x1", it="Parete 8×1", shape="rect", h=1.0),
    dict(id="Wall8x2", it="Parete 8×2", shape="rect", h=2.0),
    dict(id="Wall8x4", it="Parete 8×4", shape="rect", h=4.0),
    dict(id="Wall8x8", it="Parete 8×8", shape="rect", h=8.0),
    dict(id="Window8x4", it="Finestra 8×4", shape="rect", h=4.0, window=True),
    dict(id="Door8x4", it="Porta centrale 8×4", shape="rect", h=4.0, door="centre"),
    dict(id="SideDoor8x4", it="Porta laterale 8×4", shape="rect", h=4.0, door="side"),
    dict(id="Gate8x4", it="Portone 8×4", shape="rect", h=4.0, door="gate"),
    dict(id="Gate8x8", it="Portone grande 8×8", shape="rect", h=8.0, door="gate"),
    dict(id="Tris8x4", it="Triangolo 8×4", shape="tris", h=4.0),
    dict(id="FlipTris8x4", it="Triangolo rovesciato 8×4", shape="fliptris", h=4.0),
    dict(id="Angular8x4", it="Inclinata 8×4", shape="angular", h=4.0, depth=2.0),
    dict(id="CornerRamp8x4", it="Angolo per rampe 8×4", shape="corner", h=4.0),
    dict(id="CornerPost4", it="Pilastro d'angolo 4 m", shape="post", h=4.0),
    dict(id="Block8x8x4", it="Blocco 8×8×4", shape="block", h=4.0),
    dict(id="Block8x8x8", it="Blocco 8×8×8", shape="block", h=8.0),
]
PIECE = {p["id"]: p for p in PIECES}


# ---------------------------------------------------------------- costruttore di mesh

def newell(pts):
    n = Vector((0.0, 0.0, 0.0))
    for a, b in zip(pts, pts[1:] + pts[:1]):
        n.x += (a.y - b.y) * (a.z + b.z)
        n.y += (a.z - b.z) * (a.x + b.x)
        n.z += (a.x - b.x) * (a.y + b.y)
    return n


def _ccw(poly):
    twice = sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(poly, poly[1:] + poly[:1]))
    return list(poly) if twice > 0 else list(poly)[::-1]


def _inside(p, clip, eps=1e-9):
    """Punto (y, z) dentro il poligono convesso clip (antiorario), bordo compreso."""
    for a, b in zip(clip, clip[1:] + clip[:1]):
        if (b[0] - a[0]) * (p[1] - a[1]) - (b[1] - a[1]) * (p[0] - a[0]) < -eps:
            return False
    return True


def clip_convex(poly, clip):
    """Parte del poligono convesso poly (piano YZ) dentro il poligono convesso clip (Sutherland-Hodgman)."""
    out = [tuple(p) for p in poly]
    clip = _ccw([tuple(p) for p in clip])
    for a, b in zip(clip, clip[1:] + clip[:1]):
        if len(out) < 3:
            return []

        def side(p):
            return (b[0] - a[0]) * (p[1] - a[1]) - (b[1] - a[1]) * (p[0] - a[0])

        new = []
        for i, p in enumerate(out):
            q = out[(i + 1) % len(out)]
            sp, sq = side(p), side(q)
            if sp >= -1e-9:
                new.append(p)
            if (sp >= -1e-9) != (sq >= -1e-9):
                t = sp / (sp - sq)
                new.append((p[0] + t * (q[0] - p[0]), p[1] + t * (q[1] - p[1])))
        clean = []
        for p in new:
            if not clean or math.dist(p, clean[-1]) > 1e-7:
                clean.append(p)
        if len(clean) > 1 and math.dist(clean[0], clean[-1]) <= 1e-7:
            clean.pop()
        out = clean
    return out if len(out) >= 3 else []


# ---------------------------------------------------------------- facce sovrapposte (z-fighting)

def _area2(poly):
    return abs(sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(poly, poly[1:] + poly[:1]))) / 2.0


def _half(poly, a, b, left):
    """Parte di poly a sinistra (left) o a destra della retta a -> b."""
    out = []
    for i, p in enumerate(poly):
        q = poly[(i + 1) % len(poly)]
        sp = (b[0] - a[0]) * (p[1] - a[1]) - (b[1] - a[1]) * (p[0] - a[0])
        sq = (b[0] - a[0]) * (q[1] - a[1]) - (b[1] - a[1]) * (q[0] - a[0])
        if not left:
            sp, sq = -sp, -sq
        if sp >= 0:
            out.append(p)
        if (sp >= 0) != (sq >= 0):
            t = sp / (sp - sq)
            out.append((p[0] + t * (q[0] - p[0]), p[1] + t * (q[1] - p[1])))
    return out if len(out) >= 3 else []


def _minus(poly, clip):
    """poly meno il poligono convesso clip, in pezzi convessi (poly convesso)."""
    pieces, rest = [], poly
    clip = _ccw(clip)
    for a, b in zip(clip, clip[1:] + clip[:1]):
        outside = _half(rest, a, b, left=False)
        if outside and _area2(outside) > 1e-8:
            pieces.append(outside)
        rest = _half(rest, a, b, left=True)
        if not rest or _area2(rest) <= 1e-8:
            break
    return pieces


def _convex_parts(poly):
    """Il poligono stesso se è convesso, altrimenti i suoi triangoli."""
    turns = set()
    for i in range(len(poly)):
        a, b, c = poly[i - 2], poly[i - 1], poly[i]
        cross = (b[0] - a[0]) * (c[1] - b[1]) - (b[1] - a[1]) * (c[0] - b[0])
        if abs(cross) > 1e-12:
            turns.add(cross > 0)
    if len(turns) <= 1:
        return [list(poly)]
    from mathutils.geometry import tessellate_polygon
    return [[poly[k] for k in tri] for tri in tessellate_polygon([[Vector((p[0], p[1], 0.0)) for p in poly]])]


RIM = 0.01   # di quanto la cima sale e il fondo scende (e rientrano) rispetto alla griglia: vedi lift_rims


def lift_rims(mb, h, block=False, d=RIM):
    """Cima e fondo del pezzo fuori dai piani della griglia, come fanno i pezzi del gioco.
    Una fondazione a filo con la cima di una parete ha la faccia superiore alla stessa quota e copre metà dello
    spessore della parete: le due facce rivolte in alto coincidono e in gioco sfarfallano (le fondazioni Ficsit
    del gioco lo evitano con un bordo rialzato di 4 cm, quelle di cemento e i nostri blocchi no). Qui ogni faccia
    orizzontale a quota h rivolta in alto sale di d, ogni faccia a quota 0 rivolta in basso scende di d, e
    rientrano: X e Y si scalano verso il centro in modo che il bordo esterno del pezzo arretri di d (anche alle
    teste, così due pareti impilate non hanno strisce verticali in comune). Uno smusso unisce il cappello alle
    facce laterali, che restano dove sono. Due pezzi impilati: i cappelli stanno uno dentro l'altro, senza facce
    in comune. Lavora sulle facce di remove_covered (vertici propri per ogni faccia). Per i blocchi (block=True)
    stringe anche i fianchi a d dalla griglia."""
    mb = remove_covered(mb)
    if block:
        d *= 2   # i blocchi salgono più delle pareti: affiancati, il cappello del blocco copre quello della parete
        # i fianchi dei blocchi (profili e zoccoli compresi) almeno d dentro la griglia degli 8 m, come le fondazioni
        # del gioco: a filo, la testa di una parete sul bordo coinciderebbe con il fianco
        ext = max(max(abs(v.x) for v in mb.verts), max(abs(v.y) for v in mb.verts))
        if ext > W - d:
            k = (W - d) / ext
            mb.verts = [Vector((v.x * k, v.y * k, v.z)) for v in mb.verts]
    out = MeshBuilder()
    sx = 1.0 - d / max(max(abs(v.x) for v in mb.verts), 4 * d)
    sy = 1.0 - d / max(max(abs(v.y) for v in mb.verts), 4 * d)

    for f, slot, uv in zip(mb.faces, mb.slots, mb.uvs):
        pts = [mb.verts[k] for k in f]
        n = newell(pts)
        up = n.length > 1e-12 and n.normalized().z > 0.9999 and all(abs(p.z - h) < 1e-6 for p in pts)
        down = n.length > 1e-12 and n.normalized().z < -0.9999 and all(abs(p.z) < 1e-6 for p in pts)
        if not (up or down):
            base = len(out.verts)
            out.verts.extend(Vector(p) for p in pts)
            out.faces.append(list(range(base, base + len(pts))))
            out.slots.append(slot)
            out.uvs.append(list(uv))
            continue
        z = h + d if up else -d
        moved = [Vector((p.x * sx, p.y * sy, z)) for p in pts]
        base = len(out.verts)
        out.verts.extend(moved)
        out.faces.append(list(range(base, base + len(moved))))
        out.slots.append(slot)
        out.uvs.append(list(uv))
        centre = sum(moved, Vector()) / len(moved)
        for i in range(len(pts)):
            a0, b0 = pts[i], pts[(i + 1) % len(pts)]
            a1, b1 = moved[i], moved[(i + 1) % len(pts)]
            mid = (a0 + b0) / 2
            away = Vector((mid.x - centre.x, mid.y - centre.y, 0.0))
            outward = away + Vector((0.0, 0.0, 1.0 if up else -1.0)) * (away.length or 1.0)
            out.face([a0, b0, b1, a1], slot, outward)
    return out


# Chi resta visibile quando due facce coincidono: profili, telai, luci e ante sopra il corpo, il corpo sopra il vetro.
SLOT_RANK = {"Glass": 0, "Body": 1}


def remove_covered(mb):
    """Toglie da ogni faccia la parte coperta da un'altra faccia sullo stesso piano e rivolta dallo stesso lato
    (per il vetro anche dal lato opposto): due facce così si contendono gli stessi pixel e in gioco sfarfallano
    (z-fighting), per esempio il bordo superiore del corpo sotto la cornice o il fondo del vano finestra sotto il
    davanzale. Resta la faccia di rango più alto (SLOT_RANK, poi la più grande); l'altra perde solo la parte
    coperta. Niente vertici spostati: la sagoma del pezzo non cambia. Gli UV dei pezzi tagliati seguono la
    proiezione della faccia originale."""
    info, groups = [], {}
    for i, (f, slot) in enumerate(zip(mb.faces, mb.slots)):
        pts = [mb.verts[k] for k in f]
        n = newell(pts)
        if n.length < 1e-12:
            info.append(None)
            continue
        n = n.normalized()
        k = max(range(3), key=lambda a: abs(n[a]))
        axes = [a for a in range(3) if a != k]
        sign = 1 if n[k] > 0 else -1
        canon = tuple(round(c * sign, 3) + 0.0 for c in n)
        d = round(sign * n.dot(pts[0]), 4) + 0.0
        poly = [(p[axes[0]], p[axes[1]]) for p in pts]
        info.append(dict(n=n, k=k, axes=axes, sign=sign, poly=poly, slot=slot, d=sign * n.dot(pts[0]),
                         key=(SLOT_RANK.get(slot, 2), _area2(poly), -i)))
        groups.setdefault((canon, d), []).append(i)

    def bbox(poly):
        xs, ys = [p[0] for p in poly], [p[1] for p in poly]
        return min(xs), max(xs), min(ys), max(ys)

    out = MeshBuilder()
    for i, (f, slot, uv) in enumerate(zip(mb.faces, mb.slots, mb.uvs)):
        me = info[i]
        pieces = None
        if me is not None:
            canon = tuple(round(c * me["sign"], 3) + 0.0 for c in me["n"])
            d = round(me["sign"] * me["n"].dot(mb.verts[f[0]]), 4) + 0.0
            x0, x1, y0, y1 = bbox(me["poly"])
            # anche i gruppi vicini: due facce sullo stesso piano possono cadere ai due lati di un arrotondamento
            near = set()
            for dc in itertools.product((-1e-3, 0.0, 1e-3), repeat=3):
                for dd in (-1e-4, 0.0, 1e-4):
                    key = (tuple(round(c + e, 3) + 0.0 for c, e in zip(canon, dc)), round(d + dd, 4) + 0.0)
                    near.update(groups.get(key, ()))
            for j in sorted(near):
                other = info[j]
                if j == i or other["key"] <= me["key"]:
                    continue
                # normale e distanza canoniche (segno scelto sull'asse dominante): uguali anche per facce opposte
                if other["k"] != me["k"] or (other["n"] * other["sign"]).dot(me["n"] * me["sign"]) < 1 - 1e-6 or                         abs(other["d"] - me["d"]) > 1.5e-4:
                    continue
                if other["sign"] != me["sign"] and slot != "Glass":
                    continue
                ox0, ox1, oy0, oy1 = bbox(other["poly"])
                if ox0 >= x1 - 1e-7 or ox1 <= x0 + 1e-7 or oy0 >= y1 - 1e-7 or oy1 <= y0 + 1e-7:
                    continue
                if pieces is None:
                    pieces = _convex_parts(me["poly"])
                for part in _convex_parts(other["poly"]):
                    pieces = [q for p in pieces for q in _minus(p, part)]
        if pieces is None or (len(pieces) == 1 and abs(_area2(pieces[0]) - _area2(me["poly"])) < 1e-9):
            base = len(out.verts)
            out.verts.extend(mb.verts[k] for k in f)
            out.faces.append(list(range(base, base + len(f))))
            out.slots.append(slot)
            out.uvs.append(uv)
            continue
        # UV come funzione affine delle coordinate 2D della faccia originale (proiezione a scatola: piana)
        P = me["poly"]
        a = 0
        b = max(range(len(P)), key=lambda t: math.dist(P[a], P[t]))
        c = max(range(len(P)), key=lambda t: abs((P[b][0] - P[a][0]) * (P[t][1] - P[a][1])
                                                 - (P[b][1] - P[a][1]) * (P[t][0] - P[a][0])))
        det = (P[b][0] - P[a][0]) * (P[c][1] - P[a][1]) - (P[b][1] - P[a][1]) * (P[c][0] - P[a][0])

        def uv_at(q):
            s = ((q[0] - P[a][0]) * (P[c][1] - P[a][1]) - (q[1] - P[a][1]) * (P[c][0] - P[a][0])) / det
            t = ((P[b][0] - P[a][0]) * (q[1] - P[a][1]) - (P[b][1] - P[a][1]) * (q[0] - P[a][0])) / det
            return tuple(uv[a][m] + s * (uv[b][m] - uv[a][m]) + t * (uv[c][m] - uv[a][m]) for m in range(2))

        n, k, axes = me["n"], me["k"], me["axes"]
        plane = n.dot(mb.verts[f[0]])
        for piece in pieces:
            # un vertice che cade sulla retta di taglio esce due volte da _half: via i doppioni consecutivi
            piece = [q for t, q in enumerate(piece) if math.dist(q, piece[t - 1]) > 1e-6]
            if len(piece) < 3 or _area2(piece) < 1e-7:
                continue
            pts = []
            for q in piece:
                p = [0.0, 0.0, 0.0]
                p[axes[0]], p[axes[1]] = q
                p[k] = (plane - n[axes[0]] * q[0] - n[axes[1]] * q[1]) / n[k]
                pts.append(Vector(p))
            uvs = [uv_at(q) for q in piece]
            if newell(pts).dot(n) < 0:
                pts.reverse()
                uvs.reverse()
            base = len(out.verts)
            out.verts.extend(pts)
            out.faces.append(list(range(base, base + len(pts))))
            out.slots.append(slot)
            out.uvs.append(uvs)
    return out


class MeshBuilder:
    """Facce con slot materiale e UV in proiezione a scatola (metri / 4), calcolati nel sistema del pezzo.

    Con clip (poligono convesso del piano YZ, il contorno del pezzo) le scatole e i prismi che escono dal
    contorno vengono rifilati al contorno e chiusi: niente travi o zoccoli che sporgono dalle rampe."""

    def __init__(self, clip=None):
        self.verts, self.faces, self.slots, self.uvs = [], [], [], []
        self.clip = _ccw([tuple(p) for p in clip]) if clip else None

    def _outside(self, poly):
        return self.clip is not None and not all(_inside(p, self.clip) for p in poly)

    def face(self, pts, slot, outward):
        pts = [Vector(p) for p in pts]
        clean = [p for i, p in enumerate(pts) if (p - pts[i - 1]).length > 1e-7]
        if len(clean) < 3:
            return
        pts = clean
        n = newell(pts)
        if n.length < 1e-8:
            return
        if n.dot(Vector(outward)) < 0:
            pts.reverse()
            n = -n
        ax, ay, az = abs(n.x), abs(n.y), abs(n.z)
        uv = []
        for p in pts:
            if ax >= ay and ax >= az:
                u = (p.y + W) if n.x > 0 else (W - p.y)
                uv.append((u / UV_M, p.z / UV_M))
            elif ay >= az:
                u = (W - p.x) if n.y > 0 else (p.x + W)
                uv.append((u / UV_M, p.z / UV_M))
            else:
                uv.append(((p.y + W) / UV_M, (p.x + W) / UV_M))
        base = len(self.verts)
        self.verts.extend(pts)
        self.faces.append(list(range(base, base + len(pts))))
        self.slots.append(slot)
        self.uvs.append(uv)

    def box(self, x0, x1, y0, y1, z0, z1, slot):
        if x1 - x0 < 1e-6 or y1 - y0 < 1e-6 or z1 - z0 < 1e-6:
            return
        rect = [(y0, z0), (y1, z0), (y1, z1), (y0, z1)]
        if self._outside(rect):
            self.prism(rect, x0, x1, slot)
            return
        self.face([(x1, y0, z0), (x1, y1, z0), (x1, y1, z1), (x1, y0, z1)], slot, (1, 0, 0))
        self.face([(x0, y0, z0), (x0, y1, z0), (x0, y1, z1), (x0, y0, z1)], slot, (-1, 0, 0))
        self.face([(x0, y1, z0), (x1, y1, z0), (x1, y1, z1), (x0, y1, z1)], slot, (0, 1, 0))
        self.face([(x0, y0, z0), (x1, y0, z0), (x1, y0, z1), (x0, y0, z1)], slot, (0, -1, 0))
        self.face([(x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1)], slot, (0, 0, 1))
        self.face([(x0, y0, z0), (x1, y0, z0), (x1, y1, z0), (x0, y1, z0)], slot, (0, 0, -1))

    def prism(self, poly, x0, x1, slot):
        """Poligono convesso nel piano YZ estruso da x0 a x1."""
        if self._outside(poly):
            poly = clip_convex(poly, self.clip)
            twice = sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(poly, poly[1:] + poly[:1]))
            if len(poly) < 3 or abs(twice) < 2e-6:
                return
        self.face([(x1, y, z) for y, z in poly], slot, (1, 0, 0))
        self.face([(x0, y, z) for y, z in poly], slot, (-1, 0, 0))
        cy = sum(p[0] for p in poly) / len(poly)
        cz = sum(p[1] for p in poly) / len(poly)
        for (ya, za), (yb, zb) in zip(poly, poly[1:] + poly[:1]):
            ny, nz = zb - za, -(yb - ya)
            if ny * ((ya + yb) / 2 - cy) + nz * ((za + zb) / 2 - cz) < 0:
                ny, nz = -ny, -nz
            self.face([(x0, ya, za), (x1, ya, za), (x1, yb, zb), (x0, yb, zb)], slot, (0, ny, nz))

    def column(self, profile, axis, z0, z1, slot, cut_normal=None):
        """Profilo chiuso nel piano XY (lista di punti) estruso in Z; le facce laterali guardano lontano dall'asse.
        Il lato che chiude il profilo (ultimo -> primo) usa cut_normal se dato (taglio piatto della mezza colonna)."""
        n = len(profile)
        for i in range(n):
            a, b = profile[i], profile[(i + 1) % n]
            if i == n - 1 and cut_normal is not None:
                hint = (cut_normal[0], cut_normal[1], 0)
            else:
                hint = ((a[0] + b[0]) / 2 - axis[0], (a[1] + b[1]) / 2 - axis[1], 0)
            self.face([(a[0], a[1], z0), (b[0], b[1], z0), (b[0], b[1], z1), (a[0], a[1], z1)], slot, hint)
        self.face([(x, y, z1) for x, y in profile], slot, (0, 0, 1))
        self.face([(x, y, z0) for x, y in profile], slot, (0, 0, -1))

    def beam(self, a, b, w, x0, x1, slot, inside):
        """Trave lungo il segmento a-b del piano YZ, larga w verso il punto 'inside'."""
        a, b = Vector(a), Vector(b)
        d = (b - a).normalized()
        n = Vector((-d.y, d.x))
        if n.dot(Vector(inside) - a) < 0:
            n = -n
        self.prism([tuple(a), tuple(b), tuple(b + n * w), tuple(a + n * w)], x0, x1, slot)

    def extend(self, other, matrix):
        for idx, slot, uv in zip(other.faces, other.slots, other.uvs):
            base = len(self.verts)
            self.verts.extend(matrix @ other.verts[i] for i in idx)
            self.faces.append(list(range(base, base + len(idx))))
            self.slots.append(slot)
            self.uvs.append(uv)
        return self

    def transform(self, matrix):
        self.verts = [matrix @ v for v in self.verts]
        return self


# ---------------------------------------------------------------- aperture e pareti con aperture

class Opening:
    """Apertura rettangolare o ad arco (rettangolo fino a z1 più un semicerchio di raggio metà larghezza)."""

    def __init__(self, y0, y1, z0, z1, kind="rect", role="door"):
        self.y0, self.y1, self.z0, self.z1, self.kind, self.role = y0, y1, z0, z1, kind, role
        self.r, self.yc = (y1 - y0) / 2, (y0 + y1) / 2

    @property
    def top(self):
        return self.z1 + (self.r if self.kind == "arch" else 0.0)

    def zrange(self, y):
        if self.kind == "arch":
            d = y - self.yc
            return self.z0, self.z1 + math.sqrt(max(0.0, self.r * self.r - d * d))
        return self.z0, self.z1

    def breaks(self, n=20):
        if self.kind == "arch":
            return [self.yc - self.r * math.cos(math.pi * i / n) for i in range(n + 1)]
        return [self.y0, self.y1]

    def yspan(self, z):
        if self.z0 < z <= self.z1:
            return self.y0, self.y1
        if self.kind == "arch" and self.z1 < z < self.top:
            d = math.sqrt(max(0.0, self.r * self.r - (z - self.z1) ** 2))
            return self.yc - d, self.yc + d
        return None


def outline_fns(shape, h, rise=1):
    # il lato obliquo dei triangoli sta RIM fuori dalla linea della falda di un tetto da 4 m (come la cima delle
    # altre pareti): sulla linea coinciderebbe con la cima o il fondo di un tetto abbassato di 20 cm
    if shape == "tris":
        top = (lambda y: h * (y + W) / (2 * W) + RIM) if rise > 0 else (lambda y: h * (W - y) / (2 * W) + RIM)
        return (lambda y: 0.0), top
    if shape == "fliptris":
        bottom = (lambda y: h * (y + W) / (2 * W) - RIM) if rise > 0 else (lambda y: h * (W - y) / (2 * W) - RIM)
        return bottom, (lambda y: h)
    return (lambda y: 0.0), (lambda y: h)


def outline(shape, h, rise=1):
    if shape == "tris":
        return [(-W, 0.0), (W, 0.0), (W, h + RIM), (-W, RIM)] if rise > 0 else             [(-W, 0.0), (W, 0.0), (W, RIM), (-W, h + RIM)]
    if shape == "fliptris":
        return [(-W, -RIM), (W, h - RIM), (W, h), (-W, h)] if rise > 0 else             [(W, -RIM), (W, h), (-W, h), (-W, h - RIM)]
    return [(-W, 0.0), (W, 0.0), (W, h), (-W, h)]


def _intervals(bottom, top, openings, y, ymid):
    """Tratti pieni alla larghezza y (le aperture attive si decidono a ymid): sempre n+1 tratti per n aperture."""
    lo, hi = bottom(y), top(y)
    cuts = sorted(o.zrange(y) for o in openings if o.y0 < ymid < o.y1)
    out, cur = [], lo
    for a, b in cuts:
        out.append((cur, max(cur, min(hi, a))))
        cur = max(cur, min(hi, b))
    out.append((cur, max(cur, hi)))
    return out


def _difference(a, b):
    """Tratti di a non coperti da b (liste di intervalli ordinati)."""
    out = []
    for lo, hi in a:
        segs = [(lo, hi)]
        for c, d in b:
            nxt = []
            for s, e in segs:
                if d <= s or c >= e:
                    nxt.append((s, e))
                    continue
                if c > s:
                    nxt.append((s, c))
                if d < e:
                    nxt.append((d, e))
            segs = nxt
        out.extend(s for s in segs if s[1] - s[0] > 1e-6)
    return out


def wall_face(mb, bottom, top, openings, x0, x1, slot, y_range=(-W, W), extra=()):
    """Parete piena tra bottom(y) e top(y) con aperture rettangolari o ad arco; mesh chiusa."""
    ya_, yb_ = y_range
    ys = {ya_, yb_, *extra}
    for o in openings:
        ys.update(y for y in o.breaks() if ya_ <= y <= yb_)
    ys = sorted(ys)
    strips = []
    for ya, yb in zip(ys, ys[1:]):
        if yb - ya < 1e-7:
            continue
        ym = (ya + yb) / 2
        A, B = _intervals(bottom, top, openings, ya, ym), _intervals(bottom, top, openings, yb, ym)
        strips.append((ya, yb, A, B))
        for (la, ha), (lb, hb) in zip(A, B):
            if ha - la < 1e-6 and hb - lb < 1e-6:
                continue
            for x, nx in ((x1, 1), (x0, -1)):
                mb.face([(x, ya, la), (x, yb, lb), (x, yb, hb), (x, ya, ha)], slot, (nx, 0, 0))
            # fondo e cima del tratto
            mb.face([(x0, ya, la), (x1, ya, la), (x1, yb, lb), (x0, yb, lb)], slot, (0, lb - la, -(yb - ya)))
            mb.face([(x0, ya, ha), (x1, ya, ha), (x1, yb, hb), (x0, yb, hb)], slot, (0, -(hb - ha), yb - ya))
    # facce verticali dove cambiano i tratti tra una striscia e la successiva
    for k in range(len(strips) + 1):
        left = strips[k - 1][3] if k > 0 else []
        right = strips[k][2] if k < len(strips) else []
        y = strips[k - 1][1] if k > 0 else strips[k][0]
        for lo, hi in _difference(left, right):
            mb.face([(x0, y, lo), (x1, y, lo), (x1, y, hi), (x0, y, hi)], slot, (0, 1, 0))
        for lo, hi in _difference(right, left):
            mb.face([(x0, y, lo), (x1, y, lo), (x1, y, hi), (x0, y, hi)], slot, (0, -1, 0))


def filled_z(bottom, top, openings, y):
    return [iv for iv in _intervals(bottom, top, openings, y, y) if iv[1] - iv[0] > 1e-6]


def filled_y(poly, openings, z):
    span = poly_span_y(poly, z)
    if not span:
        return []
    cuts = sorted(s for s in (o.yspan(z) for o in openings) if s)
    return _difference([span], cuts)


def base_spans(poly, ops):
    """Tratti del contorno appoggiati a terra (lati orizzontali a z = 0) meno le porte: lì vanno zoccoli e stilobati."""
    spans = sorted((min(a[0], b[0]), max(a[0], b[0])) for a, b in zip(poly, poly[1:] + poly[:1])
                   if a[1] == 0.0 and b[1] == 0.0 and a[0] != b[0])
    return _difference(spans, [(o.y0, o.y1) for o in ops if o.z0 <= 0])


def poly_span_y(poly, z):
    ys = []
    for (ya, za), (yb, zb) in zip(poly, poly[1:] + poly[:1]):
        if (za - z) * (zb - z) <= 0 and abs(zb - za) > 1e-9:
            t = (z - za) / (zb - za)
            ys.append(ya + t * (yb - ya))
    return (min(ys), max(ys)) if ys else None


def arch_ring(mb, o, w, x0, x1, slot, n=20, keystone=True):
    """Anello dell'arco (conci) attorno all'apertura ad arco, più la chiave in cima."""
    r0, r1 = o.r, o.r + w
    for i in range(n):
        a0, a1 = math.pi * i / n, math.pi * (i + 1) / n
        p = [(o.yc - r0 * math.cos(a0), o.z1 + r0 * math.sin(a0)), (o.yc - r1 * math.cos(a0), o.z1 + r1 * math.sin(a0)),
             (o.yc - r1 * math.cos(a1), o.z1 + r1 * math.sin(a1)), (o.yc - r0 * math.cos(a1), o.z1 + r0 * math.sin(a1))]
        mb.prism(p, x0, x1, slot)
    if keystone:
        kw = w * 0.9
        mb.prism([(o.yc - kw / 2, o.top - 0.02), (o.yc + kw / 2, o.top - 0.02), (o.yc + kw * 0.7, o.top + w + 0.08),
                  (o.yc - kw * 0.7, o.top + w + 0.08)], x0 - 0.02, x1 + 0.02, slot)


# ---------------------------------------------------------------- aperture per stile

def piece_openings(style, piece):
    kind = piece.get("door")
    arch = style == "Roman"
    if piece.get("window"):
        if style == "Roman":
            return [Opening(c - 0.6, c + 0.6, 1.0, 2.2, "arch", "window") for c in (-2.4, 0.0, 2.4)]
        if style == "Greek":
            return [Opening(-2.8, -0.8, 1.2, 2.8, role="window"), Opening(0.8, 2.8, 1.2, 2.8, role="window")]
        if style in ("Industrial", "Cyberpunk"):
            return [Opening(-3.4, 3.4, 1.4, 3.0, role="window")]
        if style == "Modern":
            return [Opening(-2.6, 2.6, 0.7, 3.1, role="window")]
        if style == "Futuristic":
            return [Opening(-3.0, 3.0, 1.25, 3.1, role="window")]
        return [Opening(-3.0, 3.0, 1.0, 3.0, role="window")]
    if kind == "centre":
        if arch:
            return [Opening(-1.0, 1.0, 0.0, 2.5, "arch")]
        return [Opening(-1.2, 1.2, 0.0, 3.0 if style != "Greek" else 2.9)]
    if kind == "side":
        if arch:
            return [Opening(1.0, 3.0, 0.0, 2.5, "arch")]
        return [Opening(1.0, 3.2, 0.0, 3.0 if style != "Greek" else 2.9)]
    if kind == "gate":
        tall = piece["h"] >= 8
        if arch and tall:
            return [Opening(-3.0, 3.0, 0.0, 3.2, "arch", "gate")]
        if tall:
            return [Opening(-3.0, 3.0, 0.0, 6.0 if style == "Greek" else 6.4, role="gate")]
        return [Opening(-3.0, 3.0, 0.0, 2.9 if style in ("Greek", "Roman") else 3.4, role="gate")]
    return []


def window_mullions(style, o):
    width = o.y1 - o.y0
    n = max(1, round(width / 2.0))
    return [o.y0 + width * k / n for k in range(1, n)]


def glazing(mb, o, trim_x=0.06, mullions=None, sill=True, f=0.08):
    """Telaio, montanti, davanzale e vetro di una finestra (rettangolare o ad arco)."""
    if o.kind == "arch":
        mb.box(-trim_x, trim_x, o.y0, o.y1, o.z0, o.z0 + f, "Trim")
        mb.box(-trim_x, trim_x, o.y0, o.y0 + f, o.z0, o.z1, "Trim")
        mb.box(-trim_x, trim_x, o.y1 - f, o.y1, o.z0, o.z1, "Trim")
        arch_ring(mb, Opening(o.y0 + f, o.y1 - f, o.z0, o.z1, "arch"), f, -trim_x, trim_x, "Trim", keystone=False)
        inner = Opening(o.y0 + f, o.y1 - f, o.z0 + f, o.z1, "arch")
        wall_face(mb, lambda y: o.z0 + f, lambda y: inner.zrange(y)[1], [], -0.01, 0.01, "Glass",
                  y_range=(o.y0 + f, o.y1 - f), extra=inner.breaks())
    else:
        mb.box(-trim_x, trim_x, o.y0, o.y1, o.z0, o.z0 + f, "Trim")
        mb.box(-trim_x, trim_x, o.y0, o.y1, o.z1 - f, o.z1, "Trim")
        mb.box(-trim_x, trim_x, o.y0, o.y0 + f, o.z0, o.z1, "Trim")
        mb.box(-trim_x, trim_x, o.y1 - f, o.y1, o.z0, o.z1, "Trim")
        for y in (mullions if mullions is not None else window_mullions(None, o)):
            mb.box(-trim_x, trim_x, y - 0.04, y + 0.04, o.z0, o.z1, "Trim")
        mb.box(-0.01, 0.01, o.y0 + f, o.y1 - f, o.z0 + f, o.z1 - f, "Glass")
    if sill:
        mb.box(-T - 0.06, T + 0.06, o.y0 - 0.08, o.y1 + 0.08, o.z0 - 0.06, o.z0, "Trim")


def door_lining(mb, o, depth=T + 0.02, f=0.1, slot="Trim"):
    """Telaio della porta o del portone sullo spessore del muro (stipiti e architrave o arco)."""
    if o.kind == "arch":
        mb.box(-depth, depth, o.y0, o.y0 + f, o.z0, o.z1, slot)
        mb.box(-depth, depth, o.y1 - f, o.y1, o.z0, o.z1, slot)
        arch_ring(mb, Opening(o.y0, o.y1, o.z0, o.z1, "arch"), 0.32, -depth, depth, slot)
        return
    mb.box(-depth, depth, o.y0, o.y0 + f, o.z0, o.z1, slot)
    mb.box(-depth, depth, o.y1 - f, o.y1, o.z0, o.z1, slot)
    mb.box(-depth, depth, o.y0, o.y1, o.z1 - f, o.z1, slot)


def frame_openings(mb, style, ops, trim_x=0.06, depth=T + 0.02, f=0.1, sill=True):
    for o in ops:
        if o.role == "window":
            glazing(mb, o, trim_x=trim_x, sill=sill)
        else:
            door_lining(mb, o, depth=depth, f=f)


# ---------------------------------------------------------------- stili

def _builder(piece, poly):
    """Costruttore del pezzo: rampe e rampe rovesciate rifilano al contorno travi, zoccoli e cornici."""
    return MeshBuilder(clip=poly if piece["shape"] in ("tris", "fliptris") else None)


def _rect_like(piece):
    return piece["shape"] in ("rect", "angular")


def _body(mb, piece, fns, ops, x, slot="Body"):
    bottom, top = fns
    wall_face(mb, bottom, top, ops, -x, x, slot)


def solid_style(style, piece, poly, fns, h, ops):
    """Cemento, Strada, Moderno: corpo pieno con la texture dello stile."""
    mb = _builder(piece, poly)
    _body(mb, piece, fns, ops, T)
    frame_openings(mb, style, ops, trim_x=0.06 if style != "Modern" else 0.04, sill=style != "Modern")
    if style == "Modern":
        for o in ops:
            if o.role == "window":
                # cornice profonda in alluminio attorno alla finestra, sporgente su entrambi i lati
                d, f = T + 0.16, 0.07
                mb.box(-d, d, o.y0 - f, o.y1 + f, o.z0 - f, o.z0, "Trim")
                mb.box(-d, d, o.y0 - f, o.y1 + f, o.z1, o.z1 + f, "Trim")
                mb.box(-d, d, o.y0 - f, o.y0, o.z0, o.z1, "Trim")
                mb.box(-d, d, o.y1, o.y1 + f, o.z0, o.z1, "Trim")
            else:
                # pensilina sopra la porta (solo sul lato +X)
                mb.box(T, T + 1.1, o.y0 - 0.5, o.y1 + 0.5, o.z1 + 0.15, o.z1 + 0.27, "Trim")
    return mb


def industrial_style(style, piece, poly, fns, h, ops):
    """Lamiera grecata incassata in un telaio d'acciaio lungo tutti i bordi (Industriale e Cyberpunk)."""
    mb = _builder(piece, poly)
    sheet = T - (0.05 if style == "Industrial" else 0.03)
    _body(mb, piece, fns, ops, sheet)
    frame_openings(mb, style, ops, trim_x=0.1, depth=T, f=0.14)
    centre = (sum(p[0] for p in poly) / len(poly), sum(p[1] for p in poly) / len(poly))
    beam = min(0.18 if style == "Industrial" else 0.12, h / 4)
    doors = [(o.y0, o.y1) for o in ops if o.z0 <= 0]
    for a, b in zip(poly, poly[1:] + poly[:1]):
        if doors and a[1] == 0.0 and b[1] == 0.0:
            # traversa in basso interrotta dalle porte
            for y0, y1 in _difference([(min(a[0], b[0]), max(a[0], b[0]))], doors):
                mb.box(-T, T, y0, y1, 0.0, beam, "Trim")
            continue
        # sui lati obliqui il profilo è alto beam in verticale (non largo beam di traverso): la sua faccia interna
        # starebbe sul piano del fondo del tetto appoggiato sul triangolo
        w = beam * abs(b[0] - a[0]) / math.dist(a, b) if (a[0] != b[0] and a[1] != b[1]) else beam
        mb.beam(a, b, w, -T, T, "Trim", centre)
    if style == "Cyberpunk":
        neon(mb, piece, poly, fns, h, ops)
    return mb


def neon(mb, piece, poly, fns, h, ops):
    """Neon del Cyberpunk: due linee orizzontali sporgenti su entrambi i lati e il contorno delle aperture."""
    bottom, top = fns
    t = 0.035
    rows = [0.4] if h <= 1.5 else [0.4, h - 0.45]
    if not _rect_like(piece):
        rows = [0.4]
    for z in rows:
        for y0, y1 in filled_y(poly, ops, z):
            y0, y1 = y0 + 0.2, y1 - 0.2
            if y1 - y0 > 0.3:
                for s in (1, -1):
                    mb.box(*sorted((s * T, s * (T + t))), y0, y1, z - 0.025, z + 0.025, "Glow")
    for o in ops:
        for s in (1, -1):
            x = sorted((s * T, s * (T + t)))
            if o.role == "window":
                mb.box(*x, o.y0, o.y1, o.z0 - 0.12, o.z0 - 0.07, "Glow")
            else:
                mb.box(*x, o.y0 - 0.1, o.y0 - 0.05, o.z0, o.z1, "Glow")
                mb.box(*x, o.y1 + 0.05, o.y1 + 0.1, o.z0, o.z1, "Glow")
                mb.box(*x, o.y0 - 0.1, o.y1 + 0.1, o.z1 + 0.05, o.z1 + 0.1, "Glow")


def futuristic_style(style, piece, poly, fns, h, ops):
    """Pannelli lisci, cornice smussata sporgente, linea di luce a 1 m e attorno alle aperture."""
    mb = _builder(piece, poly)
    _body(mb, piece, fns, ops, T)
    frame_openings(mb, style, ops, trim_x=0.05, depth=T + 0.03, f=0.12, sill=False)
    centre = (sum(p[0] for p in poly) / len(poly), sum(p[1] for p in poly) / len(poly))
    edge = min(0.14, h / 5)
    doors = [(o.y0, o.y1) for o in ops if o.z0 <= 0]
    for a, b in zip(poly, poly[1:] + poly[:1]):
        if doors and a[1] == 0.0 and b[1] == 0.0:
            for y0, y1 in _difference([(min(a[0], b[0]), max(a[0], b[0]))], doors):
                mb.box(-(T + 0.025), T + 0.025, y0, y1, 0.0, edge, "Trim")
            continue
        mb.beam(a, b, edge, -(T + 0.025), T + 0.025, "Trim", centre)
    t = 0.012
    z = 1.0 if h >= 2 else h / 2
    for y0, y1 in filled_y(poly, ops, z):
        y0, y1 = y0 + 0.25, y1 - 0.25
        if y1 - y0 > 0.3:
            for s in (1, -1):
                mb.box(*sorted((s * T, s * (T + t))), y0, y1, z - 0.02, z + 0.02, "Glow")
    for o in ops:
        for s in (1, -1):
            x = sorted((s * (T + 0.03), s * (T + 0.03 + t)))
            if o.role == "window":
                mb.box(*x, o.y0 - 0.05, o.y1 + 0.05, o.z1 + 0.05, o.z1 + 0.09, "Glow")
            else:
                mb.box(*x, o.y0 - 0.06, o.y1 + 0.06, o.z1 + 0.04, o.z1 + 0.08, "Glow")
    return mb


def glass_style(style, piece, poly, fns, h, ops):
    """Facciata continua: telaio perimetrale, montanti ogni 2 m, traversi a 1 m e ogni 4 m, vetro."""
    mb = _builder(piece, poly)
    centre = (sum(p[0] for p in poly) / len(poly), sum(p[1] for p in poly) / len(poly))
    fx, mx = 0.13, 0.1
    bottom, top = fns
    window = piece.get("window")
    doors = [o for o in ops if o.role != "window"]
    if window:
        mb.box(-0.06, 0.06, -W, W, 0.0, 1.0, "Trim")                     # pannello opaco sotto la finestra
        wall_face(mb, lambda y: 1.0, top, [], -0.01, 0.01, "Glass")
    else:
        wall_face(mb, bottom, top, doors, -0.01, 0.01, "Glass")
    edge = min(0.1, h / 6)
    for a, b in zip(poly, poly[1:] + poly[:1]):
        if doors and a[1] == 0.0 and b[1] == 0.0:
            for y0, y1 in _difference([(min(a[0], b[0]), max(a[0], b[0]))], [(o.y0, o.y1) for o in doors]):
                mb.box(-fx, fx, y0, y1, 0.0, edge, "Body")
            continue
        # lato obliquo dei triangoli: alto 12 cm in verticale (largo 10,7 di traverso). Largo 10 cm di traverso la
        # faccia interna stava a 1-2 mm dal fondo di un tetto da 4 m spostato di 10 cm in alto o in basso
        w = 0.12 * abs(b[0] - a[0]) / math.dist(a, b) if (a[0] != b[0] and a[1] != b[1]) else edge
        mb.beam(a, b, w, -fx, fx, "Body", centre)
    for y in (-2.0, 0.0, 2.0):
        for z0, z1 in filled_z(bottom, top, doors, y):
            if z1 - z0 > 0.2:
                mb.box(-mx, mx, y - 0.035, y + 0.035, z0, z1, "Body")
    rows = [1.0] if window or h >= 4.0 else []
    rows += [4.0, 5.0] if h >= 8.0 else []
    for z in rows:
        for y0, y1 in filled_y(poly, doors, z):
            if y1 - y0 > 0.2:
                mb.box(-mx, mx, y0, y1, z - 0.035, z + 0.035, "Body")
    for o in doors:
        door_lining(mb, o, depth=fx, f=0.1, slot="Body")
    return mb


def roman_style(style, piece, poly, fns, h, ops):
    """Muro in travertino o mattoni, zoccolo e cornice in travertino, lesene alle estremità, archi in conci."""
    mb = _builder(piece, poly)
    _body(mb, piece, fns, ops, T)
    for o in ops:
        if o.role == "window":
            glazing(mb, o, trim_x=0.05, sill=True, f=0.06)
            arch_ring(mb, o, 0.18, -(T + 0.04), T + 0.04, "Trim")
        else:
            door_lining(mb, o, depth=T + 0.04, f=0.16)
    rect = _rect_like(piece)
    if h >= 2 or not rect:
        for y0, y1 in base_spans(poly, ops):
            mb.box(-(T + 0.07), T + 0.07, y0, y1, 0.0, 0.35, "Trim")           # zoccolo
    if rect and h >= 4:
        mb.box(-(T + 0.12), T + 0.12, -W, W, h - 0.28, h, "Trim")             # cornice
        mb.box(-(T + 0.06), T + 0.06, -W, W, h - 0.4, h - 0.28, "Trim")
        for y0, y1 in ((-W, -W + 0.35), (W - 0.35, W)):                      # lesene
            mb.box(-(T + 0.06), T + 0.06, y0, y1, 0.35, h - 0.4, "Trim")
    elif rect:
        mb.box(-(T + 0.05), T + 0.05, -W, W, h - 0.12, h, "Trim")
    else:
        centre = (sum(p[0] for p in poly) / len(poly), sum(p[1] for p in poly) / len(poly))
        for a, b in zip(poly, poly[1:] + poly[:1]):
            if a[1] != b[1]:
                mb.beam(a, b, 0.22, -(T + 0.08), T + 0.08, "Trim", centre)
    return mb


def fluted_profile(radius, yend, flutes=10, depth=0.035):
    """Mezza colonna scanalata tagliata sul piano y = yend (verso l'interno della parete)."""
    side = -1 if yend > 0 else 1
    pts = []
    n = flutes * 6
    for i in range(n + 1):
        phi = math.pi * i / n                       # da 0 a pi: x da +r a -r passando per l'interno
        r = radius - depth * 0.5 * (1 - math.cos(2 * math.pi * flutes * i / n))
        pts.append((r * math.cos(phi), yend + side * r * math.sin(phi)))
    return pts


def greek_style(style, piece, poly, fns, h, ops):
    """Marmo a filari, stilobate, semicolonne scanalate alle estremità, trabeazione con triglifi."""
    mb = _builder(piece, poly)
    _body(mb, piece, fns, ops, T)
    for o in ops:
        if o.role == "window":
            glazing(mb, o, trim_x=0.05, sill=False, f=0.06)
            f = 0.18
            mb.box(-(T + 0.05), T + 0.05, o.y0 - f, o.y1 + f, o.z1, o.z1 + f, "Trim")      # architrave
            mb.box(-(T + 0.05), T + 0.05, o.y0 - f, o.y0, o.z0 - 0.08, o.z1, "Trim")
            mb.box(-(T + 0.05), T + 0.05, o.y1, o.y1 + f, o.z0 - 0.08, o.z1, "Trim")
            mb.box(-(T + 0.08), T + 0.08, o.y0 - f - 0.05, o.y1 + f + 0.05, o.z0 - 0.12, o.z0, "Trim")
        else:
            door_lining(mb, o, depth=T + 0.05, f=0.2)
            mb.box(-(T + 0.1), T + 0.1, o.y0 - 0.3, o.y1 + 0.3, o.z1, o.z1 + 0.22, "Trim")
    rect = _rect_like(piece)
    step = 0.3 if h >= 2 else 0.15
    for y0, y1 in base_spans(poly, ops):
        mb.box(-(T + 0.14), T + 0.14, y0, y1, 0.0, step, "Trim")                # stilobate
    if rect and h >= 4:
        ent = 0.9
        mb.box(-(T + 0.1), T + 0.1, -W, W, h - ent, h - 0.52, "Trim")         # architrave
        mb.box(-(T + 0.06), T + 0.06, -W, W, h - 0.52, h - 0.18, "Trim")      # fregio
        for k in range(8):                                                   # triglifi ogni metro
            yc = -W + 0.5 + k
            mb.box(-(T + 0.1), T + 0.1, yc - 0.13, yc + 0.13, h - 0.52, h - 0.18, "Trim")
        mb.box(-(T + 0.2), T + 0.2, -W, W, h - 0.18, h, "Trim")               # cornice
        for yend in (-W, W):
            col = fluted_profile(0.52, yend)
            mb.column(col, (0.0, yend), step, h - ent - 0.22, "Trim", cut_normal=(0, 1 if yend > 0 else -1))
            s = 1 if yend > 0 else -1
            y0, y1 = sorted((yend, yend - s * 0.6))
            mb.box(-0.6, 0.6, y0, y1, h - ent - 0.22, h - ent - 0.1, "Trim")     # echino
            mb.box(-0.66, 0.66, y0, y1, h - ent - 0.1, h - ent, "Trim")          # abaco
            y0, y1 = sorted((yend, yend - s * 0.58))
            mb.box(-0.58, 0.58, y0, y1, step, step + 0.12, "Trim")               # base
    elif rect:
        mb.box(-(T + 0.08), T + 0.08, -W, W, h - 0.12, h, "Trim")
    else:
        centre = (sum(p[0] for p in poly) / len(poly), sum(p[1] for p in poly) / len(poly))
        for a, b in zip(poly, poly[1:] + poly[:1]):
            if a[1] != b[1]:
                mb.beam(a, b, 0.3, -(T + 0.12), T + 0.12, "Trim", centre)
    return mb


BUILDERS = {
    "Concrete": solid_style, "Road": solid_style, "Modern": solid_style,
    "Industrial": industrial_style, "Cyberpunk": industrial_style,
    "Glass": glass_style, "Futuristic": futuristic_style,
    "Roman": roman_style, "Greek": greek_style,
}


def style_piece(style, piece, shape, h, rise=1):
    ops = piece_openings(style, piece)
    poly = outline(shape, h, rise)
    fns = outline_fns(shape, h, rise)
    return BUILDERS[style](style, dict(piece, shape=shape), poly, fns, h, ops)


def post(style, h):
    mb = MeshBuilder()
    if style == "Greek":
        prof = []
        for i in range(80):
            a = 2 * math.pi * i / 80
            r = 0.42 - 0.03 * (0.5 - 0.5 * math.cos(20 * a))
            prof.append((-0.25 + r * math.cos(a), -0.25 + r * math.sin(a)))
        mb.column(prof, (-0.25, -0.25), 0.15, h - 0.3, "Trim")
        mb.box(-0.8, 0.3, -0.8, 0.3, 0.0, 0.15, "Trim")
        mb.box(-0.8, 0.3, -0.8, 0.3, h - 0.3, h, "Trim")
        return mb
    slot = "Trim" if style in ("Industrial", "Cyberpunk", "Roman", "Futuristic", "Modern") else "Body"
    mb.box(-0.55, 0.05, -0.55, 0.05, 0.0, h, slot)
    if style == "Industrial":
        mb.box(-0.6, 0.1, -0.6, 0.1, 0.0, 0.2, "Trim")
    if style == "Roman":
        mb.box(-0.62, 0.12, -0.62, 0.12, 0.0, 0.35, "Trim")
        mb.box(-0.65, 0.15, -0.65, 0.15, h - 0.3, h, "Trim")
    if style in ("Cyberpunk", "Futuristic"):
        mb.box(0.05, 0.08, -0.3, -0.2, 0.3, h - 0.3, "Glow")
        mb.box(-0.3, -0.2, 0.05, 0.08, 0.3, h - 0.3, "Glow")
    return mb


# Sporgenza massima di profili, luci e cornici dal corpo dei blocchi: il corpo rientra di tanto e tutto il
# blocco resta negli 8 x 8 m della fondazione (due blocchi affiancati si toccano senza compenetrarsi).
BLOCK_MARGIN = {"Industrial": 0.03, "Glass": 0.05, "Cyberpunk": 0.05, "Futuristic": 0.05, "Roman": 0.14, "Greek": 0.2}


def block(style, h):
    """Blocco pieno 8 x 8 x h con la texture dello stile; profili, modanature o vetri secondo lo stile."""
    mb = MeshBuilder()
    B = W - BLOCK_MARGIN.get(style, 0.0)
    if style == "Glass":
        mb.box(-B + 0.02, B - 0.02, -B + 0.02, B - 0.02, 0.0, h, "Glass")
    else:
        mb.box(-B, B, -B, B, 0.0, h, "Body")
    e = 0.16
    edges = style in ("Industrial", "Cyberpunk", "Futuristic", "Glass")
    if edges:
        slot = "Body" if style == "Glass" else "Trim"
        o = 0.03
        for x in (-B - o, B - e + o):
            for y in (-B - o, B - e + o):
                mb.box(x, x + e, y, y + e, 0.0, h, slot)
        for z in (0.0, h - e):
            for y in (-B - o, B - e + o):
                mb.box(-B - o, B + o, y, y + e, z, z + e, slot)
            for x in (-B - o, B - e + o):
                mb.box(x, x + e, -B - o, B + o, z, z + e, slot)
        if style == "Glass":
            for k in (-2.0, 0.0, 2.0):
                for s in (-1, 1):
                    mb.box(s * B - 0.05, s * B + 0.05, k - 0.035, k + 0.035, 0.0, h, "Body")
                    mb.box(k - 0.035, k + 0.035, s * B - 0.05, s * B + 0.05, 0.0, h, "Body")
    if style in ("Cyberpunk", "Futuristic"):
        z = 0.4 if style == "Cyberpunk" else 1.0
        d = B + 0.03
        for s in (-1, 1):
            mb.box(s * d - 0.02, s * d + 0.02, -B + 0.3, B - 0.3, z - 0.025, z + 0.025, "Glow")
            mb.box(-B + 0.3, B - 0.3, s * d - 0.02, s * d + 0.02, z - 0.025, z + 0.025, "Glow")
    if style in ("Roman", "Greek"):
        p = 0.1 if style == "Roman" else 0.16
        mb.box(-B - p, B + p, -B - p, B + p, 0.0, 0.35, "Trim")
        mb.box(-B - p - 0.04, B + p + 0.04, -B - p - 0.04, B + p + 0.04, h - 0.3, h, "Trim")
    return mb


def shear(piece):
    """Parete inclinata: la lastra costruita dritta (alta quanto il lato inclinato) si piega in avanti tenendo
    orizzontali le quote: x' = x + z sin(a), z' = z cos(a). La base resta a 0 e la cima a h (niente spigoli
    sotto il pavimento o sopra i 4 m come con la rotazione), e la lunghezza lungo il pendio non cambia (UV giuste)."""
    h, depth = piece["h"], piece["depth"]
    slant = math.hypot(h, depth)
    s, c = depth / slant, h / slant
    return Matrix(((1.0, 0.0, s, 0.0), (0.0, 1.0, 0.0, 0.0), (0.0, 0.0, c, 0.0), (0.0, 0.0, 0.0, 1.0)))


def build(style, piece_id):
    piece = PIECE[piece_id]
    h, shape = piece["h"], piece["shape"]
    if shape == "block":
        return block(style, h)
    if shape == "post":
        return post(style, h)
    if shape == "angular":
        depth = piece["depth"]
        slant = math.hypot(h, depth)
        mb = style_piece(style, piece, "rect", slant)
        return mb.transform(shear(piece))
    if shape == "corner":
        # due triangoli sui bordi +Y e +X della fondazione, punto più alto nell'angolo (+X, +Y)
        a = style_piece(style, piece, "tris", h, rise=-1)
        b = style_piece(style, piece, "tris", h, rise=1)
        mb = MeshBuilder()
        mb.extend(a, Matrix.Translation((0, W - T, 0)) @ Matrix.Rotation(math.radians(90), 4, "Z"))
        mb.extend(b, Matrix.Translation((W - T, 0, 0)))
        return mb
    return style_piece(style, piece, shape, h)


# ---------------------------------------------------------------- materiali e oggetti di Blender

def _image(name, non_color=False):
    img = bpy.data.images.load(str(ART / name), check_existing=True)
    if non_color:
        img.colorspace_settings.name = "Non-Color"
    return img


def srgb(c):
    return tuple(x / 12.92 if x <= 0.04045 else ((x + 0.055) / 1.055) ** 2.4 for x in c)


_MATS = {}


def materials(style, tone):
    key = (style, tone)
    if key in _MATS:
        return _MATS[key]
    s = STYLES[style]
    name = f"{style}{tone}"
    body = bpy.data.materials.new(f"M_{PREFIX}_{name}_Body")
    body.use_nodes = True
    nt = body.node_tree
    bsdf = nt.nodes["Principled BSDF"]
    uv = nt.nodes.new("ShaderNodeUVMap")
    uv.uv_map = "UVMap"
    bc = nt.nodes.new("ShaderNodeTexImage")
    bc.image = _image(f"T_{PREFIX}_{name}_BC.png")
    nt.links.new(uv.outputs["UV"], bc.inputs["Vector"])
    nt.links.new(bc.outputs["Color"], bsdf.inputs["Base Color"])
    nm_tex = nt.nodes.new("ShaderNodeTexImage")
    nm_tex.image = _image(f"T_{PREFIX}_{name}_N.png", non_color=True)
    nt.links.new(uv.outputs["UV"], nm_tex.inputs["Vector"])
    nm = nt.nodes.new("ShaderNodeNormalMap")
    nt.links.new(nm_tex.outputs["Color"], nm.inputs["Color"])
    nt.links.new(nm.outputs["Normal"], bsdf.inputs["Normal"])
    bsdf.inputs["Roughness"].default_value = s["rough"]
    bsdf.inputs["Metallic"].default_value = s["metal"]

    trim = bpy.data.materials.new(f"M_{PREFIX}_{name}_Trim")
    trim.use_nodes = True
    tb = trim.node_tree.nodes["Principled BSDF"]
    tb.inputs["Base Color"].default_value = srgb(s["trim"][tone]) + (1.0,)
    tb.inputs["Roughness"].default_value = s["trim_rough"]
    tb.inputs["Metallic"].default_value = s["trim_metal"]

    glass = bpy.data.materials.new(f"M_{PREFIX}_Glass{tone}")
    glass.use_nodes = True
    gb = glass.node_tree.nodes["Principled BSDF"]
    gb.inputs["Base Color"].default_value = srgb(GLASS_TINT[tone]) + (1.0,)
    gb.inputs["Roughness"].default_value = 0.03
    gb.inputs["Transmission Weight"].default_value = 1.0
    gb.inputs["IOR"].default_value = 1.45

    glow = bpy.data.materials.new(f"M_{PREFIX}_{name}_Glow")
    glow.use_nodes = True
    lb = glow.node_tree.nodes["Principled BSDF"]
    color = srgb(s.get("glow", {}).get(tone, (1.0, 1.0, 1.0))) + (1.0,)
    lb.inputs["Base Color"].default_value = color
    lb.inputs["Emission Color"].default_value = color
    lb.inputs["Emission Strength"].default_value = 12.0
    _MATS[key] = {"Body": body, "Trim": trim, "Glass": glass, "Glow": glow}
    return _MATS[key]


def to_object(mb, name, mats):
    mb = remove_covered(mb)
    used = [s for s in SLOTS if s in mb.slots]
    me = bpy.data.meshes.new(name)
    me.from_pydata([tuple(v) for v in mb.verts], [], mb.faces)
    me.update()
    for s in used:
        me.materials.append(mats[s])
    index = {s: i for i, s in enumerate(used)}
    uv_layer = me.uv_layers.new(name="UVMap")
    for poly, slot, uv in zip(me.polygons, mb.slots, mb.uvs):
        poly.material_index = index[slot]
        for li, co in zip(poly.loop_indices, uv):
            uv_layer.data[li].uv = co
    obj = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(obj)
    return obj


def piece_object(style, tone, piece_id, name=None):
    mb = build(style, piece_id)
    return to_object(mb, name or f"SM_{PREFIX}_{style}{tone}_{piece_id}", materials(style, tone))
