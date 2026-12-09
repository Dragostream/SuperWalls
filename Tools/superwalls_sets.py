"""Serie a tema delle 20 porte di Super Walls (Blender 5.2): i pezzi da costruire attorno a ogni porta.

Per ogni parete con porta (id di superwalls_doors.ENTRIES) i 14 pezzi della serie, con la parete, i telai, i
colori e le luci della sua porta: pareti 8x1, 8x2, 8x4 e 8x8, finestra, varco centrale e laterale (la cornice
della porta senza l'anta), portone 8x4 e 8x8, rampa, rampa rovesciata, inclinata, blocchi 8x8x4 e 8x8x8.
Come la parete della porta, le pareti della serie sono lisce (texture della finitura, senza i profili degli
stili): il tema sta nelle aperture. Gli slot dei materiali sono quelli delle porte (Body, Frame, Leaf, Metal,
Glass, Glow, Dark, Accent), così in gioco la serie usa le stesse istanze di materiale della sua porta.

Pareti lisce, rampe, inclinata e blocchi dipendono solo dalla finitura della parete (sono uguali per le porte
sulla stessa finitura e per le finiture senza profili come il Cemento): export_unreal.py esporta una sola mesh
per geometria e materiali uguali.
"""
import math
from functools import lru_cache

import superwalls_doors as sd
import superwalls_mesh as sw
from superwalls_mesh import MeshBuilder, Opening, T, W, wall_face

THEMES = list(sd.ENTRIES)
SET_PIECES = [p["id"] for p in sw.PIECES if p["shape"] not in ("corner", "post")]
OPENING_PIECES = ("Window8x4", "Door8x4", "SideDoor8x4", "Gate8x4", "Gate8x8")
SIDE_Y = 2.1                 # centro del varco laterale (come la porta laterale delle finiture)


@lru_cache(maxsize=None)
def door(tid):
    return sd.build(tid)


def kind(tid):
    for base in ("Security", "GlassSliding", "Shutter", "Vault"):
        if tid.startswith(base):
            return base
    return "Diagonal" if tid in ("SciFiLight", "SciFiDark") else "Shell"


def finish(tid):
    """Finitura della parete della porta: (stile, tinta)."""
    _, style, tone = door(tid).mats["Body"]
    return style, tone


class Palette:
    """Materiali della serie: quelli della sua porta (stessi nomi e chiavi), più il vetro delle finestre."""

    def __init__(self, tid):
        self.id = tid
        self.mats = dict(door(tid).mats)
        self.mats.setdefault("Glass", ("glass", finish(tid)[1]))


# ---------------------------------------------------------------- pezzi di geometria comuni

def slab(mb, h, ops=()):
    """Parete liscia alta h con le aperture rettangolari ops (come la parete delle porte)."""
    wall_face(mb, lambda y: 0.0, lambda y: h, list(ops), -T, T, "Body")


def plain(pid):
    """Pezzo senza aperture: solo la parete (o il blocco) con la texture della finitura."""
    piece = sw.PIECE[pid]
    h, shape = piece["h"], piece["shape"]
    mb = MeshBuilder()
    if shape == "block":
        mb.box(-W, W, -W, W, 0.0, h, "Body")
        return mb
    if shape == "angular":
        slab(mb, math.hypot(h, piece["depth"]))
        return mb.transform(sw.shear(piece))
    bottom, top = sw.outline_fns(shape, h)
    wall_face(mb, bottom, top, [], -T, T, "Body")
    return mb


def lining_all(mb, o, f, slot, x0=-T, x1=T):
    """Rivestimento dello spessore del muro su quattro lati (finestre)."""
    sd.lining(mb, o, f, slot, x0, x1)
    mb.box(x0, x1, o.y0, o.y1, o.z0, o.z0 + f, slot)


def casing_all(mb, o, w, proud, slot):
    """Cornice sporgente su quattro lati, sulle due facce (finestre)."""
    sd.casing(mb, o, w, proud, slot)
    for s in (1, -1):
        x0, x1 = sorted((s * T, s * (T + proud)))
        mb.box(x0, x1, o.y0 - w, o.y1 + w, o.z0 - w, o.z0, slot)


def mullions(mb, o, every, w, slot, x=0.04):
    n = max(1, round((o.y1 - o.y0) / every))
    for k in range(1, n):
        y = o.y0 + (o.y1 - o.y0) * k / n
        mb.box(-x, x, y - w / 2, y + w / 2, o.z0, o.z1, slot)


def pane(mb, o):
    mb.box(-0.008, 0.008, o.y0, o.y1, o.z0, o.z1, "Glass")


def doorway(pid, half, height, gate=(3.0, 3.4), big=(3.0, 6.4)):
    """Apertura rettangolare del pezzo: varco come la porta, laterale, portone 8x4 e 8x8. Torna (apertura, h)."""
    if pid == "Door8x4":
        return Opening(-half, half, 0.0, height), 4.0
    if pid == "SideDoor8x4":
        return Opening(SIDE_Y - half, SIDE_Y + half, 0.0, height), 4.0
    if pid == "Gate8x4":
        return Opening(-gate[0], gate[0], 0.0, gate[1]), 4.0
    return Opening(-big[0], big[0], 0.0, big[1]), 8.0


def chamfer_top(y0, y1, z1, c):
    return [(y0, 0.0), (y1, 0.0), (y1, z1 - c), (y1 - c, z1), (y0 + c, z1), (y0, z1 - c)]


def chamfer_all(y0, y1, z0, z1, c):
    return [(y0 + c, z0), (y1 - c, z0), (y1, z0 + c), (y1, z1 - c), (y1 - c, z1), (y0 + c, z1), (y0, z1 - c),
            (y0, z0 + c)]


def rect(y0, y1, z0, z1):
    return [(y0, z0), (y1, z0), (y1, z1), (y0, z1)]


def hexagon(yc, zc, R):
    """Esagono con le punte ai lati e i lati piatti sopra e sotto (come la porta a iride)."""
    return [(yc + R * math.cos(math.radians(60 * k)), zc + R * math.sin(math.radians(60 * k))) for k in range(6)]


def rounded_top(y0, y1, z1, r):
    """Rettangolo appoggiato a terra con gli angoli in alto arrotondati (raggio r; metà larghezza = arco)."""
    n = max(6, int(math.ceil(r * 10)))
    pts = [(y0, 0.0), (y1, 0.0)]
    for cy, a0 in ((y1 - r, 0.0), (y0 + r, math.pi / 2)):
        for i in range(n + 1):
            a = a0 + math.pi / 2 * i / n
            pts.append((cy + r * math.cos(a), z1 - r + r * math.sin(a)))
    clean = []
    for p in pts:
        if not clean or math.dist(p, clean[-1]) > 1e-6:
            clean.append(p)
    if math.dist(clean[0], clean[-1]) <= 1e-6:
        clean.pop()
    return clean


def fill_pockets(mb, poly, o, x0, x1, slot):
    """Riempie gli angoli tra un'apertura a poligono convesso e il rettangolo o che la contiene, come
    sd.fill_corners, ma sceglie l'angolo del rettangolo dalla normale esterna di ogni lato: negli archi con tanti
    punti il baricentro dei vertici sta troppo in alto e sd.fill_corners manderebbe i lati bassi dell'arco agli
    angoli in basso (punte di muro dentro il passaggio). Per i poligoni delle porte le due regole coincidono."""
    poly = sw._ccw(poly)
    for a, b in zip(poly, poly[1:] + poly[:1]):
        ny, nz = b[1] - a[1], a[0] - b[0]          # normale esterna (poligono antiorario)
        if abs(ny) < 1e-9 or abs(nz) < 1e-9:
            continue                               # lato sul bordo dell'apertura
        corner = (o.y1 if ny > 0 else o.y0, o.z1 if nz > 0 else o.z0)
        area = (b[0] - a[0]) * (corner[1] - a[1]) - (b[1] - a[1]) * (corner[0] - a[0])
        if abs(area) > 1e-6:
            mb.prism([a, b, corner], x0, x1, slot)


def shift(poly, dy):
    return [(y + dy, z) for y, z in poly]


def bounds(poly):
    ys = [p[0] for p in poly]
    zs = [p[1] for p in poly]
    return Opening(min(ys), max(ys), min(zs), max(zs))


# ---------------------------------------------------------------- porta blindata (Cemento)

def security_frame(mb, o):
    sd.lining(mb, o, 0.06, "Frame", -T - 0.02, T + 0.02)
    sd.casing(mb, o, 0.12, 0.06, "Frame")
    mb.box(-T, T, o.y0 + 0.06, o.y1 - 0.06, 0.0, 0.012, "Metal")


def security_piece(tid, pid):
    mb = MeshBuilder()
    if pid == "Window8x4":
        o = Opening(-2.6, 2.6, 1.2, 2.8, role="window")
        slab(mb, 4.0, [o])
        lining_all(mb, o, 0.06, "Frame", -T - 0.02, T + 0.02)
        casing_all(mb, o, 0.12, 0.06, "Frame")
        mullions(mb, o, 1.3, 0.08, "Frame")
        pane(mb, o)
        return mb
    o, h = doorway(pid, 0.8, 2.7)
    slab(mb, h, [o])
    security_frame(mb, o)
    return mb


# ---------------------------------------------------------------- porta scorrevole in vetro (Futuristico)

def sliding_frame(mb, o):
    sd.lining(mb, o, 0.04, "Frame")
    sd.casing(mb, o, 0.08, 0.03, "Frame")
    mb.box(T, T + 0.18, o.y0 - 0.25, o.y1 + 0.25, o.z1 + 0.08, o.z1 + 0.42, "Frame")
    mb.box(T + 0.1, T + 0.17, o.y0 - 0.1, o.y1 + 0.1, o.z1 + 0.06, o.z1 + 0.08, "Glow")
    mb.box(T + 0.02, T + 0.08, o.yc - 0.1, o.yc + 0.1, o.z1 + 0.02, o.z1 + 0.08, "Dark")
    mb.box(-0.05, 0.05, o.y0, o.y1, 0.0, 0.01, "Dark")


def sliding_piece(tid, pid):
    mb = MeshBuilder()
    if pid == "Window8x4":
        o = Opening(-3.0, 3.0, 1.1, 2.9, role="window")
        slab(mb, 4.0, [o])
        lining_all(mb, o, 0.04, "Frame")
        casing_all(mb, o, 0.08, 0.03, "Frame")
        mullions(mb, o, 1.5, 0.06, "Frame", x=0.03)
        pane(mb, o)
        mb.box(T, T + 0.12, o.y0 - 0.15, o.y1 + 0.15, o.z1 + 0.08, o.z1 + 0.22, "Frame")
        mb.box(T + 0.05, T + 0.11, o.y0 - 0.05, o.y1 + 0.05, o.z1 + 0.065, o.z1 + 0.08, "Glow")
        return mb
    o, h = doorway(pid, 1.5, 2.8, gate=(3.0, 3.3))
    slab(mb, h, [o])
    sliding_frame(mb, o)
    return mb


# ---------------------------------------------------------------- serranda (Industriale)

def shutter_frame(mb, o):
    """Guide, cassonetto e serranda alzata (fascio di doghe e barra sotto il cassonetto), sul lato esterno."""
    sd.lining(mb, o, 0.03, "Frame", head=False)
    for y0, y1 in ((o.y0 - 0.13, o.y0), (o.y1, o.y1 + 0.13)):
        mb.box(T, T + 0.11, y0, y1, 0.0, o.z1, "Metal")
    mb.box(T, T + 0.38, o.y0 - 0.22, o.y1 + 0.22, o.z1, o.z1 + 0.52, "Frame")
    mb.box(T + 0.36, T + 0.4, o.y0 - 0.22, o.y1 + 0.22, o.z1 + 0.04, o.z1 + 0.48, "Frame")
    mb.box(0.275, 0.31, o.y0 - 0.06, o.y1 + 0.06, o.z1 - 0.1, o.z1, "Leaf")
    mb.box(0.265, 0.325, o.y0 - 0.06, o.y1 + 0.06, o.z1 - 0.16, o.z1 - 0.1, "Metal")


def shutter_piece(tid, pid):
    mb = MeshBuilder()
    if pid == "Window8x4":
        o = Opening(-3.0, 3.0, 1.3, 2.9, role="window")
        slab(mb, 4.0, [o])
        lining_all(mb, o, 0.03, "Frame")
        mullions(mb, o, 1.5, 0.06, "Frame", x=0.03)
        pane(mb, o)
        for y0, y1 in ((o.y0 - 0.08, o.y0), (o.y1, o.y1 + 0.08)):
            mb.box(T, T + 0.07, y0, y1, o.z0, o.z1, "Metal")
        mb.box(T, T + 0.24, o.y0 - 0.14, o.y1 + 0.14, o.z1, o.z1 + 0.3, "Frame")
        mb.box(T + 0.22, T + 0.26, o.y0 - 0.14, o.y1 + 0.14, o.z1 + 0.03, o.z1 + 0.27, "Frame")
        mb.box(T + 0.01, T + 0.05, o.y0, o.y1, o.z1 - 0.07, o.z1, "Metal")
        mb.box(T, T + 0.07, o.y0 - 0.08, o.y1 + 0.08, o.z0 - 0.06, o.z0, "Metal")
        return mb
    if pid == "Gate8x4":
        o, h = Opening(-2.8, 2.8, 0.0, 3.1), 4.0            # la misura della serranda
    else:
        o, h = doorway(pid, 1.2, 3.0)
    slab(mb, h, [o])
    shutter_frame(mb, o)
    return mb


# ---------------------------------------------------------------- porta sci-fi a taglio diagonale (Cyberpunk)

def diag_frame(mb, o, c=0.38, window=False):
    """Telaio della porta sci-fi diagonale: cornice, triangoli negli angoli in alto e luci; per le finestre
    anche gli angoli in basso."""
    if window:
        lining_all(mb, o, 0.03, "Frame")
        casing_all(mb, o, 0.18, 0.08, "Frame")
    else:
        sd.lining(mb, o, 0.03, "Frame")
        sd.casing(mb, o, 0.18, 0.08, "Frame")
    for s in (1, -1):
        x0, x1 = sorted((s * T, s * (T + 0.08)))
        xg0, xg1 = sorted((s * (T + 0.08), s * (T + 0.088)))
        mb.prism([(o.y0, o.z1), (o.y0 + c, o.z1), (o.y0, o.z1 - c)], x0, x1, "Frame")
        mb.prism([(o.y1, o.z1), (o.y1, o.z1 - c), (o.y1 - c, o.z1)], x0, x1, "Frame")
        sd.rod(mb, (o.y0 + 0.012, o.z1 - c), (o.y0 + c, o.z1 - 0.012), 0.025, xg0, xg1, "Glow")
        sd.rod(mb, (o.y1 - 0.012, o.z1 - c), (o.y1 - c, o.z1 - 0.012), 0.025, xg0, xg1, "Glow")
        low = o.z0 + c if window else 0.05
        mb.box(xg0, xg1, o.y0 - 0.1, o.y0 - 0.075, low, o.z1 - c, "Glow")
        mb.box(xg0, xg1, o.y1 + 0.075, o.y1 + 0.1, low, o.z1 - c, "Glow")
        mb.box(xg0, xg1, o.y0 + c, o.y1 - c, o.z1 + 0.075, o.z1 + 0.1, "Glow")
        if window:
            mb.prism([(o.y0, o.z0), (o.y0, o.z0 + c), (o.y0 + c, o.z0)], x0, x1, "Frame")
            mb.prism([(o.y1, o.z0), (o.y1 - c, o.z0), (o.y1, o.z0 + c)], x0, x1, "Frame")
            sd.rod(mb, (o.y0 + 0.012, o.z0 + c), (o.y0 + c, o.z0 + 0.012), 0.025, xg0, xg1, "Glow")
            sd.rod(mb, (o.y1 - 0.012, o.z0 + c), (o.y1 - c, o.z0 + 0.012), 0.025, xg0, xg1, "Glow")
            mb.box(xg0, xg1, o.y0 + c, o.y1 - c, o.z0 - 0.1, o.z0 - 0.075, "Glow")


def diagonal_piece(tid, pid):
    mb = MeshBuilder()
    if pid == "Window8x4":
        o = Opening(-3.0, 3.0, 1.3, 2.9, role="window")
        slab(mb, 4.0, [o])
        diag_frame(mb, o, c=0.3, window=True)
        pane(mb, o)
        return mb
    o, h = doorway(pid, 1.3, 3.0)
    slab(mb, h, [o])
    diag_frame(mb, o, c={"Gate8x4": 0.6, "Gate8x8": 0.9}.get(pid, 0.38))
    return mb


# ---------------------------------------------------------------- porta del caveau (Greco)

def vault_ring(mb, yc, zc=1.25):
    xr0, xr1 = -T - 0.03, T + 0.25
    sd.ring(mb, yc, zc, 1.08, 1.20, 1.75, xr0, xr1, "Frame", 64, zmin=0.0)
    sd.ring(mb, yc, zc, 1.5, 1.5, 1.62, xr1, xr1 + 0.03, "Metal", 64, zmin=0.0)


def vault_piece(tid, pid):
    mb = MeshBuilder()
    if pid in ("Door8x4", "SideDoor8x4"):
        yc = 0.0 if pid == "Door8x4" else SIDE_Y
        slab(mb, 4.0, [Opening(yc - 1.2, yc + 1.2, 0.05, 2.45)])
        vault_ring(mb, yc)
        return mb
    if pid == "Window8x4":
        # tre oblò rotondi con l'anello d'acciaio, la fascia di metallo e i bulloni d'ottone
        zc, r = 2.1, 0.5
        holes = [Opening(yc - r, yc + r, zc - r, zc + r, role="window") for yc in (-2.5, 0.0, 2.5)]
        slab(mb, 4.0, holes)
        for o in holes:
            yc = o.yc
            fill_pockets(mb, sd.circle(yc, zc, r, 40), o, -T, T, "Body")
            sd.ring(mb, yc, zc, r, r, 0.74, -T - 0.03, T + 0.16, "Frame", 40)
            sd.ring(mb, yc, zc, 0.6, 0.6, 0.68, T + 0.16, T + 0.18, "Metal", 40)
            for k in range(8):
                a = 2 * math.pi * (k + 0.5) / 8
                sd.disc(mb, yc + 0.64 * math.cos(a), zc + 0.64 * math.sin(a), 0.026, T + 0.18, T + 0.2, "Accent", 10)
            sd.disc(mb, yc, zc, r, -0.01, 0.01, "Glass", 40)
        return mb
    # portoni: apertura con la cima arrotondata (arco a tutto sesto nell'8x8), telaio d'acciaio come l'anello
    big = pid == "Gate8x8"
    top, r, fw = (6.4, 3.0, 0.4) if big else (3.4, 1.2, 0.35)
    poly = rounded_top(-3.0, 3.0, top, r)
    o = Opening(-3.0, 3.0, 0.0, top)
    slab(mb, 8.0 if big else 4.0, [o])
    fill_pockets(mb, poly, o, -T, T, "Body")      # gli angoli sopra l'arco sono parete
    sd.poly_frame(mb, poly, fw, -T - 0.03, T + 0.25, "Frame", zmin=0.0)
    sd.poly_frame(mb, sd.offset_poly(poly, fw * 0.7), 0.08, T + 0.25, T + 0.28, "Metal", zmin=0.0)
    return mb


# ---------------------------------------------------------------- 10 varianti sci-fi (telaio a poligono)

# forma della porta: tipo, poligono della porta (gli stessi numeri di superwalls_doors) e smusso
SHELLS = {
    "SciFi01": ("chamfer", chamfer_top(-1.25, 1.25, 3.0, 0.5), 0.5),
    "SciFi02": ("rect", rect(-1.3, 1.3, 0.0, 2.6), 0.0),
    "SciFi03": ("hex", hexagon(0.0, 1.5 * math.sin(math.radians(60)), 1.5), 0.0),
    "SciFi04": ("rect", rect(-1.25, 1.25, 0.0, 3.0), 0.0),
    "SciFi05": ("chamfer", chamfer_top(-1.4, 1.4, 2.8, 0.35), 0.35),
    "SciFi06": ("rect", rect(-1.25, 1.25, 0.0, 2.9), 0.0),
    "SciFi07": ("rect", rect(-1.3, 1.3, 0.0, 2.6), 0.0),
    "SciFi08": ("round", None, 0.0),
    "SciFi09": ("rect", rect(-1.3, 1.3, 0.0, 2.7), 0.0),
    "SciFi10": ("chamfer", chamfer_top(-1.3, 1.3, 3.0, 0.3), 0.3),
}
ROUND_R, ROUND_ZC = 1.3, 1.4            # porta rotonda SciFi08


def shell_frame(mb, poly, o, frame_w=0.2, proud=0.08, fill="Frame"):
    """Come scifi_shell delle porte: riempitivi negli angoli, telaio sporgente, luce lungo il contorno.
    fill = materiale dei riempitivi: "Frame" come nelle porte (varchi), "Body" (parete) per finestre e portoni,
    dove gli angoli tra il contorno e il rettangolo dell'apertura sono grandi."""
    (sd.fill_corners if fill == "Frame" else fill_pockets)(mb, poly, o, -T, T, fill)
    sd.poly_frame(mb, poly, frame_w, -T - proud, T + proud, "Frame", zmin=0.0)
    sd.glow_outline(mb, sd.offset_poly(poly, frame_w * 0.45), proud=proud)


def round_frame(mb, yc, zc, R, o, ring_w=0.32, glow=0.14, glow_w=0.04, fill="Frame"):
    """Come la porta rotonda SciFi08: anello sporgente e luce lungo un cerchio (fill come in shell_frame)."""
    (sd.fill_corners if fill == "Frame" else fill_pockets)(mb, sd.circle(yc, zc, R, 48), o, -T, T, fill)
    sd.ring(mb, yc, zc, R, R, R + ring_w, -T - 0.08, T + 0.08, "Frame", 48, zmin=0.0)
    sd.glow_outline(mb, sd.circle(yc, zc, R + glow, 48), w=glow_w)


def lamps(mb, o):
    """Le due lampade sopra la porta SciFi05, sopra gli spigoli dell'apertura."""
    for y in (o.y0 + 0.15, o.y1 - 0.15):
        for s in (1, -1):
            x0, x1 = sorted((s * T, s * (T + 0.07)))
            x2, x3 = sorted((s * (T + 0.07), s * (T + 0.1)))
            mb.box(x0, x1, y - 0.1, y + 0.1, o.z1 + 0.22, o.z1 + 0.38, "Frame")
            mb.box(x2, x3, y - 0.08, y + 0.08, o.z1 + 0.24, o.z1 + 0.36, "Glow")


def shell_gate(shape, c, big):
    if shape == "chamfer":
        return chamfer_top(-3.0, 3.0, 6.4 if big else 3.4, c * (2.4 if big else 1.6))
    if shape == "hex":
        if big:
            return [(-2.0, 0.0), (2.0, 0.0), (3.0, 3.2), (2.0, 6.4), (-2.0, 6.4), (-3.0, 3.2)]
        return [(-2.3, 0.0), (2.3, 0.0), (3.0, 1.7), (2.3, 3.4), (-2.3, 3.4), (-3.0, 1.7)]
    if shape == "round":
        return rounded_top(-3.0, 3.0, 6.4, 3.0) if big else rounded_top(-3.0, 3.0, 3.4, 1.4)
    return rect(-3.0, 3.0, 0.0, 6.4 if big else 3.4)


def shell_piece(tid, pid):
    shape, poly, c = SHELLS[tid]
    mb = MeshBuilder()
    if pid == "Window8x4":
        if shape in ("hex", "round"):
            # tre finestre piccole della forma della porta
            if shape == "hex":
                polys = [hexagon(yc, 2.1, 0.75) for yc in (-2.4, 0.0, 2.4)]
            else:
                polys = [sd.circle(yc, 2.1, 0.62, 48) for yc in (-2.4, 0.0, 2.4)]
            holes = [bounds(p) for p in polys]
            slab(mb, 4.0, holes)
            for p, o in zip(polys, holes):
                if shape == "hex":
                    shell_frame(mb, p, o, frame_w=0.14, fill="Body")
                else:
                    round_frame(mb, o.yc, 2.1, 0.62, o, ring_w=0.22, glow=0.1, glow_w=0.03, fill="Body")
                mb.prism(p, -0.01, 0.01, "Glass")
            return mb
        p = chamfer_all(-3.0, 3.0, 1.3, 2.9, 0.3) if shape == "chamfer" else rect(-3.0, 3.0, 1.3, 2.9)
        o = bounds(p)
        slab(mb, 4.0, [o])
        shell_frame(mb, p, o, frame_w=0.16, fill="Body")
        mb.prism(p, -0.01, 0.01, "Glass")
        return mb
    big = pid == "Gate8x8"
    if shape == "round" and pid in ("Door8x4", "SideDoor8x4"):
        yc = 0.0 if pid == "Door8x4" else SIDE_Y
        o = Opening(yc - ROUND_R, yc + ROUND_R, ROUND_ZC - ROUND_R, ROUND_ZC + ROUND_R)
        slab(mb, 4.0, [o])
        round_frame(mb, yc, ROUND_ZC, ROUND_R, o)
        return mb
    if pid in ("Door8x4", "SideDoor8x4"):
        p = poly if pid == "Door8x4" else shift(poly, SIDE_Y)
        frame_w, fill = (0.19 if tid == "SciFi06" else 0.2), "Frame"           # come la porta
    else:
        p = shell_gate(shape, c, big)
        frame_w = 0.32 if shape == "round" else (0.3 if big else 0.25)
        fill = "Body"
    o = bounds(p)
    slab(mb, 8.0 if big else 4.0, [o])
    shell_frame(mb, p, o, frame_w=frame_w, fill=fill)
    if tid == "SciFi05":
        lamps(mb, o)
    return mb


# ---------------------------------------------------------------- registro

BUILDERS = {"Security": security_piece, "GlassSliding": sliding_piece, "Shutter": shutter_piece,
            "Diagonal": diagonal_piece, "Vault": vault_piece, "Shell": shell_piece}


def build(tid, pid):
    """MeshBuilder del pezzo pid della serie della porta tid."""
    if pid not in OPENING_PIECES:
        return plain(pid)
    return BUILDERS[kind(tid)](tid, pid)


def blender_materials(tid):
    """Materiali di Blender della serie (anteprime e icone): quelli della porta più il vetro."""
    return sd.materials(Palette(tid))
