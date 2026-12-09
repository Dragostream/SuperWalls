"""Fondazioni e tetti di Super Walls (Blender 5.2): le forme del set del gioco con la veste degli stili.

Forme misurate sulle mesh del gioco (FModel, 9/12, asset_vanilla/fondazioni_tetti: solo per misure e render):
- fondazioni 8xN: scatola 8 x 8 x N; rampe: il lato alto a x = -4 (verticale, alto N), il piede a x = +4;
- rampe doppie: come le rampe, alte 2N; rovesciate: la rampa capovolta (piano sopra a N, il fondo inclinato);
- angolo di rampa in su (Ramp_UpCorner, mesh SM_ConcreteFoundation_Corner): z = N * min(1, (x + y + 8) / 8),
  mezzo quadrato inclinato e mezzo piano, piega sulla diagonale; in giù (Ramp_DownCorner, SM_ConcreteRamp_Corner):
  mezzo quadrato (y > x), z = N (y - x) / 8;
- quarter pipe 8x4: quarto di cerchio di raggio 4, basso a y = -4, in cima a y = 0, piano fino a y = +4;
  angolo interno: lo stesso profilo ruotato attorno all'asse verticale in (4, -4) (z = qp(r)), angolo esterno:
  ruotato attorno a (-4, 4) tra r = 4 (cima) e r = 8 (piede), pianta tagliata a r = 8; rovesciati (Down...):
  capovolti; intermedi 8xN: mezza fondazione 4 x 8, la fondazione senza il quarto di disco (4, -4) r 4 (angolo
  interno) e il quarto di disco (-4, 4) r 4 (angolo esterno, 4 x 4);
- tonde: concava 8x1 (anello) e convessa rovesciata 8x4;
- scale 8xN: gradini da 25 cm che salgono verso x = -4;
- tetti: lastra spessa 40 cm che scende da x = -4 (alta N) a x = +4 (0), gronda di 40 cm oltre il piede; piano,
  1, 2 e 4 m; angoli verso l'esterno (padiglione, min delle due falde) e verso l'interno (compluvio, max).

Ogni pezzo è un solido tra fondo e cima (funzioni di x, y) sopra una pianta; la veste dello stile aggiunge bordi,
fasce, profili e luci che seguono la cima. Tutto resta dentro gli 8 x 8 m della griglia (a 1 cm dal bordo), come
le fondazioni del gioco; il bordo rialzato di 3 cm, come quello delle fondazioni Ficsit, copre la cima delle pareti
messe sul bordo (niente sfarfallio).
"""
import math

from mathutils import Vector

import superwalls_mesh as sw
from superwalls_mesh import MeshBuilder, W

GAP = 0.0075      # distanza dal bordo della griglia: fianchi a 3,9925 m, fuori dai piani dei pezzi vicini (pareti 4,0,
                  # lastre dei tetti 3,995, tetti del gioco 3,99 e 4,01, gronde dei nostri tetti 3,985, blocchi 3,98)
QP_N = 10         # segmenti del quarto di cerchio
STEP = 0.25       # alzata dei gradini


def qp(t):
    """Profilo del quarter pipe: altezza a distanza t (0..4) dal piede."""
    t = max(0.0, min(4.0, t))
    return 4.0 - math.sqrt(max(0.0, 16.0 - t * t))


def _qp_samples():
    """Distanze dal piede che dividono l'arco in QP_N angoli uguali."""
    return [4.0 * math.sin(math.pi / 2 * i / QP_N) for i in range(QP_N + 1)]


def _signed_area(poly):
    return sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(poly, poly[1:] + poly[:1])) / 2


class Solid:
    """Solido tra bot(x, y) e top(x, y) sopra la pianta foot (antioraria). top_cells / bot_cells: poligoni 2D
    sui quali la cima / il fondo sono piani (insieme coprono la pianta, con i vertici sui punti della pianta)."""

    def __init__(self, foot, top, bot, top_cells=None, bot_cells=None, h=0.0, kind="foundation"):
        foot = [tuple(p) for p in foot]
        if _signed_area(foot) < 0:
            foot.reverse()
        self.foot, self.top, self.bot = foot, top, bot
        self.top_cells = top_cells or [foot]
        self.bot_cells = bot_cells or [foot]
        self.h, self.kind = h, kind

    def flipped(self, h):
        """Il solido capovolto (z -> h - z): rampe e quarter pipe rovesciati."""
        top, bot = self.top, self.bot
        return Solid(self.foot, lambda x, y: h - bot(x, y), lambda x, y: h - top(x, y),
                     self.bot_cells, self.top_cells, h, self.kind)

    def edges(self):
        n = len(self.foot)
        for i in range(n):
            yield i, self.foot[i], self.foot[(i + 1) % n]

    def height(self, p):
        return self.top(*p) - self.bot(*p)


def _outward(a, b):
    d = Vector((b[0] - a[0], b[1] - a[1]))
    return Vector((d.y, -d.x)).normalized()


def _vquad(mb, pa, pb, lo_a, lo_b, hi_b, hi_a, top_a, top_b, slot, hint, stripe):
    """Faccia verticale da pa a pb, quote lo..hi per estremo; con stripe=(d0, d1, slot) divisa in tre: la striscia
    luminosa tra top - d1 e top - d0 (a filo, non sporgente: niente fasce che entrano nel tetto vicino)."""
    if stripe:
        d0, d1, gs = stripe
        ga0, ga1, gb0, gb1 = top_a - d1, top_a - d0, top_b - d1, top_b - d0
        if lo_a < ga0 < ga1 < hi_a and lo_b < gb0 < gb1 < hi_b:
            mb.face([(*pa, lo_a), (*pb, lo_b), (*pb, gb0), (*pa, ga0)], slot, hint)
            mb.face([(*pa, ga0), (*pb, gb0), (*pb, gb1), (*pa, ga1)], gs, hint)
            mb.face([(*pa, ga1), (*pb, gb1), (*pb, hi_b), (*pa, hi_a)], slot, hint)
            return
    mb.face([(*pa, lo_a), (*pb, lo_b), (*pb, hi_b), (*pa, hi_a)], slot, hint)


def body(mb, s, slot="Body", side_slot=None, stripe=None, stripe_ok=None):
    """Cima, fondo e lati del solido. Lati smussati (tetti, s.bevel): smusso a 45° di ROOF_BEV sopra e sotto e
    faccia verticale a ROOF_OUT fuori dalla griglia; tra due lati smussati uno spigolo a 45° che non arriva
    all'angolo della griglia (tacca a V tra due tetti vicini, nessuna faccia in comune), e verso un lato con la
    gronda una testata obliqua che rientra di CAP_CUT. stripe: striscia luminosa sui lati (stripe_ok(a, b))."""
    for cell in s.top_cells:
        mb.face([(x, y, s.top(x, y)) for x, y in cell], slot, (0, 0, 1))
    for cell in s.bot_cells:
        mb.face([(x, y, s.bot(x, y)) for x, y in cell], slot, (0, 0, -1))
    bev = _bevelled(s)
    side = side_slot or slot
    E = list(s.edges())
    nE = len(E)
    c = ROOF_BEV

    def st(a, b):
        return stripe if (stripe and (stripe_ok is None or stripe_ok(a, b))) else None

    def outer(i):
        _, a, b = E[i]
        n = _outward(a, b)
        u = (Vector(b) - Vector(a)).normalized()
        ao = Vector(a) + n * ROOF_BEV + (Vector((0.0, 0.0)) if bev[i - 1] else u * CAP_CUT)
        bo = Vector(b) + n * ROOF_BEV - (Vector((0.0, 0.0)) if bev[(i + 1) % nE] else u * CAP_CUT)
        return (ao.x, ao.y), (bo.x, bo.y)

    for i, a, b in E:
        if getattr(s, "attached", None) and s.attached(a, b):
            continue                     # lato incollato a un altro solido (gronda sulla lastra): faccia interna
        n = _outward(a, b)
        if not bev[i]:
            _vquad(mb, a, b, s.bot(*a), s.bot(*b), s.top(*b), s.top(*a), s.top(*a), s.top(*b), side, (n.x, n.y, 0),
                   st(a, b) if s.height(a) >= 0.2 and s.height(b) >= 0.2 else None)
            continue
        j = (i + 1) % nE
        ao, bo = outer(i)
        At, Bt, Ab, Bb = (*a, s.top(*a)), (*b, s.top(*b)), (*a, s.bot(*a)), (*b, s.bot(*b))
        Aot, Bot = (*ao, s.top(*a) - c), (*bo, s.top(*b) - c)
        Aob, Bob = (*ao, s.bot(*a) + c), (*bo, s.bot(*b) + c)
        mb.face([At, Bt, Bot, Aot], side, (n.x, n.y, 1))
        _vquad(mb, ao, bo, s.bot(*a) + c, s.bot(*b) + c, s.top(*b) - c, s.top(*a) - c, s.top(*a), s.top(*b), side,
               (n.x, n.y, 0), st(a, b))
        mb.face([Ab, Bb, Bob, Aob], side, (n.x, n.y, -1))
        if not bev[i - 1]:
            mb.face([Ab, At, Aot, Aob], side, (a[0] - b[0], a[1] - b[1], 0))
        if not bev[j]:
            mb.face([Bb, Bt, Bot, Bob], side, (b[0] - a[0], b[1] - a[1], 0))
        else:                            # spigolo a 45° verso il lato smussato seguente
            _, b2, c2 = E[j]
            m = n + _outward(b2, c2)
            aoj, _ = outer(j)
            Ajt, Ajb = (*aoj, s.top(*b) - c), (*aoj, s.bot(*b) + c)
            mb.face([Bt, Bot, Ajt], side, (m.x, m.y, 1))
            mb.face([Bb, Ajb, Bob], side, (m.x, m.y, -1))
            _vquad(mb, bo, aoj, s.bot(*b) + c, s.bot(*b) + c, s.top(*b) - c, s.top(*b) - c, s.top(*b), s.top(*b),
                   side, (m.x, m.y, 0), st(a, b) and st(b2, c2))


def _bevelled(s):
    f = getattr(s, "bevel", None)
    return [bool(f and f(a, b)) for _, a, b in s.edges()]


def _mitre(foot, i, d):
    """Punto spostato di d verso l'interno (d < 0: verso l'esterno) al vertice i, con lo spigolo a 45°."""
    n = len(foot)
    p, a, b = Vector(foot[i]), Vector(foot[i - 1]), Vector(foot[(i + 1) % n])
    n1, n2 = _outward(foot[i - 1], foot[i]), _outward(foot[i], foot[(i + 1) % n])
    m = n1 + n2
    if m.length < 1e-6:
        m = n1
    m.normalize()
    c = max(m.dot(n1), 0.35)
    q = p - m * (d / c)
    return (q.x, q.y)


RIM_IN = 0.01     # il bordo rialzato parte 1 cm dentro il fianco e sale a 45°: vedi rim
RIM_LOW = 0.045   # il bordo non scende sotto questa quota (piede delle rampe): sopra il bordo di 3 cm del pezzo sotto
STRIP_LOW = 0.03  # i listelli si fermano dove la cima è più bassa (piede dei quarter pipe): sopra la griglia sotto
STRIP_END = 0.0125  # testate dei listelli interrotti da una piega o da una parte bassa, arretrate dalla piega
BAND_END = 0.0125   # testate delle fasce su un vertice che non è un angolo della griglia, arretrate lungo il lato


def rim(mb, s, w=0.1, r=0.03, slot="Trim", skip_low=0.05, ok=None):
    """Bordo rialzato sul perimetro della cima (largo w, alto r), che segue la cima; niente bordo dove la cima è
    a terra (piede delle rampe) né dove il suo filo interno è più basso di RIM_LOW: lì scenderebbe sul piano del
    bordo del pezzo sotto (rampe impilate). La faccia esterna parte RIM_IN dentro il fianco e sale a 45°."""
    foot = s.foot
    n = len(foot)
    _m, _o = _mitre, _outward
    base = [_m(foot, i, RIM_IN) for i in range(n)]
    outer = [_m(foot, i, RIM_IN + r) for i in range(n)]
    inner = [_m(foot, i, w) for i in range(n)]
    on = [(s.top(*a) > skip_low or s.top(*b) > skip_low) and (ok is None or ok(a, b)) for _, a, b in s.edges()]
    for i, a, b in s.edges():
        if not on[i]:
            continue
        j = (i + 1) % n
        a0, b0, ao, bo, ai, bi = base[i], base[j], outer[i], outer[j], inner[i], inner[j]
        nrm = _o(a, b)
        cut_a = cut_b = False
        # NEW: clip the rim where its inner line is lower than RIM_LOW (foot of 8x1/8x2 ramps and ramp corners)
        def at(t):
            return (a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t)
        def inner_top(t):
            c = at(t)
            return s.top(c[0] - nrm.x * w, c[1] - nrm.y * w)
        def solve(lo, hi):          # inner_top(lo) < RIM_LOW <= inner_top(hi)
            for _ in range(60):
                m = (lo + hi) / 2
                if inner_top(m) < RIM_LOW:
                    lo = m
                else:
                    hi = m
            return hi
        def pts(t):
            c = at(t)
            sh = lambda d: (c[0] - nrm.x * d, c[1] - nrm.y * d)
            return sh(RIM_IN), sh(RIM_IN + r), sh(w)
        if s.top(*ai) < RIM_LOW <= s.top(*bi):
            a0, ao, ai = pts(solve(0.0, 1.0)); cut_a = True
        elif s.top(*bi) < RIM_LOW <= s.top(*ai):
            # reversed: solve from b side
            lo, hi = 1.0, 0.0
            for _ in range(60):
                m = (lo + hi) / 2
                if inner_top(m) < RIM_LOW:
                    lo = m
                else:
                    hi = m
            b0, bo, bi = pts(hi); cut_b = True
        za0, zb0, zao, zbo = s.top(*a0), s.top(*b0), s.top(*ao), s.top(*bo)
        zai, zbi = s.top(*ai), s.top(*bi)
        A0, B0 = (a0[0], a0[1], za0), (b0[0], b0[1], zb0)
        A, B = (ao[0], ao[1], zao + r), (bo[0], bo[1], zbo + r)
        Ai, Bi = (ai[0], ai[1], zai + r), (bi[0], bi[1], zbi + r)
        mb.face([A, B, Bi, Ai], slot, (0, 0, 1))
        mb.face([A0, B0, B, A], slot, (nrm.x, nrm.y, 1))
        mb.face([(ai[0], ai[1], zai), (bi[0], bi[1], zbi), Bi, Ai], slot, (-nrm.x, -nrm.y, 0))
        if not on[i - 1] or cut_a:
            mb.face([A0, A, Ai, (ai[0], ai[1], zai)], slot, (a[0] - b[0], a[1] - b[1], 0))
        if not on[j] or cut_b:
            mb.face([B0, B, Bi, (bi[0], bi[1], zbi)], slot, (b[0] - a[0], b[1] - a[1], 0))




def band(mb, s, d0, d1, p, slot, base=False, min_h=None, ok=None, ext=0.0, follow=False):
    """Fascia sulle facce laterali, sporgente di p: tra d0 e d1 sotto la cima (o sopra il fondo con base=True).
    Solo sui lati alti abbastanza; gli spigoli tra lati consecutivi sono a 45°. Dove finisce, la testata sta
    BAND_END dentro il vertice (sulla linea dei 4 m di un quarter pipe starebbe sul fianco del pezzo vicino), o ext
    oltre il vertice se è un angolo della griglia o un tetto. Mai sul piano della cima o del fondo (SINK)."""
    foot = s.foot
    n = len(foot)
    need = (d1 + 0.05) if min_h is None else min_h
    _m, _o = _mitre, _outward

    def zs(q):
        if base:
            z0 = s.bot(*q)
            return z0 + max(d0, SINK), z0 + d1
        z1 = s.top(*q)
        return z1 - d1, z1 - max(d0, SINK)

    on = []
    for _, a, b in s.edges():
        good = s.height(a) >= need and s.height(b) >= need
        if base:
            good = good and abs(s.bot(*a)) < 1e-6 and abs(s.bot(*b)) < 1e-6
        on.append(good and (ok is None or ok(a, b)))
    outer = [_m(foot, i, -p) for i in range(n)]
    for i, a, b in s.edges():
        if not on[i]:
            continue
        j = (i + 1) % n
        uu = Vector((b[0] - a[0], b[1] - a[1])).normalized()
        # NEW: a cap on a vertex inside a side of the square (QP crest at the 4 m line) is pulled back by BAND_END
        ea = ext if (_grid_corner(a) or s.kind == "roof") else -BAND_END
        eb = ext if (_grid_corner(b) or s.kind == "roof") else -BAND_END
        if not on[i - 1]:
            a = (a[0] - uu.x * ea, a[1] - uu.y * ea)
        if not on[j]:
            b = (b[0] + uu.x * eb, b[1] + uu.y * eb)
        ao, bo = outer[i] if on[i - 1] else _shift(a, a, b, p), outer[j] if on[j] else _shift(b, a, b, p)
        nrm = _o(a, b)
        (la, ha), (lb, hb) = zs(a), zs(b)
        (lao, hao), (lbo, hbo) = (zs(ao), zs(bo)) if follow else (zs(a), zs(b))
        mb.face([(ao[0], ao[1], lao), (bo[0], bo[1], lbo), (bo[0], bo[1], hbo), (ao[0], ao[1], hao)], slot,
                (nrm.x, nrm.y, 0))
        mb.face([(a[0], a[1], ha), (b[0], b[1], hb), (bo[0], bo[1], hbo), (ao[0], ao[1], hao)], slot, (0, 0, 1))
        mb.face([(a[0], a[1], la), (b[0], b[1], lb), (bo[0], bo[1], lbo), (ao[0], ao[1], lao)], slot, (0, 0, -1))
        if not on[i - 1]:
            mb.face([(a[0], a[1], la), (ao[0], ao[1], lao), (ao[0], ao[1], hao), (a[0], a[1], ha)], slot,
                    (a[0] - b[0], a[1] - b[1], 0))
        if not on[j]:
            mb.face([(b[0], b[1], lb), (bo[0], bo[1], lbo), (bo[0], bo[1], hbo), (b[0], b[1], hb)], slot,
                    (b[0] - a[0], b[1] - a[1], 0))




def _shift(q, a, b, p):
    n = _outward(a, b)
    return (q[0] + n.x * p, q[1] + n.y * p)


def posts(mb, s, e=0.16, o=0.03, slot="Trim", min_h=0.3):
    """Profili verticali sugli spigoli della pianta (angoli di almeno 45°), dal fondo alla cima."""
    foot = s.foot
    n = len(foot)
    for i in range(n):
        p = foot[i]
        d1 = Vector(foot[i]) - Vector(foot[i - 1])
        d2 = Vector(foot[(i + 1) % n]) - Vector(foot[i])
        c = d1.normalized().dot(d2.normalized()) if d1.length > 1e-6 and d2.length > 1e-6 else 1.0
        if c > 0.71 or c < -0.71:
            continue          # quasi dritto, o punta acuta (tonda concava): il profilo starebbe sui lati del corpo
        if s.height(p) < min_h:
            continue
        u, v = -d1.normalized(), d2.normalized()        # lungo i due lati, verso l'interno della pianta
        n1, n2 = _outward(foot[i - 1], foot[i]), _outward(foot[i], foot[(i + 1) % n])
        q = Vector(p) + (n1 + n2) * o
        corners = [q, q + u * (e + o), q + u * (e + o) + v * (e + o), q + v * (e + o)]
        z0, z1 = s.bot(*p) + SINK, s.top(*p) - SINK        # fuori dai piani di cima e fondo: vedi band
        _column(mb, [(c.x, c.y) for c in corners], z0, z1, slot)


def _column(mb, poly, z0, z1, slot):
    poly = poly if _signed_area(poly) > 0 else poly[::-1]
    c = Vector((sum(x for x, _ in poly) / len(poly), sum(y for _, y in poly) / len(poly)))
    for a, b in zip(poly, poly[1:] + poly[:1]):
        mid = (Vector(a) + Vector(b)) / 2 - c
        mb.face([(a[0], a[1], z0), (b[0], b[1], z0), (b[0], b[1], z1), (a[0], a[1], z1)], slot, (mid.x, mid.y, 0))
    mb.face([(x, y, z1) for x, y in poly], slot, (0, 0, 1))
    mb.face([(x, y, z0) for x, y in poly], slot, (0, 0, -1))


def _cross_ts(s, p, q):
    """Parametri (0..1) del segmento p-q dove attraversa i bordi delle celle della cima (pieghe)."""
    ts = {0.0, 1.0}
    px, py = p
    dx, dy = q[0] - px, q[1] - py
    for cell in s.top_cells:
        for a, b in zip(cell, cell[1:] + cell[:1]):
            ex, ey = b[0] - a[0], b[1] - a[1]
            den = dx * ey - dy * ex
            if abs(den) < 1e-12:
                continue
            t = ((a[0] - px) * ey - (a[1] - py) * ex) / den
            u = ((a[0] - px) * dy - (a[1] - py) * dx) / den
            if 1e-6 < t < 1 - 1e-6 and -1e-6 <= u <= 1 + 1e-6:
                ts.add(round(t, 9))
    return sorted(ts)


def strip(mb, s, p, q, w, r, slot, n=1):
    """Listello largo w e alto r sulla cima, da p a q (2D), che segue le pieghe della cima. Niente listello dove la
    cima è quasi verticale (_steep_ok) o più bassa di STRIP_LOW (piede dei quarter pipe: scenderebbe sulla griglia
    del pezzo sotto); le testate dove il listello si interrompe arretrano di STRIP_END."""
    d0 = Vector((q[0] - p[0], q[1] - p[1]))
    if d0.length < 1e-6:
        return
    sd = Vector((-d0.y, d0.x)).normalized() * (w / 2)
    P2, Q2 = (p[0] + sd.x, p[1] + sd.y), (q[0] + sd.x, q[1] + sd.y)
    P3, Q3 = (p[0] - sd.x, p[1] - sd.y), (q[0] - sd.x, q[1] - sd.y)
    ts = sorted(set(_cross_ts(s, p, q)) | set(_cross_ts(s, P2, Q2)) | set(_cross_ts(s, P3, Q3)))
    if n > 1:
        ts = sorted(set(ts) | {i / n for i in range(n + 1)})
    # NEW: also where the top (centre and both edges of the strip) crosses STRIP_LOW
    ts = sorted(set(ts) | _cross_low(s, p, q, ts) | _cross_low(s, P2, Q2, ts) | _cross_low(s, P3, Q3, ts))
    d = Vector((q[0] - p[0], q[1] - p[1]))
    L_ = d.length
    du = d / L_
    side = Vector((-d.y, d.x)).normalized() * (w / 2)
    pts = [Vector(p) + d * t for t in ts]
    def low_ok(k):
        a, b = pts[k], pts[k + 1]
        for c in (a + side, a - side, b + side, b - side):
            if s.top(c.x, c.y) < STRIP_LOW - 1e-7:
                return False
        return True
    keep = [_steep_ok(s, (pts[k] + pts[k + 1]) / 2, r) and low_ok(k) for k in range(len(pts) - 1)]
    # NEW: runs of kept segments; ends cut by a dropped segment pulled back by STRIP_END
    runs, k = [], 0
    while k < len(keep):
        if keep[k]:
            k0 = k
            while k + 1 < len(keep) and keep[k + 1]:
                k += 1
            runs.append((k0, k))
        k += 1
    for k0, k1 in runs:
        rp = [Vector(v) for v in pts[k0:k1 + 2]]
        if k0 > 0:
            rp[0] = rp[0] + du * STRIP_END
        if k1 + 1 < len(pts) - 1:
            rp[-1] = rp[-1] - du * STRIP_END
        # drop segments that the pull-back turned over
        if len(rp) >= 2 and (rp[1] - rp[0]).dot(du) <= 1e-6:
            rp = rp[1:]
            rp[0] = Vector(pts[k0 + 1]) + du * STRIP_END
        if len(rp) >= 2 and (rp[-1] - rp[-2]).dot(du) <= 1e-6:
            rp = rp[:-1]
            rp[-1] = rp[-1] - du * STRIP_END
        if len(rp) < 2 or (rp[-1] - rp[0]).dot(du) <= 1e-6:
            continue
        L = [(v.x + side.x, v.y + side.y) for v in rp]
        R = [(v.x - side.x, v.y - side.y) for v in rp]
        for m in range(len(rp) - 1):
            l0, l1, r0, r1 = L[m], L[m + 1], R[m], R[m + 1]
            zl0, zl1, zr0, zr1 = (s.top(*l0), s.top(*l1), s.top(*r0), s.top(*r1))
            mb.face([(r0[0], r0[1], zr0 + r), (r1[0], r1[1], zr1 + r), (l1[0], l1[1], zl1 + r), (l0[0], l0[1], zl0 + r)],
                    slot, (0, 0, 1))
            mb.face([(l0[0], l0[1], zl0), (l1[0], l1[1], zl1), (l1[0], l1[1], zl1 + r), (l0[0], l0[1], zl0 + r)],
                    slot, (side.x, side.y, 0))
            mb.face([(r0[0], r0[1], zr0), (r1[0], r1[1], zr1), (r1[0], r1[1], zr1 + r), (r0[0], r0[1], zr0 + r)],
                    slot, (-side.x, -side.y, 0))
        for v, sgn in ((0, -1), (len(rp) - 1, 1)):
            l, rr = L[v], R[v]
            mb.face([(l[0], l[1], s.top(*l)), (rr[0], rr[1], s.top(*rr)), (rr[0], rr[1], s.top(*rr) + r),
                     (l[0], l[1], s.top(*l) + r)], slot, (d.x * sgn, d.y * sgn, 0))




def _cross_low(s, p, q, ts):
    """Parameters where s.top along p-q crosses STRIP_LOW (inside each fold interval: top linear there)."""
    out = set()
    f = lambda t: s.top(p[0] + (q[0] - p[0]) * t, p[1] + (q[1] - p[1]) * t) - STRIP_LOW   # noqa: E731
    for t0, t1 in zip(ts, ts[1:]):
        f0, f1 = f(t0), f(t1)
        if (f0 < 0) != (f1 < 0):
            lo, hi = (t0, t1) if f0 < 0 else (t1, t0)
            for _ in range(60):
                m = (lo + hi) / 2
                if f(m) < 0:
                    lo = m
                else:
                    hi = m
            out.add(round(hi, 12))
    return out




def _grid_corner(p):
    return abs(abs(p[0]) - W) < 1e-6 and abs(abs(p[1]) - W) < 1e-6




def _steep_ok(s, c, r, e=0.01):
    gx = (s.top(c.x + e, c.y) - s.top(c.x - e, c.y)) / (2 * e)
    gy = (s.top(c.x, c.y + e) - s.top(c.x, c.y - e)) / (2 * e)
    return r / math.sqrt(1 + gx * gx + gy * gy) > 0.006


def _inside(s, x, y):
    poly = s.foot
    c = False
    for a, b in zip(poly, poly[1:] + poly[:1]):
        if (a[1] > y) != (b[1] > y):
            xi = a[0] + (y - a[1]) * (b[0] - a[0]) / (b[1] - a[1])
            if x < xi:
                c = not c
    return c


def grid(mb, s, every, w, r, slot, inset=0.25):
    """Listelli sulla cima ogni 'every' metri nei due sensi, tagliati alla pianta (vetro: telaio dei pannelli)."""
    k = W - inset
    for c in [i * every - W for i in range(1, int(2 * W / every))]:
        for p, q in (((c, -k), (c, k)), ((-k, c), (k, c))):
            ts = [i / 64 for i in range(65)]
            run = []
            for t in ts + [2.0]:
                if t <= 1.0:
                    x, y = p[0] + (q[0] - p[0]) * t, p[1] + (q[1] - p[1]) * t
                    ok = _inside(s, x, y) and all(_inside(s, x + dx, y + dy) for dx, dy in
                                                  ((inset, 0), (-inset, 0), (0, inset), (0, -inset)))
                else:
                    ok = False
                if ok:
                    run.append((x, y))
                elif len(run) > 1:
                    strip(mb, s, run[0], run[-1], w, r, slot)
                    run = []
                else:
                    run = []


# ---------------------------------------------------------------- forme

def _square():
    return [(-W, -W), (W, -W), (W, W), (-W, W)]


def foundation(h):
    return Solid(_square(), lambda x, y: h, lambda x, y: 0.0, h=h)


def ramp(h):
    return Solid(_square(), lambda x, y: h * (W - x) / (2 * W), lambda x, y: 0.0, h=h, kind="ramp")


def double_ramp(h):
    """Rampa doppia del gioco (Build_RampDouble): due rampe 8xN, una capovolta sotto l'altra, cioè una lastra
    inclinata spessa h in verticale; la cima scende da 2h (x = -4) a h (x = +4), il fondo da h a 0."""
    bot = lambda x, y: h * (W - x) / (2 * W)              # noqa: E731
    return Solid(_square(), lambda x, y: bot(x, y) + h, bot, h=2 * h, kind="ramp")


def up_corner(h):
    top = lambda x, y: h * min(1.0, (x + y + 2 * W) / (2 * W))      # noqa: E731
    cells = [[(-W, -W), (W, -W), (-W, W)], [(W, -W), (W, W), (-W, W)]]
    return Solid(_square(), top, lambda x, y: 0.0, cells, h=h)


def down_corner(h):
    foot = [(-W, -W), (W, W), (-W, W)]
    return Solid(foot, lambda x, y: max(0.0, h * (y - x) / (2 * W)), lambda x, y: 0.0, h=h, kind="ramp")


def stairs(h):
    """Gradini da STEP che salgono verso x = -4: la cima è a gradini (celle piane, una per gradino)."""
    n = max(1, round(h / STEP))
    run = 2 * W / n
    xs = [W - run * k for k in range(n + 1)]          # bordi dei gradini, dal piede alla cima

    def top(x, y):
        k = min(n, max(1, math.ceil((W - x) / run - 1e-9)))
        return h * k / n + (SINK if k < n else 0.0)

    # la cima a gradini si fa con le facce dei gradini: pianta e celle servono a fondo e lati
    s = Solid(_square(), top, lambda x, y: 0.0, h=h, kind="stairs")
    s.xs = xs
    return s


def stairs_body(mb, s, slot="Body"):
    n = len(s.xs) - 1
    h = s.h
    for k in range(n):
        x1, x0 = s.xs[k], s.xs[k + 1]          # x1 > x0
        # pedate SINK sopra i multipli di 25 cm (davanzali, cime delle pareti); l'ultima la alza sink_flat
        z = h * (k + 1) / n + (SINK if k + 1 < n else 0.0)
        zp = h * k / n + (SINK if k > 0 else 0.0)
        mb.face([(x0, -W, z), (x1, -W, z), (x1, W, z), (x0, W, z)], slot, (0, 0, 1))       # pedata
        mb.face([(x1, -W, zp), (x1, W, zp), (x1, W, z), (x1, -W, z)], slot, (1, 0, 0))     # alzata
        for y, sg in ((-W, -1), (W, 1)):
            mb.face([(x0, y, 0.0), (x1, y, 0.0), (x1, y, z), (x0, y, z)], slot, (0, sg, 0))
    mb.face([(-W, -W, 0.0), (-W, W, 0.0), (-W, W, h), (-W, -W, h)], slot, (-1, 0, 0))
    mb.face([(-W, -W, 0.0), (W, -W, 0.0), (W, W, 0.0), (-W, W, 0.0)], slot, (0, 0, -1))


def quarter_pipe():
    ts = _qp_samples()
    ys = [-W + t for t in ts]                           # da -4 (piede) a 0 (cima)
    foot = [(-W, -W), (W, -W)] + [(W, y) for y in ys[1:]] + [(W, W), (-W, W)] + [(-W, y) for y in ys[::-1][:-1]]
    top = lambda x, y: qp(y + W) if y < 0 else 4.0      # noqa: E731
    cells = [[(-W, ys[i]), (W, ys[i]), (W, ys[i + 1]), (-W, ys[i + 1])] for i in range(len(ys) - 1)]
    cells.append([(-W, 0.0), (W, 0.0), (W, W), (-W, W)])
    return Solid(foot, top, lambda x, y: 0.0, cells, [foot], h=4.0, kind="qp")


def _polar_cells(axis, r0, r1, a0, a1, nr, na, rs=None):
    rs = rs or [r0 + (r1 - r0) * i / nr for i in range(nr + 1)]
    angs = [a0 + (a1 - a0) * j / na for j in range(na + 1)]
    P = lambda r, a: (axis[0] + r * math.cos(a), axis[1] + r * math.sin(a))     # noqa: E731
    cells = []
    for i in range(len(rs) - 1):
        for j in range(na):
            p00, p01 = P(rs[i], angs[j]), P(rs[i], angs[j + 1])
            p10, p11 = P(rs[i + 1], angs[j]), P(rs[i + 1], angs[j + 1])
            if rs[i] < 1e-9:
                cells.append([p00, p10, p11])
            else:
                cells.append([p00, p10, p11])
                cells.append([p00, p11, p01])
    return cells, rs, angs, P


def qp_in_corner():
    """Angolo interno: profilo ruotato attorno a (4, -4); z = qp(r) fino a r = 4, poi piano a 4."""
    axis = (W, -W)
    ts = _qp_samples()
    cells, rs, angs, P = _polar_cells(axis, 0, 4, math.pi, math.pi / 2, 0, QP_N, rs=ts)
    arc = [P(4.0, a) for a in angs]                    # da (0, -4) a (4, 0)
    flat = [(-W, -W)] + arc + [(W, W), (-W, W)]
    foot = [(-W, -W)] + [P(r, math.pi) for r in ts[::-1]][:-1] + [axis] + [P(r, math.pi / 2) for r in ts[1:]] + \
        [(W, W), (-W, W)]

    def top(x, y):
        return qp(math.hypot(x - axis[0], y - axis[1]))

    return Solid(foot, top, lambda x, y: 0.0, cells + [flat], [foot], h=4.0, kind="qp")


def qp_out_corner():
    """Angolo esterno: ruotato attorno a (-4, 4): piano a 4 fino a r = 4, curva fino a r = 8 (pianta tagliata)."""
    axis = (-W, W)
    ts = _qp_samples()
    rs = [8.0 - t for t in ts[::-1]]                   # da 4 a 8
    cells, rs, angs, P = _polar_cells(axis, 4, 8, -math.pi / 2, 0.0, 0, QP_N, rs=rs)
    flat = [axis] + [P(4.0, a) for a in angs]
    foot = [axis] + [P(r, -math.pi / 2) for r in rs] + [P(8.0, a) for a in angs[1:]] + \
        [P(r, 0.0) for r in rs[::-1][1:]]

    def top(x, y):
        return qp(8.0 - math.hypot(x - axis[0], y - axis[1]))

    return Solid(foot, top, lambda x, y: 0.0, cells + [flat], [foot], h=4.0, kind="qp")


def qp_middle(h):
    k = W / 2
    return Solid([(-k, -W), (k, -W), (k, W), (-k, W)], lambda x, y: h, lambda x, y: 0.0, h=h)


def qp_middle_in(h):
    axis = (W, -W)
    arc = [(axis[0] + 4 * math.cos(a), axis[1] + 4 * math.sin(a))
           for a in [math.pi - math.pi / 2 * j / QP_N for j in range(QP_N + 1)]]
    return Solid([(-W, -W)] + arc + [(W, W), (-W, W)], lambda x, y: h, lambda x, y: 0.0, h=h)


def qp_middle_out(h):
    axis = (-W, W)
    arc = [(axis[0] + 4 * math.cos(a), axis[1] + 4 * math.sin(a))
           for a in [-math.pi / 2 + math.pi / 2 * j / QP_N for j in range(QP_N + 1)]]
    return Solid([axis] + arc, lambda x, y: h, lambda x, y: 0.0, h=h)


CONCAVE_R = 8.3   # misurato sulla mesh del gioco: il bordo curvo è un arco attorno a (4, -4)


def concave_round(h):
    """Tonda concava 8x1: il quadrato senza il disco di raggio 8,3 attorno a (4, -4) (resta la fascia curva
    verso l'angolo (-4, 4))."""
    axis = (W, -W)
    # l'arco entra dal lato x = -4 e esce dal lato y = +4
    a_left = math.pi - math.acos(2 * W / CONCAVE_R)          # punto su x = -4
    a_top = math.pi - math.asin(2 * W / CONCAVE_R)           # punto su y = +4
    angs = [a_left + (a_top - a_left) * j / (2 * QP_N) for j in range(2 * QP_N + 1)]
    arc = [(axis[0] + CONCAVE_R * math.cos(t), axis[1] + CONCAVE_R * math.sin(t)) for t in angs]
    foot = [(-W, W)] + arc
    return Solid(foot, lambda x, y: h, lambda x, y: 0.0, h=h)


# fondo curvo della convessa rovesciata (x, z), misurato sulla mesh del gioco
CONVEX = [(-4.0, 0.0), (-3.96, 0.25), (-3.87, 0.5), (-3.74, 0.75), (-3.58, 0.99), (-3.39, 1.23), (-3.18, 1.46),
          (-2.94, 1.68), (-2.67, 1.9), (-2.38, 2.11), (-2.07, 2.31), (-1.74, 2.5), (-1.39, 2.69), (-1.02, 2.86),
          (-0.63, 3.03), (-0.23, 3.18), (0.19, 3.32), (0.63, 3.45), (1.08, 3.57), (1.54, 3.68), (2.01, 3.78),
          (2.5, 3.85), (3.0, 3.92), (3.5, 3.97), (4.0, 4.0)]


def convex_inverted():
    """Convessa rovesciata 8x4: piano sopra a 4, il fondo curvo sale da (x = -4, z = 0) a (x = 4, z = 4)."""
    xs = [x for x, _ in CONVEX]

    def bot(x, y):
        for (x0, z0), (x1, z1) in zip(CONVEX, CONVEX[1:]):
            if x <= x1 + 1e-9:
                return z0 + (z1 - z0) * (x - x0) / (x1 - x0)
        return 4.0

    foot = [(x, -W) for x in xs] + [(x, W) for x in xs[::-1]]
    cells = [[(xs[i], -W), (xs[i + 1], -W), (xs[i + 1], W), (xs[i], W)] for i in range(len(xs) - 1)]
    return Solid(foot, lambda x, y: 4.0, bot, [foot], cells, h=4.0)


# ---------------------------------------------------------------- tetti

ROOF_T = 0.2      # metà spessore verticale della lastra
ROOF_T_FLAT = 0.1925   # tetto piano: cima e fondo fuori dalla griglia dei 5 cm (sotto -0,20 coinciderebbe con la
                       # pensilina del cancello Modern, sopra +0,23 il bordo del vetro col fondo delle finestre)
ROOF_OUT = 0.025  # i lati senza gronda escono di 2,5 cm dalla griglia (a metà altezza) ...
ROOF_BEV = 0.04   # ... con uno smusso a 45° di 4 cm sopra e sotto: due tetti affiancati si sovrappongono di 5 cm
                  # senza fessure, e nella sovrapposizione hanno smussi specchiati (piani diversi), mai facce in comune.
                  # Il filo esterno a 4,025 sta lontano dalle testate delle grondaie del gioco (4,005, 4,015) e dai
                  # fianchi dei blocchi (4,02); la pianta resta a W + ROOF_OUT - ROOF_BEV = 3,985
CAP_CUT = 0.01    # testata del lato smussato verso la gronda: obliqua, rientra di 1 cm (non sul piano x = ge)
ROOF_STRIPE = (0.155, 0.225, "Glow")   # striscia luminosa dei tetti, a filo sui lati
EAVE = 0.4        # gronda oltre il piede
EAVE_IN = 0.01    # la gronda è più sottile (sopra e sotto) e più stretta (ai lati) della lastra di 1 cm
ROOF_GAP = 0.005  # il lato con la gronda sta 5 mm dentro la griglia: a filo coinciderebbe con i
                  # fianchi delle fondazioni del gioco (a ±4 m) quando il tetto è posato su una fondazione
EAVE_TAPER = 0.01 # le testate della gronda sono oblique: si stringe di 1 cm dalla lastra al filo esterno. Due tetti
                  # a V (gronde una nell'altra) o padiglioni affiancati hanno le testate specchiate, quindi mai sullo
                  # stesso piano; e una testata obliqua non coincide con nessun fianco o parete della griglia


def roof_gap(glow):
    return ROOF_GAP              # la striscia luminosa è a filo dei lati (body): nessuno spazio in più


def _eave(foot, cells, top, bot):
    """Gronda: un solido a parte, rientrato di EAVE_IN rispetto alla lastra. Due tetti in fila (o a V) mettono la
    gronda dentro il tetto vicino: se avesse la stessa cima, lo stesso fondo e gli stessi fianchi della lastra
    starebbe sui piani del vicino e sfarfallerebbe."""
    e = Solid(foot, lambda x, y: top(x, y) - EAVE_IN, lambda x, y: bot(x, y) + EAVE_IN, cells, cells, kind="roof")
    # i lati sul bordo della lastra non si disegnano: starebbero sul piano del fianco del tetto vicino
    inside = lambda p: abs(p[0]) <= W + 1e-9 and abs(p[1]) <= W + 1e-9     # noqa: E731
    e.attached = lambda a, b: inside(a) and inside(b)
    return e


def _in_poly(poly, p):
    x, y, c = p[0], p[1], False
    for (x0, y0), (x1, y1) in zip(poly, poly[1:] + poly[:1]):
        if (y0 > y) != (y1 > y) and x < x0 + (y - y0) * (x1 - x0) / (y1 - y0):
            c = not c
    return c


def roof_outer(s):
    """Lati di lastra e gronde che stanno sul contorno del tetto (fuori nessun altro pezzo del tetto): solo lì
    vanno la fascia luminosa e il bordo del vetro."""
    feet = [s.foot] + [e.foot for e in s.eaves]

    def ok(a, b):
        n = _outward(a, b)
        q = ((a[0] + b[0]) / 2 + n.x * 1e-3, (a[1] + b[1]) / 2 + n.y * 1e-3)
        return not any(_in_poly(f, q) for f in feet)
    return ok


def roof(h, g=None):
    line = lambda x: h * (W - x) / (2 * W)               # noqa: E731
    tt = ROOF_T if h > 0 else ROOF_T_FLAT
    top = lambda x, y: line(x) + tt                       # noqa: E731
    bot = lambda x, y: line(x) - tt                       # noqa: E731
    ge = W - (ROOF_GAP if g is None else g)               # lato con la gronda: 5 mm dentro la griglia
    gb = W + ROOF_OUT - ROOF_BEV                          # lati smussati: la pianta, il filo esterno è a W + ROOF_OUT
    x1 = ge if h > 0 else gb
    s = Solid([(-gb, -gb), (x1, -gb), (x1, gb), (-gb, gb)], top, bot, h=h, kind="roof")
    s.bevel = lambda a, b: not (h > 0 and abs(a[0] - x1) < 1e-9 and abs(b[0] - x1) < 1e-9)
    s.eaves = []
    if h > 0:
        k, t = gb - EAVE_IN, EAVE_TAPER       # più stretta della lastra, testate oblique
        s.eaves.append(_eave([(ge, -k), (W + EAVE, -k + t), (W + EAVE, k - t), (ge, k)], None, top, bot))
    return s


def roof_corner(h, outward, g=None):
    """outward: padiglione (falde verso +x e -y, min) con la gronda sui due lati bassi; altrimenti compluvio
    (max), senza gronda."""
    lx = lambda x: h * (W - x) / (2 * W)                 # noqa: E731
    ly = lambda y: h * (y + W) / (2 * W)                 # noqa: E731
    f = min if outward else max
    top = lambda x, y: f(lx(x), ly(y)) + ROOF_T           # noqa: E731
    bot = lambda x, y: f(lx(x), ly(y)) - ROOF_T           # noqa: E731
    ge = W - (ROOF_GAP if g is None else g)               # lati con la gronda (+x, -y del padiglione)
    gb = W + ROOF_OUT - ROOF_BEV                          # lati smussati
    x1, y0 = (ge, -ge) if outward else (gb, -gb)
    # la piega x + y = 0 passa per (-gb, gb) e (x1, y0)
    cells = [[(-gb, y0), (x1, y0), (-gb, gb)], [(x1, y0), (x1, gb), (-gb, gb)]]
    s = Solid([(-gb, y0), (x1, y0), (x1, gb), (-gb, gb)], top, bot, cells, cells, h=h, kind="roof")
    eave_edge = lambda a, b: outward and ((abs(a[0] - x1) < 1e-9 and abs(b[0] - x1) < 1e-9) or      # noqa: E731
                                         (abs(a[1] - y0) < 1e-9 and abs(b[1] - y0) < 1e-9))
    s.bevel = lambda a, b: not eave_edge(a, b)
    s.eaves = []
    if outward:
        e, k, t = EAVE, gb - EAVE_IN, EAVE_TAPER
        ec = e - EAVE_IN
        # Due strisce (lungo +x, falda lx; lungo -y, falda ly) unite sulla piega x + y = 0 fino all'angolo della
        # griglia (W, -W), e il quadrato dell'angolo fuori dalla griglia, più sottile di un altro EAVE_IN (accanto a
        # un altro tetto entra nella gronda del vicino, che ha lo spessore delle nostre strisce) e con le facce
        # esterne EAVE_IN dentro la linea di gronda (dentro la striscia di un vicino sulla stessa linea).
        # Strisce e quadrato non si toccano: tra loro c'è una tacca a V. La testata della striscia va dall'angolo
        # della griglia a 1 cm dentro la griglia sul filo esterno, il fianco del quadrato a 2 cm fuori: due
        # padiglioni a V non hanno strisce o quadrati sovrapposti sullo stesso piano, e le facce della tacca sono
        # oblique (nessuna sul piano della griglia, dove stanno fianchi di fondazioni, pareti e tetti del gioco).
        s1 = _eave([(ge, -ge), (W, -W), (W + e, -W + t), (W + e, k - t), (ge, k)], None, top, bot)
        s2 = _eave([(-k, -ge), (ge, -ge), (W, -W), (W - t, -W - e), (-k + t, -W - e)], None, top, bot)
        diag = lambda a, b: abs(a[0] + a[1]) < 1e-9 and abs(b[0] + b[1]) < 1e-9          # noqa: E731
        in1, in2 = s1.attached, s2.attached
        s1.attached = lambda a, b: in1(a, b) or diag(a, b)
        s2.attached = lambda a, b: in2(a, b) or diag(a, b)
        q = 2 * t * ec / e
        P0, P1, P2, P3 = (W, -W), (W + ec, -W - q), (W + ec, -W - ec), (W + q, -W - ec)
        corner = _eave([P0, P3, P2, P1], [[P0, P2, P1], [P0, P3, P2]],
                       lambda x, y: top(x, y) - EAVE_IN, lambda x, y: bot(x, y) + EAVE_IN)
        corner.attached = lambda a, b: False
        s.eaves += [s1, s2, corner]
    return s


# ---------------------------------------------------------------- catalogo

def _p(pid, it, make, h, cls="Foundation", xf=None):
    """xf: trasformazione rigida della mesh finita (vestita) nel sistema del pezzo del gioco: "mirror_x" (x -> -x),
    "rot90" ((x, y) -> (-y, x)), "rot180", "shift_qp_out" (il quarto di disco al centro di un pezzo 4 x 4)."""
    return dict(id=pid, it=it, make=make, h=h, cls=cls, xf=xf)


FOUNDATIONS = []
for n in (1, 2, 4):
    FOUNDATIONS += [
        _p(f"Foundation8x{n}", f"Fondazione 8×{n}", lambda n=n: foundation(n), n),
        _p(f"Ramp8x{n}", f"Rampa 8×{n}", lambda n=n: ramp(n), n, "Ramp"),
        # rovesciata del gioco: la rampa girata di 180° attorno a Y (spessa verso +x, sopra piana)
        _p(f"InvRamp8x{n}", f"Rampa rovesciata 8×{n}", lambda n=n: ramp(n).flipped(n), n, "Ramp", "mirror_x"),
        _p(f"DoubleRamp8x{n}", f"Rampa doppia 8×{n}", lambda n=n: double_ramp(n), 2 * n, "RampDouble"),
        # Ramp_UpCorner del gioco: la mesh a triangolo (SM_ConcreteRamp_Corner) girata di -90° in Unreal;
        # Ramp_DownCorner: il quadrato piegato (SM_ConcreteFoundation_Corner) così com'è
        _p(f"UpCorner8x{n}", f"Angolo di rampa in su 8×{n}", lambda n=n: down_corner(n), n, "Corner", "rot90"),
        _p(f"DownCorner8x{n}", f"Angolo di rampa in giù 8×{n}", lambda n=n: up_corner(n), n, "Corner"),
        _p(f"InvUpCorner8x{n}", f"Angolo rovesciato in su 8×{n}", lambda n=n: down_corner(n).flipped(n), n, "Corner"),
        _p(f"InvDownCorner8x{n}", f"Angolo rovesciato in giù 8×{n}", lambda n=n: up_corner(n).flipped(n), n,
           "Corner"),
        _p(f"Stairs8x{n}", f"Scale 8×{n}", lambda n=n: stairs(n), n, "Ramp"),
        _p(f"QPMiddle8x{n}", f"Quarter pipe intermedio 8×{n}", lambda n=n: qp_middle(n), n),
        _p(f"QPMiddleIn8x{n}", f"Quarter pipe intermedio angolo interno 8×{n}", lambda n=n: qp_middle_in(n), n),
        _p(f"QPMiddleOut4x{n}", f"Quarter pipe intermedio angolo esterno 4×{n}", lambda n=n: qp_middle_out(n), n,
           xf="shift_qp_out"),
    ]
FOUNDATIONS += [
    _p("QuarterPipe8x4", "Quarter pipe 8×4", quarter_pipe, 4),
    _p("QPInCorner8x4", "Quarter pipe angolo interno 8×4", qp_in_corner, 4),
    _p("QPOutCorner8x4", "Quarter pipe angolo esterno 8×4", qp_out_corner, 4),
    _p("InvQuarterPipe8x4", "Quarter pipe rovesciato 8×4", lambda: quarter_pipe().flipped(4), 4),
    _p("InvQPInCorner8x4", "Quarter pipe rovesciato angolo interno 8×4", lambda: qp_in_corner().flipped(4), 4),
    _p("InvQPOutCorner8x4", "Quarter pipe rovesciato angolo esterno 8×4", lambda: qp_out_corner().flipped(4), 4),
    _p("ConcaveRound8x1", "Fondazione tonda concava 8×1", lambda: concave_round(1), 1),
    _p("InvConvexRound8x4", "Fondazione tonda convessa rovesciata 8×4", convex_inverted, 4),
]
ROOFS = [_p("RoofFlat", "Tetto piano", lambda g=None: roof(0.0, g), 0, "Roof")]
for r in (1, 2, 4):
    ROOFS += [
        _p(f"Roof{r}m", f"Tetto {r} m", lambda g=None, r=r: roof(float(r), g), r, "Roof"),
        # angolo esterno del gioco: la mesh girata di 180° nel Blueprint
        _p(f"RoofOut{r}m", f"Tetto {r} m angolo esterno", lambda g=None, r=r: roof_corner(float(r), True, g), r, "RoofCorner",
           "rot180"),
        _p(f"RoofIn{r}m", f"Tetto {r} m angolo interno", lambda g=None, r=r: roof_corner(float(r), False, g), r, "RoofCorner"),
    ]
PIECES = FOUNDATIONS + ROOFS
PIECE = {p["id"]: p for p in PIECES}


# ---------------------------------------------------------------- veste degli stili

def _fit(mb, margin):
    """Tutto dentro la griglia: scala in pianta perché nulla superi W - GAP (gronde dei tetti escluse)."""
    ext = max(max(abs(v.x) for v in mb.verts), max(abs(v.y) for v in mb.verts))
    lim = W - GAP
    if ext > lim and ext < W + 0.3:
        k = lim / ext
        mb.verts = [Vector((v.x * k, v.y * k, v.z)) for v in mb.verts]
    return mb


def dress_foundation(mb, s, style, stairs_mode=False):
    glow = style in ("Cyberpunk", "Futuristic")
    if style == "Glass":
        body(mb, s, "Glass") if not stairs_mode else stairs_body(mb, s, "Glass")
        posts(mb, s, e=0.12, o=0.0, slot="Body")
        # quote delle fasce fuori dai piani di architravi, davanzali e pensiline delle pareti (modulo 1 m) e delle
        # grondaie dei tetti del gioco: vedi PROGETTO-SuperWalls.md, punto 9
        band(mb, s, 0.0, 0.116, 0.0, "Body", min_h=0.2)
        band(mb, s, 0.0, 0.1165, 0.0, "Body", base=True, min_h=0.3)
        if not stairs_mode:
            rim(mb, s, 0.11, 0.03, "Body")      # non 0,12 come i profili: la faccia interna starebbe sul loro piano
            grid(mb, s, 2.0, 0.08, 0.0165, "Body")
        return
    body(mb, s, "Body") if not stairs_mode else stairs_body(mb, s, "Body")
    if not stairs_mode:
        rim(mb, s, 0.1 if style not in ("Roman", "Greek") else 0.16, 0.03, "Trim")
    if style in ("Industrial", "Cyberpunk", "Futuristic"):
        posts(mb, s, e=0.16, o=0.03, slot="Trim")
        band(mb, s, 0.0245, 0.1545, 0.03, "Trim", min_h=0.5)
        band(mb, s, 0.0, 0.1645, 0.03, "Trim", base=True, min_h=0.5)
    if glow:
        d = 0.4085 if style == "Cyberpunk" else 0.29
        band(mb, s, d, d + 0.05, 0.05, "Glow", min_h=0.7 if style == "Cyberpunk" else 0.6)
    if style in ("Roman", "Greek"):
        p = 0.1 if style == "Roman" else 0.14
        band(mb, s, 0.0, 0.285, p, "Trim", min_h=0.6)            # non 0,3: architravi a 2,70 delle porte greche
        band(mb, s, 0.0, 0.3175, p - 0.03, "Trim", base=True, min_h=0.9)
    if style == "Modern":
        band(mb, s, 0.0, 0.0835, 0.02, "Trim", min_h=0.3)


def dress_roof(mb, s, style):
    edge = "Trim"
    x1 = W - 0.05                     # i listelli finiscono prima della gronda (nel tetto vicino uscirebbero)
    out = roof_outer(s)
    if style == "Glass":
        body(mb, s, "Glass", side_slot="Body")
        for e in s.eaves:
            body(mb, e, "Body")          # gronde opache: dentro il tetto vicino si vedrebbero attraverso il vetro
        grid(mb, s, 2.0, 0.08, 0.03, "Body", inset=0.125)       # finiscono 1 cm prima del bordo (stessa altezza)
        rim(mb, s, 0.1, 0.03, "Body", skip_low=-99, ok=out)       # non sulle gronde: uscirebbe dal tetto vicino
        return
    glow = style in ("Cyberpunk", "Futuristic")
    for part in [s] + s.eaves:
        body(mb, part, "Body", side_slot=edge, stripe=ROOF_STRIPE if glow else None, stripe_ok=out)
    # listelli a più di 0,7 m dai lati: più vicini starebbero sui piani delle decorazioni delle pareti sotto
    if style in ("Industrial",):
        for k in range(-6, 7):
            y = k * 0.5
            strip(mb, s, (-W + 0.05, y), (x1, y), 0.09, 0.04, "Trim")     # 9 cm: non sui montanti delle finestre
    if style in ("Roman", "Greek"):
        for k in range(-7, 7):
            y = k * 0.5 + 0.25
            strip(mb, s, (-W + 0.05, y), (x1, y), 0.12, 0.06, "Trim")


def build(style, pid):
    piece = PIECE[pid]
    roofy = piece["cls"] in ("Roof", "RoofCorner")
    s = piece["make"](roof_gap(style in ("Cyberpunk", "Futuristic"))) if roofy else piece["make"]()
    mb = MeshBuilder()
    if piece["cls"] in ("Roof", "RoofCorner"):
        dress_roof(mb, s, style)
        return mb
    dress_foundation(mb, s, style, stairs_mode=(s.kind == "stairs"))
    return _fit(mb, GAP)


def piece_object(style, tone, pid, name=None):
    mb = build(style, pid)
    return sw.to_object(mb, name or f"SM_{sw.PREFIX}_{style}{tone}_{pid}", sw.materials(style, tone))


# ---------------------------------------------------------------- serie a tema delle porte

def set_slots(tid):
    import superwalls_sets as ss
    return set(ss.Palette(tid).mats)


def build_set(tid, pid):
    """Pezzo della serie della porta tid: texture della finitura della porta, bordo col colore del telaio,
    profili metallici, la luce e l'accento della porta se li ha (slot dei materiali della porta)."""
    piece = PIECE[pid]
    keys = set_slots(tid)
    roofy = piece["cls"] in ("Roof", "RoofCorner")
    s = piece["make"](roof_gap("Glow" in keys)) if roofy else piece["make"]()
    frame = "Frame" if "Frame" in keys else "Body"
    mb = MeshBuilder()
    if piece["cls"] in ("Roof", "RoofCorner"):
        out = roof_outer(s)
        for part in [s] + s.eaves:
            body(mb, part, "Body", side_slot=frame, stripe=ROOF_STRIPE if "Glow" in keys else None, stripe_ok=out)
        return mb
    if s.kind == "stairs":
        stairs_body(mb, s, "Body")
    else:
        body(mb, s, "Body")
        rim(mb, s, 0.12, 0.03, frame)
    if "Metal" in keys:
        posts(mb, s, e=0.14, o=0.03, slot="Metal")
    if "Glow" in keys:
        band(mb, s, 0.336, 0.386, 0.04, "Glow", min_h=0.7)
    if "Accent" in keys:
        band(mb, s, 0.1125, 0.21, 0.03, "Accent", base=True, min_h=0.6)
    return _fit(mb, GAP)


# ---------------------------------------------------------------- dati per Unreal (export_unreal.py)
# Letti dai pezzi di cemento e dai tetti del gioco (Blueprint del progetto starter, 9/12): classe, ologramma,
# misure, ingombro e posizione della mesh rispetto all'origine del pezzo. Le fondazioni, le rampe e i tetti hanno
# l'origine a metà altezza (le rampe doppie a metà della rampa di sopra, i tetti a metà dell'alzata); gli angoli
# dei tetti alla base.

def apply_xf(mb, xf):
    """Trasformazione rigida della mesh finita (vedi _p). Lo specchio rovescia le facce."""
    if not xf:
        return mb
    if xf == "shift_qp_out":
        # il quarto di disco sta in x -4..0, y 0..4: al centro di un pezzo 4 x 4, a 1 cm dal bordo
        k = (W / 2 - GAP) / (W / 2)
        mb.verts = [Vector(((v.x + W / 2) * k, (v.y - W / 2) * k, v.z)) for v in mb.verts]
        return mb
    fn = {"mirror_x": lambda x, y: (-x, y), "rot90": lambda x, y: (-y, x), "rot180": lambda x, y: (-x, -y)}[xf]
    mb.verts = [Vector(fn(v.x, v.y) + (v.z,)) for v in mb.verts]
    if xf == "mirror_x":
        mb.faces = [list(reversed(f)) for f in mb.faces]
        mb.uvs = [list(reversed(u)) for u in mb.uvs]
    return mb


def ue_spec(pid):
    """Come il pezzo del gioco corrispondente: base (block, ramp, corner), ologramma, misure in cm, spostamento
    verticale della mesh in metri (dz) e ingombro in metri (min, max: tipo Soft, senza rotazione)."""
    p = PIECE[pid]
    n = float(p["h"])
    half = 2 * W / 2          # 4 m: mezza fondazione
    spec = dict(width=800.0, depth=800.0, height=n * 100, elevation=0.0, inverted=False, double=False, roof=False,
                size=800.0, dz=-n / 2, box=((-half, -half, -n / 2), (half, half, n / 2)))
    cls = p["cls"]
    if cls == "Foundation":
        spec.update(base="block", hologram="Holo_Foundation")
        if pid.startswith("QPMiddle8x"):
            spec.update(depth=400.0, box=((-2.0, -half, -n / 2), (2.0, half, n / 2)))
        elif pid.startswith("QPMiddleOut4x"):
            spec.update(width=400.0, depth=400.0, box=((-2.0, -2.0, -n / 2), (2.0, 2.0, n / 2)))
        elif pid == "InvConvexRound8x4":
            spec.update(height=100.0)       # come Build_Inverted_ConcreteFoundation_Convex_8x4 (mHeight 100)
    elif cls == "Corner":
        spec.update(base="block", hologram="FGFoundationHologram")     # angoli di rampa: ologramma nativo
    elif cls == "Ramp":
        spec.update(base="ramp", hologram="Holo_Ramp", elevation=n * 100, inverted=pid.startswith("Inv"))
    elif cls == "RampDouble":
        m = n / 2                                   # p["h"] è l'altezza totale, 2N
        spec.update(base="ramp", hologram="Holo_RampDouble", height=m * 100, elevation=m * 100, double=True,
                    dz=-3 * m / 2, box=((-half, -half, -3 * m / 2), (half, half, m / 2)))
    elif cls == "Roof":
        spec.update(base="ramp", hologram="Holo_Roof", elevation=n * 100, roof=True,
                    box=((-half, -half, -n / 2), (half, half, n / 2)) if n else ((-half, -half, -0.25),
                                                                                 (half, half, 0.25)))
    elif cls == "RoofCorner":
        spec.update(base="corner", hologram="Holo_CornerWall", inverted=pid.startswith("RoofIn"), dz=0.0,
                    box=((-half, -half, 0.0), (half, half, n)))
    return spec


SINK = 0.005      # cima piana su di 5 mm e fondo piano giù di 5 mm (e rientrano, con uno smusso): vedi export_mesh


def export_mesh(style, pid, set_id=None):
    """La mesh finita di un pezzo nel sistema del pezzo del gioco (prima dello spostamento verticale dz).

    La cima piana sale e il fondo piano scende di SINK, con uno smusso (sink_flat): una parete messa a cavallo
    del bordo con la cima a filo della fondazione avrebbe la cima sul piano della fondazione (le pareti del gioco;
    quelle di Super Walls salgono già di 1 cm), e il fondo della fondazione starebbe sul piano dell'architrave di
    una finestra o di una porta. 5 mm e non 1 cm perché le pareti di Super Walls si spostano già di 1 cm."""
    mb = apply_xf(build_set(set_id, pid) if set_id else build(style, pid), PIECE[pid]["xf"])
    if PIECE[pid]["cls"] in ("Roof", "RoofCorner"):
        return sw.remove_covered(mb)                 # le gronde escono dalla griglia come nel gioco
    # in pianta dentro l'ingombro del pezzo, a GAP dal bordo (i quarter pipe intermedi sono larghi 4 m)
    lo, hi = ue_spec(pid)["box"]
    for axis in (0, 1):
        c, half = (lo[axis] + hi[axis]) / 2, (hi[axis] - lo[axis]) / 2 - GAP
        ext = max(abs(v[axis] - c) for v in mb.verts)
        if ext > half:
            k = half / ext
            for v in mb.verts:
                v[axis] = c + (v[axis] - c) * k
    spec = ue_spec(pid)
    return sink_flat(mb, spec["box"][1][2] - spec["dz"], SINK)      # cima nominale nel sistema senza dz


def sink_flat(mb, h, d):
    """Le facce piane rivolte in alto a quota h salgono di d, quelle rivolte in basso a quota 0 scendono di d.
    Solo il contorno dell'insieme di queste facce rientra di d (spigoli a 45°, anche sugli archi concavi) e lì uno
    smusso lo unisce alle facce laterali, che restano dove sono; i lati interni tra due facce (anche con un vertice
    a metà di un lato, a T) non si muovono e non hanno smusso. Ogni smusso è orientato come la faccia da cui nasce:
    contiene il suo lato al contrario, quindi la mesh resta chiusa e nessuna faccia è rovesciata."""
    mb = sw.remove_covered(mb)
    out = MeshBuilder()
    groups = {True: [], False: []}
    for f, slot, uv in zip(mb.faces, mb.slots, mb.uvs):
        pts = [Vector(mb.verts[k]) for k in f]
        n = sw.newell(pts)
        nz = n.normalized().z if n.length > 1e-12 else 0.0
        if nz > 0.9999 and all(abs(q.z - h) < 1e-6 for q in pts):
            groups[True].append((pts, slot, uv))
        elif nz < -0.9999 and all(abs(q.z) < 1e-6 for q in pts):
            groups[False].append((pts, slot, uv))
        else:
            base = len(out.verts)
            out.verts.extend(pts)
            out.faces.append(list(range(base, base + len(pts))))
            out.slots.append(slot)
            out.uvs.append(list(uv))
    for up, faces in groups.items():
        if not faces:
            continue
        z, sgn = (h + d, 1.0) if up else (-d, -1.0)
        # vertici saldati a 0,05 mm (remove_covered lascia copie a 1e-5 m l'una dall'altra) e vertici a T inseriti
        # nei lati delle facce: così ogni lato interno è condiviso esattamente e solo il contorno si muove
        Q = 5e-5
        key = lambda x, y: (round(x / Q), round(y / Q))     # noqa: E731
        pos = {}
        for pts, _, _ in faces:
            for q in pts:
                pos.setdefault(key(q.x, q.y), (q.x, q.y))
        allk = list(pos.items())
        polys = []
        for pts, _, _ in faces:
            ring = []
            for i in range(len(pts)):
                a, b = pts[i], pts[(i + 1) % len(pts)]
                ka = key(a.x, a.y)
                ax, ay = pos[ka]
                bx, by = pos[key(b.x, b.y)]
                dx, dy = bx - ax, by - ay
                l2 = dx * dx + dy * dy
                ring.append(ka)
                if l2 < Q * Q:
                    continue
                mids = []
                for kq, (qx, qy) in allk:
                    t = ((qx - ax) * dx + (qy - ay) * dy) / l2
                    if 1e-9 < t < 1 - 1e-9 and (qx - ax - t * dx) ** 2 + (qy - ay - t * dy) ** 2 < Q * Q:
                        mids.append((t, kq))
                ring += [kq for _, kq in sorted(mids)]
            clean = []
            for kq in ring:
                if not clean or clean[-1] != kq:
                    clean.append(kq)
            while len(clean) > 1 and clean[0] == clean[-1]:
                clean.pop()
            polys.append(clean)
        segs = [(r[i], r[(i + 1) % len(r)], fi) for fi, r in enumerate(polys) if len(r) >= 3 for i in range(len(r))]
        have = {(a, b) for a, b, _ in segs}
        edge = [(a, b, fi) for a, b, fi in segs if (b, a) not in have]
        normals = {}
        for a, b, _ in edge:
            (ax, ay), (bx, by) = pos[a], pos[b]
            n = Vector((-(by - ay), bx - ax)) * sgn        # verso l'interno della faccia
            n.normalize()
            normals.setdefault(a, []).append(n)
            normals.setdefault(b, []).append(n)
        moved = {}
        for k, ns in normals.items():
            m = sum(ns, Vector((0.0, 0.0)))
            if m.length < 1e-6:
                m = Vector(ns[0])
            m.normalize()
            c = max(min(m.dot(n) for n in ns), 0.35)
            x, y = pos[k]
            moved[k] = (x + m.x * d / c, y + m.y * d / c)
        new = lambda k: Vector((*moved.get(k, pos[k]), z))      # noqa: E731
        for (pts, slot, uv), r in zip(faces, polys):
            if len(r) < 3:
                continue
            mp = [new(k) for k in r]
            out.face(mp, slot, (0, 0, sgn))
        for a, b, fi in edge:
            (ax, ay), (bx, by) = pos[a], pos[b]
            quad = [Vector((ax, ay, z - sgn * d)), Vector((bx, by, z - sgn * d)), new(b), new(a)]
            n = sw.newell(quad)
            if n.length > 1e-10:
                out.face(quad, faces[fi][1], n)
    return out
