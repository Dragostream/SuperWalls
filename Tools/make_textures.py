"""Texture di Super Walls (Python normale con numpy e Pillow).

Ogni texture copre un riquadro di 4 x 4 m (4096 x 4096 px, 1024 px al metro: circa 1 mm per pixel)
e si ripete senza giunte.
Le mesh hanno UV in metri / 4, quindi i giunti dei pannelli (ogni 2 m o 1 m) cadono sulla griglia da 8 m del gioco.

Per ogni stile e tinta scrive in ../Art:
  T_SuperWalls_<Stile><Tinta>_BC.png  colore (sRGB)
  T_SuperWalls_<Stile><Tinta>_N.png   normale in convenzione OpenGL (verde in su, come Blender);
                                      in Unreal si importa con "Flip Green Channel".
Uso:  python make_textures.py [lato_px] [Stile,Stile,...]
      (senza argomenti: 4096 px, tutti gli stili; per una prova veloce  python make_textures.py 1024 Roman,Greek)
"""
import sys
import time
from pathlib import Path

import numpy as np
from PIL import Image

SIZE = 4096
PX_PER_M = SIZE / 4.0
ART = Path(__file__).resolve().parent.parent / "Art"
PREFIX = "SuperWalls"

# colore di base (sRGB 0-1) del materiale principale di ogni finitura
TONES = {
    ("Concrete", "Light"): (0.66, 0.65, 0.62),
    ("Concrete", "Dark"): (0.30, 0.30, 0.31),
    ("Road", "Light"): (0.71, 0.70, 0.67),
    ("Road", "Dark"): (0.33, 0.33, 0.34),
    ("Industrial", "Light"): (0.80, 0.81, 0.82),
    ("Industrial", "Dark"): (0.20, 0.21, 0.22),
    ("Glass", "Light"): (0.78, 0.79, 0.80),
    ("Glass", "Dark"): (0.085, 0.085, 0.095),
    ("Cyberpunk", "Light"): (0.36, 0.38, 0.42),
    ("Cyberpunk", "Dark"): (0.085, 0.085, 0.10),
    ("Futuristic", "Light"): (0.79, 0.80, 0.82),
    ("Futuristic", "Dark"): (0.13, 0.135, 0.145),
    ("Modern", "Light"): (0.80, 0.795, 0.78),
    ("Modern", "Dark"): (0.16, 0.14, 0.125),
    ("Roman", "Light"): (0.77, 0.70, 0.57),
    ("Roman", "Dark"): (0.47, 0.23, 0.15),
    ("Greek", "Light"): (0.79, 0.785, 0.77),
    ("Greek", "Dark"): (0.16, 0.16, 0.17),
}


def _axis(cells, px):
    """Indici e pesi Catmull-Rom per interpolare 'cells' valori periodici su 'px' pixel."""
    t = (np.arange(px) + 0.5) * cells / px - 0.5
    i = np.floor(t).astype(np.int64)
    f = (t - i).astype(np.float32)
    f2, f3 = f * f, f * f * f
    w = (-0.5 * f3 + f2 - 0.5 * f, 1.5 * f3 - 2.5 * f2 + 1.0, -1.5 * f3 + 2.0 * f2 + 0.5 * f, 0.5 * f3 - 0.5 * f2)
    return [(i + k - 1) % cells for k in range(4)], w


def periodic(grid):
    """Griglia casuale (cy, cx) interpolata in bicubica su SIZE x SIZE, con giro periodico esatto."""
    cy, cx = grid.shape
    ix, wx = _axis(cx, SIZE)
    rows = np.zeros((cy, SIZE), np.float32)
    for k in range(4):
        rows += grid[:, ix[k]] * wx[k][None, :]
    iy, wy = _axis(cy, SIZE)
    out = np.zeros((SIZE, SIZE), np.float32)
    for k in range(4):
        out += rows[iy[k], :] * wy[k][:, None]
    return out


def tile_noise(rng, cells, octaves=4, persistence=0.5, stretch=(1, 1)):
    """Rumore a ottave che si ripete esattamente ogni SIZE px (righe = stretch[0], colonne = stretch[1])."""
    out = np.zeros((SIZE, SIZE), np.float32)
    amp, total = 1.0, 0.0
    for o in range(octaves):
        cy, cx = max(1, int(cells * stretch[0]) << o), max(1, int(cells * stretch[1]) << o)
        cy, cx = min(cy, SIZE), min(cx, SIZE)
        out += amp * periodic(rng.random((cy, cx)).astype(np.float32))
        total += amp
        amp *= persistence
    out /= total
    return (out - out.mean()) / (out.std() + 1e-6)


def grain(rng):
    """Grana fine (2-4 mm) per sfruttare la risoluzione 4K."""
    return tile_noise(rng, 1024, 2, 0.6)


def box_sdf(px, py, hx, hy, r):
    """Distanza con segno da un rettangolo arrotondato centrato in 0 (negativa dentro)."""
    qx = np.abs(px) - hx + r
    qy = np.abs(py) - hy + r
    return np.hypot(np.maximum(qx, 0), np.maximum(qy, 0)) + np.minimum(np.maximum(qx, qy), 0) - r


def courses(u, z, height, length, offset=0.5):
    """Filari sfalsati: indici di riga e colonna e coordinate locali dentro il blocco."""
    row = np.floor(z / height).astype(np.int32)
    uu = u + (row % 2) * length * offset
    col = np.floor(uu / length).astype(np.int32)
    return row, col, uu - col * length, z - row * height


def coords():
    v, u = np.mgrid[0:SIZE, 0:SIZE].astype(np.float32)
    # u = metri lungo la parete, z = metri in altezza (riga 0 dell'immagine = in alto = 4 m)
    return u / PX_PER_M, (SIZE - 1 - v) / PX_PER_M


def groove(dist_m, half_width_m):
    """Profilo di una scanalatura: 1 al centro, 0 oltre la metà larghezza (bordi morbidi)."""
    return np.clip(1.0 - dist_m / half_width_m, 0.0, 1.0) ** 0.7


def dist_to_lines(x, period):
    r = np.mod(x, period)
    return np.minimum(r, period - r)


def normal_map(height, strength):
    gy, gx = np.gradient(height)
    # height in metri; gradiente per pixel -> pendenza; riga 0 in alto: dz/dv va invertito
    nx = -gx * PX_PER_M * strength
    ny = gy * PX_PER_M * strength
    nz = np.ones_like(nx)
    n = np.stack([nx, ny, nz], -1)
    n /= np.linalg.norm(n, axis=-1, keepdims=True)
    return ((n * 0.5 + 0.5) * 255).astype(np.uint8)


def save(name, rgb, height, strength=1.0):
    ART.mkdir(parents=True, exist_ok=True)
    img = (np.clip(rgb, 0, 1) * 255).astype(np.uint8)
    Image.fromarray(img, "RGB").save(ART / f"T_{PREFIX}_{name}_BC.png", compress_level=6)
    Image.fromarray(normal_map(height, strength), "RGB").save(ART / f"T_{PREFIX}_{name}_N.png", compress_level=6)
    print(f"  {name}: {SIZE} px", flush=True)


def concrete(tone, seed):
    """Calcestruzzo a vista: casseri da 2 x 1 m, fori dei distanziatori, macchie leggere."""
    rng = np.random.default_rng(seed)
    u, z = coords()
    base = np.array(TONES[("Concrete", tone)], np.float32)
    shade = 1.0 + 0.045 * tile_noise(rng, 4, 5) + 0.02 * tile_noise(rng, 32, 2)
    # ogni pannello ha una tinta leggermente diversa
    panel = rng.normal(0, 0.025, (4, 2)).astype(np.float32)
    shade += panel[np.clip((z // 1).astype(int), 0, 3), np.clip((u // 2).astype(int), 0, 1)]
    height = np.zeros_like(u)
    joint = np.maximum(groove(dist_to_lines(u, 2.0), 0.012), groove(dist_to_lines(z, 1.0), 0.008))
    height -= 0.004 * joint
    shade *= 1.0 - 0.32 * joint
    # fori: 3 per riga, 2 righe per pannello
    holes = np.zeros_like(u)
    for hx in (0.3, 1.0, 1.7):
        for hz in (0.25, 0.75):
            d = np.hypot(dist_to_lines(u - hx, 2.0), dist_to_lines(z - hz, 1.0))
            holes = np.maximum(holes, groove(d, 0.018))
            ring = np.clip(1 - np.abs(d - 0.03) / 0.008, 0, 1)
            shade *= 1.0 + 0.05 * ring
    height -= 0.012 * holes
    shade *= 1.0 - 0.55 * holes
    # pori del getto (bolle d'aria) e grana
    pores = np.clip((tile_noise(rng, 700, 1) - 2.7) * 2.5, 0, 1)
    height -= 0.0015 * pores
    shade *= 1.0 - 0.35 * pores
    g = grain(rng)
    shade *= 1.0 + 0.025 * g
    height += 0.0002 * g
    rgb = base[None, None, :] * shade[..., None]
    save(f"Concrete{tone}", rgb, height, 1.0)


def road(tone, seed):
    """Muro di contenimento prefabbricato: costolature verticali ogni 25 cm, giunti ogni 2 m, colature."""
    rng = np.random.default_rng(seed)
    u, z = coords()
    base = np.array(TONES[("Road", tone)], np.float32)
    shade = 1.0 + 0.035 * tile_noise(rng, 4, 5) + 0.05 * tile_noise(rng, 16, 3, stretch=(0.15, 1.0))
    # costola trapezoidale: cresta 9 cm, fianchi 4 cm, gola 8 cm
    r = np.mod(u, 0.25)
    profile = np.interp(r, [0, 0.04, 0.13, 0.17, 0.25], [0, 1, 1, 0, 0]).astype(np.float32)
    height = 0.025 * profile
    shade *= 0.88 + 0.12 * profile
    joint = groove(dist_to_lines(u, 2.0), 0.02)
    height -= 0.02 * joint
    shade *= 1.0 - 0.4 * joint
    g = grain(rng)
    shade *= 1.0 + 0.03 * g
    height += 0.00025 * g
    rgb = base[None, None, :] * shade[..., None]
    save(f"Road{tone}", rgb, height, 1.0)


def industrial(tone, seed):
    """Lamiera grecata verticale (passo 25 cm), lastre da 1 m, viti sugli arcarecci ogni 2 m."""
    rng = np.random.default_rng(seed)
    u, z = coords()
    base = np.array(TONES[("Industrial", tone)], np.float32)
    shade = 1.0 + 0.025 * tile_noise(rng, 6, 4) + 0.035 * tile_noise(rng, 24, 3, stretch=(0.1, 1.0))
    r = np.mod(u, 0.25)
    profile = np.interp(r, [0, 0.03, 0.09, 0.12, 0.25], [0, 1, 1, 0, 0]).astype(np.float32)
    height = 0.035 * profile
    # luce dall'alto a sinistra sui fianchi della greca
    slope = np.interp(r, [0, 0.0299, 0.03, 0.09, 0.0901, 0.12, 0.1201, 0.25], [1.08, 1.08, 1.0, 1.0, 0.86, 0.86, 1.0, 1.0])
    shade *= slope.astype(np.float32)
    seam = groove(dist_to_lines(u - 0.12, 1.0), 0.006)
    shade *= 1.0 - 0.25 * seam
    screws = np.zeros_like(u)
    for zz in (0.3, 2.3):
        d = np.hypot(dist_to_lines(u - 0.185, 0.25), dist_to_lines(z - zz, 4.0))
        screws = np.maximum(screws, groove(d, 0.011))
    height += 0.006 * screws
    shade *= 1.0 - 0.35 * screws
    shade *= 1.0 + 0.012 * grain(rng)
    rgb = base[None, None, :] * shade[..., None]
    save(f"Industrial{tone}", rgb, height, 1.0)


def glass_frame(tone, seed):
    """Profili in alluminio spazzolato dei serramenti della facciata in vetro."""
    rng = np.random.default_rng(seed)
    u, z = coords()
    base = np.array(TONES[("Glass", tone)], np.float32)
    shade = 1.0 + 0.03 * tile_noise(rng, 64, 2, stretch=(1.0, 0.05)) + 0.015 * tile_noise(rng, 4, 3)
    rgb = base[None, None, :] * shade[..., None]
    save(f"Glass{tone}", rgb, np.zeros_like(u), 1.0)


def cyberpunk(tone, seed):
    """Piastre metalliche 2 x 1 m sfalsate: bullonate, con griglie di ventilazione o con riquadro in rilievo;
    colature di sporco e graffi orizzontali."""
    rng = np.random.default_rng(seed)
    u, z = coords()
    base = np.array(TONES[("Cyberpunk", tone)], np.float32)
    row, col, lu, lz = courses(u, z, 1.0, 2.0)
    kind = rng.integers(0, 3, (4, 2))[row % 4, col % 2]
    tint = rng.normal(0, 0.035, (4, 2)).astype(np.float32)[row % 4, col % 2]
    shade = 1.0 + tint + 0.035 * tile_noise(rng, 4, 4) + 0.02 * tile_noise(rng, 64, 2, stretch=(1, 0.05))
    height = np.zeros_like(u)
    edge = np.minimum(np.minimum(lu, 2.0 - lu), np.minimum(lz, 1.0 - lz))
    seam = groove(edge, 0.006)
    height -= 0.004 * seam
    shade *= (1.0 - 0.55 * seam) * (1.0 - 0.12 * np.clip(1 - edge / 0.05, 0, 1))
    # griglia di ventilazione
    d = box_sdf(lu - 1.0, lz - 0.5, 0.7, 0.25, 0.02)
    vent = (kind == 1) & (d < 0)
    s = np.mod(lz - 0.25, 0.05) / 0.05
    height = np.where(vent, -0.012 + 0.010 * s, height)
    shade = np.where(vent, shade * (0.3 + 0.55 * s), shade)
    rim = (kind == 1) & (np.abs(d) < 0.008)
    height = np.where(rim, height + 0.003, height)
    # riquadro in rilievo
    d2 = box_sdf(lu - 1.0, lz - 0.5, 0.86, 0.36, 0.04)
    emb = (kind == 2).astype(np.float32) * np.clip(-d2 / 0.012, 0, 1)
    height += 0.004 * emb
    shade *= 1.0 + 0.05 * emb
    # bulloni agli angoli e a metà dei lati lunghi
    dx = np.minimum(np.minimum(np.abs(lu - 0.07), np.abs(lu - 1.93)), np.abs(lu - 1.0))
    dz = np.minimum(np.abs(lz - 0.07), np.abs(lz - 0.93))
    bolt = np.clip(1 - np.hypot(dx, dz) / 0.013, 0, 1) ** 0.5 * (kind != 1)
    height += 0.004 * bolt
    shade *= 1.0 + 0.25 * bolt
    # colature verticali e graffi
    streak = np.clip(tile_noise(rng, 40, 3, stretch=(0.08, 1)), 0, None)
    shade *= 1.0 - 0.10 * streak * np.clip(1.15 - lz, 0.3, 1)
    scratch = np.clip((tile_noise(rng, 2048, 1, stretch=(1, 0.02)) - 2.0) * 2, 0, 1)
    shade *= 1.0 + 0.35 * scratch
    g = grain(rng)
    shade *= 1.0 + 0.015 * g
    rgb = base[None, None, :] * shade[..., None]
    save(f"Cyberpunk{tone}", rgb, height, 1.0)


def futuristic(tone, seed):
    """Pannelli lisci 2 x 1 m sfalsati con fughe sottili e angoli arrotondati; feritoie, botole e linee incise."""
    rng = np.random.default_rng(seed)
    u, z = coords()
    base = np.array(TONES[("Futuristic", tone)], np.float32)
    row, col, lu, lz = courses(u, z, 1.0, 2.0)
    kind = rng.integers(0, 4, (4, 2))[row % 4, col % 2]
    tint = rng.normal(0, 0.012, (4, 2)).astype(np.float32)[row % 4, col % 2]
    shade = 1.0 + tint + 0.012 * tile_noise(rng, 4, 4)
    d = box_sdf(lu - 1.0, lz - 0.5, 1.0, 0.5, 0.06)
    bevel = np.clip(1 + d / 0.006, 0, 1)
    height = -0.004 * bevel ** 2
    shade *= 1.0 - 0.55 * np.clip(1 + d / 0.0025, 0, 1)
    # feritoie verticali in basso a destra
    px = np.mod(lu - 1.55, 0.05) - 0.025
    slot = (kind == 1) & (lu > 1.55) & (lu < 1.85) & (box_sdf(px, lz - 0.22, 0.008, 0.08, 0.008) < 0)
    height = np.where(slot, -0.005, height)
    shade = np.where(slot, shade * 0.3, shade)
    # botola rotonda
    r = np.hypot(lu - 0.3, lz - 0.68)
    ring = (kind == 2) & (np.abs(r - 0.075) < 0.0018)
    dot = (kind == 2) & (r < 0.012)
    height = np.where(ring, height - 0.002, height)
    shade = np.where(ring | dot, shade * 0.55, shade)
    # linea incisa interna
    d3 = box_sdf(lu - 1.0, lz - 0.5, 0.9, 0.4, 0.05)
    line = (kind == 3) & (np.abs(d3) < 0.0015)
    height = np.where(line, height - 0.0015, height)
    shade = np.where(line, shade * 0.7, shade)
    shade *= 1.0 + 0.006 * grain(rng)
    rgb = base[None, None, :] * shade[..., None]
    save(f"Futuristic{tone}", rgb, height, 1.0)


def modern(tone, seed):
    """Chiaro: intonaco bianco liscio con un giunto ogni 4 m. Scuro: rivestimento in doghe verticali di legno
    bruciato da 16 cm con fuga d'ombra."""
    rng = np.random.default_rng(seed)
    u, z = coords()
    base = np.array(TONES[("Modern", tone)], np.float32)
    if tone == "Light":
        shade = 1.0 + 0.010 * tile_noise(rng, 8, 5) + 0.008 * tile_noise(rng, 48, 2, stretch=(0.7, 1))
        g = grain(rng)
        shade *= 1.0 + 0.02 * g
        height = 0.0004 * g
        joint = groove(dist_to_lines(u, 4.0), 0.006)
        height -= 0.006 * joint
        shade *= 1.0 - 0.45 * joint
    else:
        board = np.floor(u / 0.16).astype(np.int32)
        lu = u - board * 0.16
        tint = rng.normal(0, 0.09, 25).astype(np.float32)[board % 25]
        fibre = tile_noise(rng, 600, 3, 0.55, stretch=(0.012, 1))
        knots = np.clip(tile_noise(rng, 30, 2) - 2.2, 0, None)
        shade = 1.0 + tint + 0.16 * fibre + 0.05 * tile_noise(rng, 6, 3) - 0.2 * knots
        gap = groove(np.minimum(lu, 0.16 - lu), 0.007)
        round_edge = np.clip(1 - np.minimum(lu, 0.16 - lu) / 0.012, 0, 1)
        height = -0.012 * gap - 0.002 * round_edge ** 2 + 0.0004 * fibre
        shade *= (1.0 - 0.75 * gap) * (1.0 + 0.08 * round_edge)
    rgb = base[None, None, :] * shade[..., None]
    save(f"Modern{tone}", rgb, height, 1.0)


def roman(tone, seed):
    """Chiaro: blocchi di travertino 1 x 0,5 m (opus quadratum) con vacuoli e venature orizzontali.
    Scuro: laterizio romano sottile (mattoni 40 x 4,7 cm, letti di malta di 1,5 cm)."""
    rng = np.random.default_rng(seed)
    u, z = coords()
    base = np.array(TONES[("Roman", tone)], np.float32)
    if tone == "Light":
        row, col, lu, lz = courses(u, z, 0.5, 1.0)
        tint = rng.normal(0, 0.035, (8, 4)).astype(np.float32)[row % 8, col % 4]
        band = tile_noise(rng, 24, 3, stretch=(1, 0.08))
        shade = 1.0 + tint + 0.05 * band + 0.03 * tile_noise(rng, 6, 4)
        pores = np.clip((tile_noise(rng, 160, 2, stretch=(1, 0.35)) - 1.7) * 1.6, 0, 1)
        g = grain(rng)
        height = -0.004 * pores + 0.0003 * g
        shade *= (1.0 - 0.45 * pores) * (1.0 + 0.03 * g)
        edge = np.minimum(np.minimum(lu, 1.0 - lu), np.minimum(lz, 0.5 - lz))
        joint = groove(edge, 0.005)
        wear = np.clip(1 - edge / 0.03, 0, 1) * np.clip(tile_noise(rng, 60, 2) + 0.5, 0, 1)
        height -= 0.006 * joint + 0.003 * wear
        shade *= (1.0 - 0.4 * joint) * (1.0 - 0.08 * wear)
        rgb = base[None, None, :] * shade[..., None]
    else:
        row, col, lu, lz = courses(u, z, 0.0625, 0.4)
        nb = (64, 10)
        bcol = (base[None, None, :] * (1.0 + rng.normal(0, 0.1, nb + (1,))) *
                (1.0 + rng.normal(0, 0.05, nb + (3,)))).astype(np.float32)
        dark = rng.random(nb) < 0.12
        bcol[dark] *= 0.72
        brick = bcol[row % 64, col % 10]
        mortar = np.array((0.60, 0.56, 0.48), np.float32)
        edge = np.minimum(np.minimum(lu, 0.4 - lu), np.minimum(lz, 0.0625 - lz))
        m = np.clip(1 - (edge - 0.0072) / 0.0015, 0, 1)            # malta: 1,5 cm di letto e di giunto
        g = grain(rng)
        n = 1.0 + 0.06 * tile_noise(rng, 200, 2) + 0.04 * g
        rgb = (brick * (1 - m[..., None]) + mortar * m[..., None]) * n[..., None]
        rgb *= (1.0 + 0.04 * tile_noise(rng, 5, 3))[..., None]
        height = -0.006 * m + 0.0003 * g
    save(f"Roman{tone}", rgb, height, 1.0)


def greek(tone, seed):
    """Marmo a filari regolari (isodomo): blocchi 1 x 0,5 m a giunti sottili, venature diverse per ogni blocco.
    Chiaro: marmo bianco con venature grigie. Scuro: marmo grigio scuro con venature chiare."""
    rng = np.random.default_rng(seed)
    u, z = coords()
    base = np.array(TONES[("Greek", tone)], np.float32)
    vein_col = np.array((0.52, 0.52, 0.54) if tone == "Light" else (0.72, 0.71, 0.69), np.float32)
    row, col, lu, lz = courses(u, z, 0.5, 1.0)
    off = rng.uniform(0, 2 * np.pi, (8, 4)).astype(np.float32)[row % 8, col % 4]
    tint = rng.normal(0, 0.02, (8, 4)).astype(np.float32)[row % 8, col % 4]
    turb = tile_noise(rng, 3, 3, 0.45) + 0.05 * tile_noise(rng, 40, 2)
    phase = np.pi * (1 * u + 2 * z) / 2 + 1.1 * turb + off
    veins = (1 - np.abs(np.sin(phase))) ** 16
    turb2 = tile_noise(rng, 4, 3, 0.45) + 0.06 * tile_noise(rng, 60, 2)
    veins2 = (1 - np.abs(np.sin(np.pi * (3 * u - 1 * z) / 2 + 1.3 * turb2 + 1.7 * off))) ** 45
    v = np.clip(0.7 * veins + 0.45 * veins2, 0, 1) * np.clip(0.55 + 0.45 * tile_noise(rng, 6, 2), 0, 1)
    cloud = 0.03 * tile_noise(rng, 7, 4)
    g = grain(rng)
    shade = 1.0 + tint + cloud + 0.012 * g
    rgb = base[None, None, :] * shade[..., None] * (1 - v[..., None]) + vein_col[None, None, :] * v[..., None]
    edge = np.minimum(np.minimum(lu, 1.0 - lu), np.minimum(lz, 0.5 - lz))
    joint = groove(edge, 0.0022)
    rgb *= (1.0 - 0.45 * joint)[..., None]
    height = -0.003 * joint + 0.0001 * g
    save(f"Greek{tone}", rgb, height, 1.0)


def door_wood(seed):
    """Legno chiaro neutro per le porte (venatura verticale, nodi radi): nel materiale si tinge col colore della porta."""
    rng = np.random.default_rng(seed)
    u, z = coords()
    base = np.array((0.74, 0.56, 0.38), np.float32)
    wobble = tile_noise(rng, 6, 3, 0.5, stretch=(0.25, 1)) + 0.15 * tile_noise(rng, 40, 2, stretch=(0.2, 1))
    phase = 2 * np.pi * 64 * u / 4.0 + 2.4 * wobble
    lines = (0.5 + 0.5 * np.sin(phase)) ** 6
    fibre = tile_noise(rng, 900, 2, 0.55, stretch=(0.008, 1))
    knots = np.clip(tile_noise(rng, 18, 2) - 2.4, 0, None)
    g = grain(rng)
    shade = 1.0 + 0.10 * fibre - 0.22 * lines + 0.06 * tile_noise(rng, 5, 3) - 0.35 * knots + 0.02 * g
    height = -0.0006 * lines + 0.0002 * fibre
    rgb = base[None, None, :] * shade[..., None]
    rgb[..., 0] *= 1.0 + 0.04 * lines
    save("DoorWood", rgb, height, 1.0)


MAKERS = {"Concrete": (concrete, 11), "Road": (road, 21), "Industrial": (industrial, 31), "Glass": (glass_frame, 41),
          "Cyberpunk": (cyberpunk, 51), "Futuristic": (futuristic, 61), "Modern": (modern, 71),
          "Roman": (roman, 81), "Greek": (greek, 91)}
# texture uniche (senza tinta chiara/scura): python make_textures.py 4096 DoorWood
SINGLE = {"DoorWood": (door_wood, 101)}


def main():
    global SIZE, PX_PER_M
    if len(sys.argv) > 1:
        SIZE = int(sys.argv[1])
        PX_PER_M = SIZE / 4.0
    styles = sys.argv[2].split(",") if len(sys.argv) > 2 else list(MAKERS) + list(SINGLE)
    t0 = time.time()
    for style in styles:
        if style in SINGLE:
            fn, seed = SINGLE[style]
            fn(seed)
            continue
        fn, seed = MAKERS[style]
        for i, tone in enumerate(("Light", "Dark")):
            fn(tone, seed + i)
    print(f"texture scritte in {ART} ({time.time() - t0:.0f} s)")


if __name__ == "__main__":
    main()
