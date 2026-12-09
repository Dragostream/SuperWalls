"""Porte di Super Walls (Blender 5.2): pareti 8 x 4 m con una porta che si apre e si chiude.

Famiglia "Porte": le 5 porte scelte dall'utente (blindata, scorrevole in vetro, serranda, sci-fi diagonale,
caveau), ognuna chiara e scura. Famiglia "SciFi": 10 varianti della porta sci-fi (SciFi01..SciFi10).
Gli id sono le chiavi di ENTRIES; build(id) costruisce la porta.

Ogni porta è una parte fissa (parete con l'apertura, telaio, guide, cassonetti...) più le parti mobili (ante,
volantini, maniglie) con il loro movimento: motion(t) -> Matrix nel sistema della parete, t da 0 (chiusa) a 1
(aperta). Le parti mobili sono modellate nella posizione chiusa.

In gioco (da fare dopo l'approvazione): Blueprint figlia di AFGBuildableDoor, che dà già l'apertura automatica
quando ci si avvicina, il blocco aperta/chiusa e il multiplayer; le parti mobili sono componenti mossi da una
timeline negli eventi OnBeginOpening / OnBeginClosing con gli stessi movimenti di questo file.

Convenzioni come le pareti: X = spessore (+X = lato esterno, dove si aprono le ante a battente), Y = larghezza,
Z = altezza, origine al centro della base. La parete usa la texture di una delle 18 finiture già approvate (stessa tinta della porta).
"""
import math

import bpy
from mathutils import Matrix, Vector

import superwalls_mesh as sw
from superwalls_mesh import MeshBuilder, Opening, T, W, arch_ring, wall_face

H = 4.0
SLOTS = ("Body", "Frame", "Leaf", "Metal", "Wood", "Glass", "Glow", "Dark", "Accent")


# ---------------------------------------------------------------- movimenti

def ease(t, a=0.0, b=1.0):
    x = min(1.0, max(0.0, (t - a) / (b - a)))
    return x * x * (3 - 2 * x)


# Un movimento è una lista di passi; ognuno agisce tra a e b (porzione di t) con l'andamento ease. Matrice:
# M(t) = S0(t) @ S1(t) @ ... (il primo passo è il più esterno). Gli stessi dati vanno in Unreal (export_unreal.py).

def slide(dx=0.0, dy=0.0, dz=0.0, a=0.0, b=1.0):
    """Spostamento (m) alla fine del passo."""
    return {"kind": "move", "vec": (dx, dy, dz), "a": a, "b": b}


def turn_z(px, py, deg, a=0.0, b=1.0):
    """Rotazione (gradi alla fine) attorno all'asse verticale per (px, py)."""
    return {"kind": "rotate", "axis": (0.0, 0.0, 1.0), "pivot": (px, py, 0.0), "deg": deg, "a": a, "b": b}


def turn_x(py, pz, deg, a=0.0, b=1.0):
    """Rotazione (gradi alla fine) attorno all'asse X (perpendicolare alla parete) per (py, pz)."""
    return {"kind": "rotate", "axis": (1.0, 0.0, 0.0), "pivot": (0.0, py, pz), "deg": deg, "a": a, "b": b}


def stretch(sx=0.0, sy=0.0, sz=0.0, pivot=(0.0, 0.0, 0.0), a=0.0, b=1.0):
    """Scala 1 + s alla fine del passo, attorno a pivot."""
    return {"kind": "scale", "vec": (sx, sy, sz), "pivot": pivot, "a": a, "b": b}


def step_matrix(step, t):
    e = ease(t, step["a"], step["b"])
    if step["kind"] == "move":
        return Matrix.Translation(Vector(step["vec"]) * e)
    pivot = Vector(step["pivot"])
    if step["kind"] == "rotate":
        core = Matrix.Rotation(math.radians(step["deg"]) * e, 4, Vector(step["axis"]))
    else:
        sx, sy, sz = (1.0 + v * e for v in step["vec"])
        core = Matrix.Diagonal((sx, sy, sz, 1.0))
    return Matrix.Translation(pivot) @ core @ Matrix.Translation(-pivot)


def motion_matrix(steps, t):
    m = Matrix.Identity(4)
    for step in steps:
        m = m @ step_matrix(step, t)
    return m


# ---------------------------------------------------------------- pezzi di geometria

def wall(mb, ops):
    wall_face(mb, lambda y: 0.0, lambda y: H, ops, -T, T, "Body")


def casing(mb, o, w, proud, slot, faces=(1, -1)):
    """Cornice attorno a un'apertura rettangolare, sporgente dalle facce della parete."""
    for s in faces:
        x0, x1 = sorted((s * T, s * (T + proud)))
        mb.box(x0, x1, o.y0 - w, o.y0, o.z0, o.z1 + w, slot)
        mb.box(x0, x1, o.y1, o.y1 + w, o.z0, o.z1 + w, slot)
        mb.box(x0, x1, o.y0, o.y1, o.z1, o.z1 + w, slot)


def lining(mb, o, f, slot, x0=-T, x1=T, head=True):
    """Rivestimento dello spessore del muro nell'apertura (stipiti e architrave)."""
    mb.box(x0, x1, o.y0, o.y0 + f, o.z0, o.z1, slot)
    mb.box(x0, x1, o.y1 - f, o.y1, o.z0, o.z1, slot)
    if head:
        mb.box(x0, x1, o.y0, o.y1, o.z1 - f, o.z1, slot)


def on_face(mb, s, xa, xb, depth, y0, y1, z0, z1, slot, gap=0.0):
    """Scatola appoggiata alla faccia +X (s = 1) o -X (s = -1) di un'anta spessa da xa a xb."""
    if s > 0:
        mb.box(xb + gap, xb + gap + depth, y0, y1, z0, z1, slot)
    else:
        mb.box(xa - gap - depth, xa - gap, y0, y1, z0, z1, slot)


def circle(yc, zc, r, n=32, a0=0.0):
    return [(yc + r * math.cos(a0 + 2 * math.pi * i / n), zc + r * math.sin(a0 + 2 * math.pi * i / n)) for i in range(n)]


def disc(mb, yc, zc, r, x0, x1, slot, n=24):
    """Cilindro con l'asse lungo X (bulloni, mozzi, ruote)."""
    mb.prism(circle(yc, zc, r, n), x0, x1, slot)


def cyl_z(mb, cx, cy, r, z0, z1, slot, n=16):
    """Cilindro verticale (cardini)."""
    prof = [(cx + r * math.cos(2 * math.pi * i / n), cy + r * math.sin(2 * math.pi * i / n)) for i in range(n)]
    mb.column(prof, (cx, cy), z0, z1, slot)


def rod(mb, a, b, w, x0, x1, slot):
    """Barra di larghezza w centrata sul segmento a-b del piano YZ."""
    a, b = Vector(a), Vector(b)
    d = (b - a).normalized()
    n = Vector((-d.y, d.x)) * (w / 2)
    mb.prism([tuple(a - n), tuple(b - n), tuple(b + n), tuple(a + n)], x0, x1, slot)


def ring(mb, yc, zc, r_in0, r_in1, r_out, x0, x1, slot, n=48, zmin=None):
    """Anello con l'asse lungo X; raggio interno r_in0 sulla faccia x0 e r_in1 sulla faccia x1 (anche svasato).
    Con zmin la parte sotto quella quota viene appiattita (anello appoggiato al pavimento)."""
    def P(r, a):
        y, z = yc + r * math.cos(a), zc + r * math.sin(a)
        return y, (max(z, zmin) if zmin is not None else z)

    for i in range(n):
        a0, a1 = 2 * math.pi * i / n, 2 * math.pi * (i + 1) / n
        am = (a0 + a1) / 2
        q = [P(r_in1, a0), P(r_out, a0), P(r_out, a1), P(r_in1, a1)]
        mb.face([(x1, y, z) for y, z in q], slot, (1, 0, 0))
        q = [P(r_in0, a0), P(r_out, a0), P(r_out, a1), P(r_in0, a1)]
        mb.face([(x0, y, z) for y, z in q], slot, (-1, 0, 0))
        (ya0, za0), (ya1, za1) = P(r_in0, a0), P(r_in0, a1)
        (yb0, zb0), (yb1, zb1) = P(r_in1, a0), P(r_in1, a1)
        mb.face([(x0, ya0, za0), (x0, ya1, za1), (x1, yb1, zb1), (x1, yb0, zb0)], slot,
                (0, -math.cos(am), -math.sin(am)))
        (yo0, zo0), (yo1, zo1) = P(r_out, a0), P(r_out, a1)
        mb.face([(x0, yo0, zo0), (x0, yo1, zo1), (x1, yo1, zo1), (x1, yo0, zo0)], slot,
                (0, math.cos(am), math.sin(am)))


def frustum(mb, yc, zc, r0, r1, x0, x1, slot, n=48):
    """Tronco di cono con l'asse lungo X: raggio r0 su x0 e r1 su x1 (la porta del caveau)."""
    c0, c1 = circle(yc, zc, r0, n), circle(yc, zc, r1, n)
    mb.face([(x0, y, z) for y, z in c0], slot, (-1, 0, 0))
    mb.face([(x1, y, z) for y, z in c1], slot, (1, 0, 0))
    for i in range(n):
        j = (i + 1) % n
        am = 2 * math.pi * (i + 0.5) / n
        mb.face([(x0, *c0[i]), (x0, *c0[j]), (x1, *c1[j]), (x1, *c1[i])], slot, (0, math.cos(am), math.sin(am)))


def chamfer_rect(y0, y1, z0, z1, c):
    return [(y0 + c, z0), (y1 - c, z0), (y1, z0 + c), (y1, z1 - c), (y1 - c, z1), (y0 + c, z1), (y0, z1 - c),
            (y0, z0 + c)]


def offset_poly(poly, d):
    """Poligono convesso spostato verso l'esterno di d (verso l'interno se d < 0), con gli spigoli a quartabuono."""
    n = len(poly)
    cy = sum(p[0] for p in poly) / n
    cz = sum(p[1] for p in poly) / n
    normals = []
    for i in range(n):
        a, b = Vector(poly[i]), Vector(poly[(i + 1) % n])
        e = (b - a).normalized()
        nrm = Vector((e.y, -e.x))
        if nrm.dot((a + b) / 2 - Vector((cy, cz))) < 0:
            nrm = -nrm
        normals.append(nrm)
    out = []
    for i in range(n):
        n1, n2 = normals[i - 1], normals[i]
        m = (n1 + n2) / (1 + n1.dot(n2))
        out.append(tuple(Vector(poly[i]) + m * d))
    return out


def clip_poly(poly, axis, value, keep_above=True):
    """Parte di un poligono convesso da un lato della retta coordinata[axis] = value (0 = Y, 1 = Z)."""
    def inside(p):
        return p[axis] >= value - 1e-9 if keep_above else p[axis] <= value + 1e-9

    out = []
    for i in range(len(poly)):
        a, b = poly[i], poly[(i + 1) % len(poly)]
        if inside(a):
            out.append(tuple(a))
        if inside(a) != inside(b):
            t = (value - a[axis]) / (b[axis] - a[axis])
            out.append((a[0] + t * (b[0] - a[0]), a[1] + t * (b[1] - a[1])))
    clean = []
    for q in out:
        if not clean or math.dist(q, clean[-1]) > 1e-6:
            clean.append(q)
    if len(clean) > 1 and math.dist(clean[0], clean[-1]) <= 1e-6:
        clean.pop()
    return clean


def area(poly):
    return 0.5 * abs(sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(poly, poly[1:] + poly[:1])))


def clip_seg(a, b, zmin):
    """Parte del segmento a-b sopra la quota zmin, o None."""
    if a[1] < zmin and b[1] < zmin:
        return None
    if a[1] >= zmin and b[1] >= zmin:
        return a, b
    t = (zmin - a[1]) / (b[1] - a[1])
    q = (a[0] + t * (b[0] - a[0]), zmin)
    return (q, b) if a[1] < zmin else (a, q)


def poly_frame(mb, poly, w, x0, x1, slot, zmin=None):
    """Telaio largo w attorno a un poligono convesso (trapezi a quartabuono, senza buchi negli spigoli).
    Con zmin il telaio viene tagliato a quella quota (niente telaio sotto il pavimento)."""
    outer = offset_poly(poly, w)
    n = len(poly)
    for i in range(n):
        j = (i + 1) % n
        q = [poly[i], poly[j], outer[j], outer[i]]
        if zmin is not None:
            q = clip_poly(q, 1, zmin)
        if len(q) >= 3 and area(q) > 1e-5:
            mb.prism(q, x0, x1, slot)


# ---------------------------------------------------------------- porte

class Door:
    def __init__(self, did, it, mats, how, family="Porte"):
        self.id, self.it, self.mats, self.how, self.family = did, it, mats, how, family
        self.static = MeshBuilder()
        self.parts = []          # (nome, MeshBuilder, passi del movimento)
        self.opening = None      # vano da tenere libero quando è aperta (Opening, per il blocco in gioco)

    def part(self, name, steps):
        """Parte mobile modellata da chiusa; steps = lista di passi (slide, turn_z, turn_x, stretch)."""
        mb = MeshBuilder()
        self.parts.append((name, mb, list(steps)))
        return mb


TONE_IT = {"Light": "chiara", "Dark": "scura"}


def pick(tone, light, dark):
    return light if tone == "Light" else dark


# ---------------------------------------------------------------- le 5 porte scelte dall'utente, chiare e scure

def security(tone):
    d = Door(f"Security{tone}", f"Porta blindata {TONE_IT[tone]}",
             {"Body": ("finish", "Concrete", tone),
              "Frame": ("paint", pick(tone, (0.55, 0.57, 0.60), (0.14, 0.15, 0.16)), 0.45, 0.7),
              "Leaf": ("paint", pick(tone, (0.66, 0.71, 0.75), (0.22, 0.29, 0.35)), 0.45, 0.6),
              "Metal": ("paint", pick(tone, (0.18, 0.19, 0.2), (0.62, 0.63, 0.65)), 0.3, 1.0),
              "Glass": ("glass", tone), "Dark": ("paint", (0.02, 0.02, 0.02), 0.6, 0.0),
              "Glow": ("glow", (0.15, 1.0, 0.35))},
             "anta d'acciaio a battente, finestrella, maniglia a leva, tastierino")
    o = Opening(-0.8, 0.8, 0.0, 2.7)
    mb = d.static
    wall(mb, [o])
    lining(mb, o, 0.06, "Frame", -T - 0.02, T + 0.02)
    casing(mb, o, 0.12, 0.06, "Frame")
    mb.box(-T, T, o.y0 + 0.06, o.y1 - 0.06, 0.0, 0.012, "Metal")
    mb.box(T, T + 0.05, 1.15, 1.35, 1.2, 1.55, "Dark")
    mb.box(T + 0.05, T + 0.056, 1.19, 1.31, 1.42, 1.5, "Glow")
    for k in range(3):
        for j in range(3):
            mb.box(T + 0.05, T + 0.058, 1.19 + 0.04 * j, 1.22 + 0.04 * j, 1.24 + 0.05 * k, 1.28 + 0.05 * k, "Metal")
    xa, xb = 0.05, 0.17
    yh = -0.735
    for z0 in (0.3, 1.25, 2.2):
        cyl_z(mb, xb, yh - 0.01, 0.032, z0, z0 + 0.22, "Metal")
    lf = d.part("anta", [turn_z(xb, yh - 0.01, -95.0)])
    vis = Opening(-0.14, 0.14, 1.4, 2.3)
    wall_face(lf, lambda y: 0.01, lambda y: 2.635, [vis], xa, xb, "Leaf", y_range=(yh, -yh))
    lf.box(0.105, 0.115, vis.y0, vis.y1, vis.z0, vis.z1, "Glass")
    for s in (1, -1):
        f = 0.04
        on_face(lf, s, xa, xb, 0.015, vis.y0 - f, vis.y1 + f, vis.z0 - f, vis.z0, "Metal")
        on_face(lf, s, xa, xb, 0.015, vis.y0 - f, vis.y1 + f, vis.z1, vis.z1 + f, "Metal")
        on_face(lf, s, xa, xb, 0.015, vis.y0 - f, vis.y0, vis.z0, vis.z1, "Metal")
        on_face(lf, s, xa, xb, 0.015, vis.y1, vis.y1 + f, vis.z0, vis.z1, "Metal")
        for z0, z1 in ((0.32, 0.42), (0.92, 1.0), (2.42, 2.5)):
            on_face(lf, s, xa, xb, 0.012, -0.66, 0.66, z0, z1, "Leaf")
        on_face(lf, s, xa, xb, 0.012, 0.5, 0.6, 1.02, 1.3, "Metal")
        on_face(lf, s, xa, xb, 0.03, 0.53, 0.58, 1.12, 1.19, "Metal", gap=0.012)
        on_face(lf, s, xa, xb, 0.022, 0.3, 0.58, 1.135, 1.175, "Metal", gap=0.042)
    return d


def glass_sliding(tone):
    d = Door(f"GlassSliding{tone}", f"Porta scorrevole automatica {TONE_IT[tone]}",
             {"Body": ("finish", "Futuristic", tone),
              "Frame": ("paint", pick(tone, (0.78, 0.80, 0.82), (0.05, 0.05, 0.055)), pick(tone, 0.3, 0.35), 0.9),
              "Glass": ("glass", tone), "Glow": ("glow", pick(tone, (0.6, 0.85, 1.0), (1.0, 0.5, 0.12))),
              "Dark": ("paint", (0.05, 0.05, 0.06), 0.5, 0.3)},
             "due ante di vetro che scorrono dentro il muro")
    o = Opening(-1.5, 1.5, 0.0, 2.8)
    mb = d.static
    wall(mb, [o])
    lining(mb, o, 0.04, "Frame")
    casing(mb, o, 0.08, 0.03, "Frame")
    mb.box(T, T + 0.18, -1.75, 1.75, 2.88, 3.22, "Frame")
    mb.box(T + 0.1, T + 0.17, -1.6, 1.6, 2.86, 2.88, "Glow")
    mb.box(T + 0.02, T + 0.08, -0.1, 0.1, 2.82, 2.88, "Dark")
    mb.box(-0.05, 0.05, o.y0, o.y1, 0.0, 0.01, "Dark")
    for side in (-1, 1):
        lf = d.part(f"anta{'S' if side < 0 else 'D'}", [slide(dy=side * 1.45)])
        y0, y1 = sorted((side * 1.52, 0.0))
        r = 0.06
        lf.box(-0.025, 0.025, y0, y0 + r, 0.015, 2.75, "Frame")
        lf.box(-0.025, 0.025, y1 - r, y1, 0.015, 2.75, "Frame")
        lf.box(-0.025, 0.025, y0 + r, y1 - r, 0.015, 0.12, "Frame")
        lf.box(-0.025, 0.025, y0 + r, y1 - r, 2.68, 2.75, "Frame")
        lf.box(-0.008, 0.008, y0 + r, y1 - r, 0.12, 2.68, "Glass")
        for s in (1, -1):
            x0, x1 = sorted((s * 0.008, s * 0.010))
            lf.box(x0, x1, y0 + r, y1 - r, 1.0, 1.06, "Dark")
    return d


def shutter(tone):
    d = Door(f"Shutter{tone}", f"Serranda avvolgibile {TONE_IT[tone]}",
             {"Body": ("finish", "Industrial", tone),
              "Frame": ("paint", pick(tone, (0.36, 0.38, 0.41), (0.07, 0.07, 0.08)), 0.4, 0.7),
              "Leaf": ("paint", pick(tone, (0.62, 0.64, 0.66), (0.27, 0.28, 0.30)), 0.35, 0.9),
              "Metal": ("paint", pick(tone, (0.5, 0.52, 0.55), (0.25, 0.26, 0.28)), 0.35, 1.0),
              "Dark": ("paint", (0.04, 0.04, 0.045), 0.6, 0.3)},
             "doghe d'acciaio che si avvolgono nel cassonetto")
    o = Opening(-2.8, 2.8, 0.0, 3.1)
    ztop = 3.1
    mb = d.static
    wall(mb, [o])
    lining(mb, o, 0.03, "Frame", head=False)
    for s in (-1, 1):
        y0, y1 = sorted((s * 2.8, s * 2.93))
        mb.box(T, T + 0.11, y0, y1, 0.0, ztop, "Metal")
    mb.box(T, T + 0.38, -3.02, 3.02, ztop, ztop + 0.52, "Frame")
    mb.box(T + 0.36, T + 0.4, -3.02, 3.02, ztop + 0.04, ztop + 0.48, "Frame")
    lf = d.part("doghe", [stretch(sz=-0.965, pivot=(0.0, 0.0, ztop))])
    lf.box(0.275, 0.285, -2.86, 2.86, 0.06, ztop, "Dark")
    for k in range(30):
        z0 = 0.06 + k * 0.1
        lf.box(0.285, 0.31, -2.86, 2.86, z0 + 0.004, z0 + 0.096, "Leaf")
    bar = d.part("barra", [slide(dz=(ztop - 0.06) * 0.965)])
    bar.box(0.265, 0.325, -2.86, 2.86, 0.0, 0.06, "Metal")
    bar.box(0.325, 0.345, -0.12, 0.12, 0.012, 0.05, "Dark")
    return d


def scifi(tone):
    d = Door(f"SciFi{tone}", f"Porta sci-fi a taglio diagonale {TONE_IT[tone]}",
             {"Body": ("finish", "Cyberpunk", tone),
              "Frame": ("paint", pick(tone, (0.45, 0.47, 0.51), (0.1, 0.11, 0.13)), 0.35, 0.8),
              "Leaf": ("paint", pick(tone, (0.80, 0.82, 0.85), (0.6, 0.62, 0.66)), 0.28, 0.85),
              "Glow": ("glow", (0.1, 0.9, 1.0)), "Dark": ("paint", (0.03, 0.03, 0.035), 0.5, 0.5)},
             "due metà tagliate in diagonale che scorrono dentro il muro")
    o = Opening(-1.3, 1.3, 0.0, 3.0)
    mb = d.static
    wall(mb, [o])
    lining(mb, o, 0.03, "Frame")
    casing(mb, o, 0.18, 0.08, "Frame")
    c = 0.38
    for s in (1, -1):
        x0, x1 = sorted((s * T, s * (T + 0.08)))
        xg0, xg1 = sorted((s * (T + 0.08), s * (T + 0.088)))
        mb.prism([(o.y0, o.z1), (o.y0 + c, o.z1), (o.y0, o.z1 - c)], x0, x1, "Frame")
        mb.prism([(o.y1, o.z1), (o.y1, o.z1 - c), (o.y1 - c, o.z1)], x0, x1, "Frame")
        rod(mb, (o.y0 + 0.012, o.z1 - c), (o.y0 + c, o.z1 - 0.012), 0.025, xg0, xg1, "Glow")
        rod(mb, (o.y1 - 0.012, o.z1 - c), (o.y1 - c, o.z1 - 0.012), 0.025, xg0, xg1, "Glow")
        mb.box(xg0, xg1, o.y0 - 0.1, o.y0 - 0.075, 0.05, o.z1 - c, "Glow")
        mb.box(xg0, xg1, o.y1 + 0.075, o.y1 + 0.1, 0.05, o.z1 - c, "Glow")
        mb.box(xg0, xg1, o.y0 + c, o.y1 - c, o.z1 + 0.075, o.z1 + 0.1, "Glow")
    ya, yb = -0.55, 0.55
    A = d.part("metaA", [slide(dy=-1.95)])
    A.prism([(o.y0, 0.0), (ya, 0.0), (yb, o.z1), (o.y0, o.z1)], -0.06, 0.06, "Leaf")
    rod(A, (ya, 0.0), (yb, o.z1), 0.035, -0.066, 0.066, "Glow")
    B = d.part("metaB", [slide(dy=1.95)])
    B.prism([(ya, 0.0), (o.y1, 0.0), (o.y1, o.z1), (yb, o.z1)], -0.06, 0.06, "Leaf")
    for z in (0.55, 1.15, 2.45):
        yd = ya + (yb - ya) * z / o.z1
        for s in (1, -1):
            x0, x1 = sorted((s * 0.06, s * 0.066))
            A.box(x0, x1, o.y0 + 0.12, yd - 0.12, z, z + 0.05, "Dark")
            B.box(x0, x1, yd + 0.12, o.y1 - 0.12, z, z + 0.05, "Dark")
    return d


def vault(tone):
    d = Door(f"Vault{tone}", f"Porta del caveau {TONE_IT[tone]}",
             {"Body": ("finish", "Greek", tone),
              "Frame": ("paint", pick(tone, (0.5, 0.52, 0.55), (0.13, 0.135, 0.145)), 0.3, 1.0),
              "Leaf": ("paint", pick(tone, (0.72, 0.73, 0.75), (0.2, 0.21, 0.23)), pick(tone, 0.2, 0.28), 1.0),
              "Metal": ("paint", pick(tone, (0.45, 0.46, 0.48), (0.08, 0.085, 0.09)), 0.3, 1.0),
              "Accent": ("paint", (0.80, 0.62, 0.32), 0.25, 1.0)},
             "porta rotonda: gira la maniglia a raggi, poi l'anta si apre sul cardine")
    yc, zc = 0.0, 1.25
    o = Opening(-1.2, 1.2, 0.05, 2.45)
    mb = d.static
    wall(mb, [o])
    xr0, xr1 = -T - 0.03, T + 0.25
    ring(mb, yc, zc, 1.08, 1.20, 1.75, xr0, xr1, "Frame", 64, zmin=0.0)
    ring(mb, yc, zc, 1.5, 1.5, 1.62, xr1, xr1 + 0.03, "Metal", 64, zmin=0.0)
    px, py = 0.62, 1.30
    mb.box(xr1, 0.74, 1.42, 1.7, 0.65, 1.85, "Frame")
    cyl_z(mb, px, py, 0.08, 0.6, 0.92, "Frame", 20)
    cyl_z(mb, px, py, 0.08, 1.58, 1.9, "Frame", 20)
    door_steps = [turn_z(px, py, 100.0, 0.25, 1.0)]
    lf = d.part("anta", door_steps)
    frustum(lf, yc, zc, 1.06, 1.18, 0.04, 0.5, "Leaf", 64)
    disc(lf, yc, zc, 1.18, 0.5, 0.56, "Leaf", 64)
    ring(lf, yc, zc, 0.88, 0.88, 0.94, 0.56, 0.6, "Metal", 48)
    ring(lf, yc, zc, 0.45, 0.45, 0.5, 0.56, 0.6, "Metal", 40)
    for k in range(12):
        a = 2 * math.pi * k / 12
        disc(lf, yc + 1.04 * math.cos(a), zc + 1.04 * math.sin(a), 0.045, 0.56, 0.6, "Metal", 12)
    lf.box(0.52, 0.68, 0.85, py, 0.95, 1.55, "Metal")
    cyl_z(lf, px, py, 0.07, 0.92, 1.58, "Metal", 20)
    disc(lf, yc, zc, 0.2, 0.56, 0.7, "Accent", 32)
    handle = d.part("maniglia", door_steps + [turn_x(yc, zc, -270.0, 0.0, 0.3)])
    disc(handle, yc, zc, 0.1, 0.7, 0.74, "Accent", 20)
    for k in range(3):
        a = math.pi / 2 + k * 2 * math.pi / 3
        e = (yc + 0.75 * math.cos(a), zc + 0.75 * math.sin(a))
        rod(handle, (yc + 0.12 * math.cos(a), zc + 0.12 * math.sin(a)), e, 0.05, 0.68, 0.72, "Accent")
        disc(handle, e[0], e[1], 0.055, 0.66, 0.76, "Accent", 16)
    return d


# ---------------------------------------------------------------- 10 varianti della porta sci-fi

def fill_corners(mb, poly, o, x0, x1, slot):
    """Riempie lo spazio tra un'apertura a poligono convesso e il rettangolo o che la contiene (spessore del muro)."""
    cy = sum(p[0] for p in poly) / len(poly)
    cz = sum(p[1] for p in poly) / len(poly)
    for a, b in zip(poly, poly[1:] + poly[:1]):
        my, mz = (a[0] + b[0]) / 2, (a[1] + b[1]) / 2
        corner = (o.y1 if my > cy else o.y0, o.z1 if mz > cz else o.z0)
        area = (b[0] - a[0]) * (corner[1] - a[1]) - (b[1] - a[1]) * (corner[0] - a[0])
        if abs(area) > 1e-6:
            mb.prism([a, b, corner], x0, x1, slot)


def glow_outline(mb, poly, w=0.03, proud=0.08, zmin=0.03):
    """Linea di luce lungo un poligono chiuso, sulle due facce del telaio sporgente (niente luce sotto zmin)."""
    for s in (1, -1):
        x0, x1 = sorted((s * (T + proud), s * (T + proud + 0.008)))
        for a, b in zip(poly, poly[1:] + poly[:1]):
            seg = clip_seg(a, b, zmin)
            if seg and math.dist(*seg) > 0.01:
                rod(mb, seg[0], seg[1], w, x0, x1, "Glow")


def scifi_shell(d, poly, frame_w=0.2, proud=0.08):
    """Parete con l'apertura a poligono, riempitivi negli angoli, telaio sporgente e luce lungo il bordo."""
    ys = [p[0] for p in poly]
    zs = [p[1] for p in poly]
    o = Opening(min(ys), max(ys), min(zs), max(zs))
    wall(d.static, [o])
    fill_corners(d.static, poly, o, -T, T, "Frame")
    poly_frame(d.static, poly, frame_w, -T - proud, T + proud, "Frame", zmin=0.0)
    glow_outline(d.static, offset_poly(poly, frame_w * 0.45), proud=proud)
    return o


def glow_seam(mb, pts, w=0.03, depth=0.066):
    """Linea di luce lungo una spezzata sulle due facce di un'anta spessa +-0.06."""
    for a, b in zip(pts, pts[1:]):
        rod(mb, a, b, w, -depth, depth, "Glow")


def variant_door(n, it, how, glow, leaf, wall_style="Cyberpunk", accent=(0.5, 0.42, 0.12)):
    return Door(f"SciFi{n:02d}", it,
                {"Body": ("finish", wall_style, "Dark"), "Frame": ("paint", (0.09, 0.095, 0.11), 0.35, 0.8),
                 "Leaf": ("paint", leaf, 0.3, 0.85), "Glow": ("glow", glow),
                 "Dark": ("paint", (0.025, 0.025, 0.03), 0.5, 0.5), "Accent": ("paint", accent, 0.35, 0.6)},
                how, family="SciFi")


def scifi_v01():
    d = variant_door(1, "Sci-fi a due metà", "due metà verticali che scorrono dentro il muro",
                     (0.55, 0.75, 1.0), (0.62, 0.64, 0.68))
    P = [(-1.25, 0.0), (1.25, 0.0), (1.25, 2.5), (0.75, 3.0), (-0.75, 3.0), (-1.25, 2.5)]
    scifi_shell(d, P)
    for side in (-1, 1):
        lf = d.part(f"meta{'S' if side < 0 else 'D'}", [slide(dy=side * 1.3)])
        lf.prism([(side * 1.25, 0.0), (0.0, 0.0), (0.0, 3.0), (side * 0.75, 3.0), (side * 1.25, 2.5)], -0.06, 0.06,
                 "Leaf")
        for k in range(3):
            y = side * (0.35 + 0.22 * k)
            glow_seam(lf, [(y + side * 0.18, 1.72), (y, 1.5), (y + side * 0.18, 1.28)], 0.035)
        for z in (0.4, 2.6):
            for s in (1, -1):
                x0, x1 = sorted((s * 0.06, s * 0.066))
                y0, y1 = sorted((side * 0.12, side * 1.0))
                lf.box(x0, x1, y0, y1, z, z + 0.06, "Dark")
        if side < 0:
            glow_seam(lf, [(-0.016, 0.0), (-0.016, 3.0)], 0.03)
    return d


def scifi_v02():
    d = variant_door(2, "Sci-fi a quattro spicchi", "quattro triangoli che si ritirano in alto, in basso e ai lati",
                     (1.0, 0.45, 0.05), (0.18, 0.19, 0.21), "Futuristic")
    a, h = 1.3, 2.6
    c = (0.0, h / 2)
    scifi_shell(d, [(-a, 0.0), (a, 0.0), (a, h), (-a, h)])
    pieces = {
        "alto": ([(-a, h), c, (a, h)], (0, 0, 1)), "basso": ([(-a, 0.0), (a, 0.0), c], (0, 0, -1)),
        "sinistra": ([(-a, 0.0), c, (-a, h)], (0, -1, 0)), "destra": ([(a, 0.0), (a, h), c], (0, 1, 0)),
    }
    for name, (tri, (dx, dy, dz)) in pieces.items():
        lf = d.part(name, [slide(dy=dy * 1.32, dz=dz * 1.32)])
        lf.prism(tri, -0.06, 0.06, "Leaf")
        if name in ("sinistra", "destra"):
            glow_seam(lf, [tri[0], tri[1], tri[2]] if name == "sinistra" else [tri[0], tri[2], tri[1]], 0.035)
        cy, cz = sum(p[0] for p in tri) / 3, sum(p[1] for p in tri) / 3
        for s in (1, -1):
            x0, x1 = sorted((s * 0.06, s * 0.068))
            lf.box(x0, x1, cy - 0.12, cy + 0.12, cz - 0.12, cz + 0.12, "Dark")
    return d


def scifi_v03():
    d = variant_door(3, "Sci-fi a iride esagonale", "sei spicchi che si ritirano dal centro come un diaframma",
                     (1.0, 0.1, 0.7), (0.55, 0.56, 0.6))
    R = 1.5
    h = R * math.sin(math.radians(60))
    c = (0.0, h)
    hexa = [(R * math.cos(math.radians(60 * k)), h + R * math.sin(math.radians(60 * k))) for k in range(6)]
    scifi_shell(d, hexa)
    for k in range(6):
        a, b = hexa[k], hexa[(k + 1) % 6]
        ang = math.radians(60 * k + 30)
        dist = h + 0.04                     # un filo oltre il bordo: la punta della luce non resta nel vano
        dy, dz = math.cos(ang) * dist, math.sin(ang) * dist
        lf = d.part(f"spicchio{k}", [slide(dy=dy, dz=dz)])
        lf.prism([c, a, b], -0.06, 0.06, "Leaf")
        glow_seam(lf, [c, b], 0.03)
        m = ((a[0] + b[0] + c[0]) / 3, (a[1] + b[1] + c[1]) / 3)
        for s in (1, -1):
            x0, x1 = sorted((s * 0.06, s * 0.068))
            disc(lf, m[0], m[1], 0.07, x0, x1, "Dark", 12)
    return d


def scifi_v04():
    d = variant_door(4, "Sci-fi a denti", "due metà con un taglio a zig-zag che si incastrano",
                     (0.2, 1.0, 0.3), (0.15, 0.16, 0.17), "Futuristic")
    a, H_ = 1.25, 3.0
    scifi_shell(d, [(-a, 0.0), (a, 0.0), (a, H_), (-a, H_)])
    P = [(-0.2 if j % 2 == 0 else 0.2, 0.3 * j) for j in range(11)]
    L = d.part("metaS", [slide(dy=-1.5)])
    L.prism([(-a, 0.0), (-0.2, 0.0), (-0.2, H_), (-a, H_)], -0.06, 0.06, "Leaf")
    for i in range(5):
        L.prism([P[2 * i], P[2 * i + 1], P[2 * i + 2]], -0.06, 0.06, "Leaf")
    glow_seam(L, P, 0.03)
    R_ = d.part("metaD", [slide(dy=1.5)])
    R_.prism([(0.2, 0.0), (a, 0.0), (a, H_), (0.2, H_)], -0.06, 0.06, "Leaf")
    for i in range(4):
        R_.prism([P[2 * i + 1], P[2 * i + 2], P[2 * i + 3]], -0.06, 0.06, "Leaf")
    R_.prism([(-0.2, 0.0), (0.2, 0.0), P[1]], -0.06, 0.06, "Leaf")
    R_.prism([P[9], (0.2, H_), P[10]], -0.06, 0.06, "Leaf")
    for part, y0, y1 in ((L, -1.1, -0.45), (R_, 0.45, 1.1)):
        for z in (0.5, 1.5, 2.5):
            for s in (1, -1):
                x0, x1 = sorted((s * 0.06, s * 0.066))
                part.box(x0, x1, y0, y1, z, z + 0.05, "Dark")
    return d


def scifi_v05():
    d = variant_door(5, "Sci-fi paratia nel pavimento", "una paratia unica che scende nel pavimento",
                     (1.0, 0.3, 0.04), (0.32, 0.33, 0.35), accent=(1.0, 0.72, 0.05))
    P = [(-1.4, 0.0), (1.4, 0.0), (1.4, 2.45), (1.05, 2.8), (-1.05, 2.8), (-1.4, 2.45)]
    scifi_shell(d, P)
    for y in (-1.25, 1.25):
        for s in (1, -1):
            x0, x1 = sorted((s * T, s * (T + 0.07)))
            x2, x3 = sorted((s * (T + 0.07), s * (T + 0.1)))
            d.static.box(x0, x1, y - 0.1, y + 0.1, 3.02, 3.18, "Frame")
            d.static.box(x2, x3, y - 0.08, y + 0.08, 3.04, 3.16, "Glow")
    lf = d.part("paratia", [slide(dz=-2.85)])
    lf.prism(offset_poly(P, -0.009), -0.08, 0.08, "Leaf")      # non -0,005: piani dello smusso delle fondazioni
    for s in (1, -1):
        x0, x1 = sorted((s * 0.08, s * 0.086))
        x2, x3 = sorted((s * 0.086, s * 0.09))
        lf.box(x0, x1, -1.25, 1.25, 1.95, 2.3, "Accent")
        y = -1.25 - 0.42
        while y < 1.25:
            q = [(y, 1.95), (y + 0.14, 1.95), (y + 0.42, 2.3), (y + 0.28, 2.3)]
            q = clip_poly(clip_poly(q, 0, -1.25), 0, 1.25, keep_above=False)
            if len(q) >= 3 and area(q) > 1e-5:
                lf.prism(q, x2, x3, "Dark")
            y += 0.3
        lf.box(x0, x1, -1.2, 1.2, 2.42, 2.47, "Glow")
        for z in (0.45, 0.9, 1.35):
            lf.box(x0, x1, -1.2, 1.2, z, z + 0.05, "Dark")
    return d


def scifi_v06():
    d = variant_door(6, "Sci-fi a tre pannelli", "tre pannelli telescopici che scorrono tutti da una parte",
                     (0.1, 0.9, 1.0), (0.7, 0.72, 0.75), "Futuristic")
    a, H_ = 1.25, 2.9
    # telaio 19 cm: con 20 la faccia interna starebbe a 1,05, sul piano del fianco di una fondazione (SINK)
    scifi_shell(d, [(-a, 0.0), (a, 0.0), (a, H_), (-a, H_)], frame_w=0.19)
    panels = [((-a, -0.40), (-0.10, -0.06), 0.88), ((-0.44, 0.44), (-0.02, 0.02), 1.72), ((0.40, a), (0.06, 0.10), 2.55)]
    for k, ((y0, y1), (x0, x1), dist) in enumerate(panels):
        lf = d.part(f"pannello{k}", [slide(dy=-dist)])
        lf.box(x0, x1, y0, y1, 0.0, H_, "Leaf")
        for xa, xb in (sorted((x1, x1 + 0.006)), sorted((x0 - 0.006, x0))):
            lf.box(xa, xb, y0 + 0.08, y0 + 0.11, 0.1, H_ - 0.1, "Glow")
            for z in (0.7, 1.45, 2.2):
                lf.box(xa, xb, y0 + 0.2, y1 - 0.1, z, z + 0.04, "Dark")
    return d


def scifi_v07():
    d = variant_door(7, "Sci-fi a doppia paratia", "prima si apre la coppia di ante laterali, poi quella sopra-sotto",
                     (1.0, 0.85, 0.1), (0.2, 0.21, 0.23), accent=(0.45, 0.38, 0.1))
    a, H_ = 1.3, 2.6
    scifi_shell(d, [(-a, 0.0), (a, 0.0), (a, H_), (-a, H_)])
    for side in (-1, 1):
        lf = d.part(f"esterna{'S' if side < 0 else 'D'}", [slide(dy=side * 1.35, a=0.0, b=0.5)])
        y0, y1 = sorted((side * a, 0.0))
        lf.box(0.05, 0.11, y0, y1, 0.0, H_, "Leaf")
        if side < 0:
            rod(lf, (-0.016, 0.0), (-0.016, H_), 0.03, 0.045, 0.116, "Glow")
        for z in (0.6, 1.3, 2.0):
            y2, y3 = sorted((side * 0.15, side * 1.15))
            lf.box(0.11, 0.116, y2, y3, z, z + 0.05, "Dark")
    for side in (-1, 1):
        lf = d.part(f"interna{'B' if side < 0 else 'A'}", [slide(dz=side * 1.35, a=0.45, b=1.0)])
        z0, z1 = sorted((H_ / 2, H_ / 2 + side * H_ / 2))
        lf.box(-0.11, -0.05, -a, a, z0, z1, "Accent")
        if side > 0:
            rod(lf, (-a, H_ / 2 + 0.016), (a, H_ / 2 + 0.016), 0.03, -0.116, -0.044, "Glow")
        for y in (-0.8, 0.0, 0.8):
            for xa, xb in ((-0.116, -0.11), (-0.05, -0.044)):
                lf.box(xa, xb, y - 0.2, y + 0.2, z0 + 0.25, z1 - 0.25, "Dark")
    return d


def scifi_v08():
    d = variant_door(8, "Sci-fi rotonda che rotola", "una porta rotonda che rotola dentro il muro",
                     (0.6, 0.2, 1.0), (0.24, 0.22, 0.3), "Futuristic")
    R, zc = 1.3, 1.4
    circ = circle(0.0, zc, R, 48)
    o = Opening(-R, R, zc - R, zc + R)
    wall(d.static, [o])
    fill_corners(d.static, circ, o, -T, T, "Frame")
    ring(d.static, 0.0, zc, R, R, R + 0.32, -T - 0.08, T + 0.08, "Frame", 48, zmin=0.0)
    glow_outline(d.static, circle(0.0, zc, R + 0.14, 48), w=0.04)
    r = R - 0.01
    dist = 2.65
    lf = d.part("disco", [slide(dy=dist), turn_x(0.0, zc, -math.degrees(dist / r))])
    disc(lf, 0.0, zc, r, -0.07, 0.07, "Leaf", 48)
    for s in (1, -1):
        x0, x1 = sorted((s * 0.07, s * 0.09))
        x2, x3 = sorted((s * 0.07, s * 0.078))
        ring(lf, 0.0, zc, r - 0.14, r - 0.14, r, x0, x1, "Leaf", 48)
        disc(lf, 0.0, zc, 0.28, x0, x1, "Dark", 24)
        for k in range(6):
            ang = 2 * math.pi * k / 6
            rod(lf, (0.3 * math.cos(ang), zc + 0.3 * math.sin(ang)), (1.1 * math.cos(ang), zc + 1.1 * math.sin(ang)),
                0.04, x2, x3, "Glow")
    return d


def scifi_v09():
    d = variant_door(9, "Sci-fi a lamelle", "sei lamelle orizzontali che rientrano a pettine, a destra e a sinistra",
                     (0.1, 1.0, 0.75), (0.6, 0.62, 0.66))
    a, H_ = 1.3, 2.7
    scifi_shell(d, [(-a, 0.0), (a, 0.0), (a, H_), (-a, H_)])
    n = 6
    hh = H_ / n
    for k in range(n):
        side = -1 if k % 2 == 0 else 1
        lf = d.part(f"lamella{k}", [slide(dy=side * 2.65, a=0.07 * k, b=0.55 + 0.07 * k)])
        z0, z1 = k * hh, (k + 1) * hh
        lf.box(-0.06, 0.06, -a, a, z0 + 0.009, z1 - 0.009, "Leaf")
        ytrail = -side * a                      # bordo che esce per ultimo dall'apertura
        y0, y1 = sorted((ytrail, ytrail + side * 0.05))
        lf.box(-0.066, 0.066, y0, y1, z0 + 0.06, z1 - 0.06, "Glow")
        for s in (1, -1):
            x0, x1 = sorted((s * 0.06, s * 0.066))
            lf.box(x0, x1, -a + 0.2, a - 0.2, (z0 + z1) / 2 - 0.025, (z0 + z1) / 2 + 0.025, "Dark")
    return d


def scifi_v10():
    d = variant_door(10, "Sci-fi a freccia", "due metà con il taglio a punta di freccia",
                     (1.0, 0.08, 0.12), (0.14, 0.14, 0.16), "Futuristic", accent=(0.55, 0.06, 0.08))
    P = [(-1.3, 0.0), (1.3, 0.0), (1.3, 2.7), (1.0, 3.0), (-1.0, 3.0), (-1.3, 2.7)]
    scifi_shell(d, P)
    tip, base = (0.3, 1.5), -0.3
    L = d.part("metaS", [slide(dy=-1.65)])
    L.prism([(-1.3, 0.0), (base, 0.0), tip, (base, 3.0), (-1.0, 3.0), (-1.3, 2.7)], -0.06, 0.06, "Leaf")
    glow_seam(L, [(base, 0.0), tip, (base, 3.0)], 0.035)
    R_ = d.part("metaD", [slide(dy=1.65)])
    R_.prism([(base, 0.0), (1.3, 0.0), (1.3, 1.5), tip], -0.06, 0.06, "Leaf")
    R_.prism([tip, (1.3, 1.5), (1.3, 2.7), (1.0, 3.0), (base, 3.0)], -0.06, 0.06, "Leaf")
    for part, sgn in ((L, -1), (R_, 1)):
        for s in (1, -1):
            x0, x1 = sorted((s * 0.06, s * 0.068))
            for z in (0.5, 2.5):
                y0, y1 = sorted((sgn * 0.55, sgn * 1.15))
                part.box(x0, x1, y0, y1, z, z + 0.08, "Accent")
    return d


# ---------------------------------------------------------------- registro: id -> costruttore

ENTRIES = {}
for _tone in ("Light", "Dark"):
    for _fn, _base in ((security, "Security"), (glass_sliding, "GlassSliding"), (shutter, "Shutter"),
                       (scifi, "SciFi"), (vault, "Vault")):
        ENTRIES[f"{_base}{_tone}"] = (lambda f=_fn, tn=_tone: f(tn))
for _k, _fn in enumerate((scifi_v01, scifi_v02, scifi_v03, scifi_v04, scifi_v05, scifi_v06, scifi_v07, scifi_v08,
                          scifi_v09, scifi_v10), start=1):
    ENTRIES[f"SciFi{_k:02d}"] = _fn


def build(did):
    return ENTRIES[did]()


def build_all():
    return [f() for f in ENTRIES.values()]


# ---------------------------------------------------------------- materiali e oggetti di Blender

def _principled(name, color, rough, metal):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    b = m.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = sw.srgb(color) + (1.0,)
    b.inputs["Roughness"].default_value = rough
    b.inputs["Metallic"].default_value = metal
    return m


def _wood(name, tint, rough):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    bsdf = nt.nodes["Principled BSDF"]
    uv = nt.nodes.new("ShaderNodeUVMap")
    uv.uv_map = "UVMap"
    bc = nt.nodes.new("ShaderNodeTexImage")
    bc.image = sw._image(f"T_{sw.PREFIX}_DoorWood_BC.png")
    nt.links.new(uv.outputs["UV"], bc.inputs["Vector"])
    mix = nt.nodes.new("ShaderNodeMix")
    mix.data_type = "RGBA"
    mix.blend_type = "MULTIPLY"
    mix.inputs["Factor"].default_value = 1.0
    nt.links.new(bc.outputs["Color"], mix.inputs[6])
    mix.inputs[7].default_value = sw.srgb(tint) + (1.0,)
    nt.links.new(mix.outputs[2], bsdf.inputs["Base Color"])
    nm_tex = nt.nodes.new("ShaderNodeTexImage")
    nm_tex.image = sw._image(f"T_{sw.PREFIX}_DoorWood_N.png", non_color=True)
    nt.links.new(uv.outputs["UV"], nm_tex.inputs["Vector"])
    nm = nt.nodes.new("ShaderNodeNormalMap")
    nt.links.new(nm_tex.outputs["Color"], nm.inputs["Color"])
    nt.links.new(nm.outputs["Normal"], bsdf.inputs["Normal"])
    bsdf.inputs["Roughness"].default_value = rough
    return m


def materials(door):
    mats = {}
    for slot, spec in door.mats.items():
        name = f"M_{sw.PREFIX}_Door{door.id}_{slot}"
        kind = spec[0]
        if kind == "finish":
            mats[slot] = sw.materials(spec[1], spec[2])["Body"]
        elif kind == "paint":
            mats[slot] = _principled(name, spec[1], spec[2], spec[3])
        elif kind == "wood":
            mats[slot] = _wood(name, spec[1], spec[2])
        elif kind == "glass":
            mats[slot] = sw.materials("Glass", spec[1])["Glass"]
        elif kind == "glow":
            m = _principled(name, spec[1], 0.4, 0.0)
            b = m.node_tree.nodes["Principled BSDF"]
            b.inputs["Emission Color"].default_value = sw.srgb(spec[1]) + (1.0,)
            b.inputs["Emission Strength"].default_value = 12.0
            mats[slot] = m
    return mats


def to_object(mb, name, mats):
    mb = sw.remove_covered(mb)
    used = [s for s in SLOTS if s in mb.slots]
    missing = [s for s in used if s not in mats]
    if missing:
        raise KeyError(f"{name}: materiali mancanti {missing}")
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


class DoorObjects:
    """Oggetti di Blender di una porta, posati con la matrice 'base' (posizione della parete nella scena)."""

    def __init__(self, door, base):
        mats = materials(door)
        self.base = base
        self.static = to_object(door.static, f"SM_{sw.PREFIX}_Door{door.id}", mats)
        self.static.matrix_world = base
        self.parts = [(to_object(mb, f"SM_{sw.PREFIX}_Door{door.id}_{name}", mats), steps)
                      for name, mb, steps in door.parts]
        self.pose(0.0)

    def pose(self, t):
        for obj, steps in self.parts:
            obj.matrix_world = self.base @ motion_matrix(steps, t)
