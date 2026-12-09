"""Esporta per Unreal i pezzi di Super Walls (Blender 5.2, senza interfaccia).

    blender -b --factory-startup -P Tools/export_unreal.py

Scrive Art/Meshes/*.fbx (una mesh per pezzo e finitura; per le porte la parte fissa e una mesh per ogni parte
mobile, modellata da chiusa; per le serie a tema delle porte, superwalls_sets.py, i 14 pezzi di ogni serie) e
Art/SuperWalls.json, che Tools/import_into_unreal.py legge nell'editor. Pezzi con geometria e materiali uguali
(le pareti lisce delle serie sulla stessa finitura, o uguali a quelle del Cemento) condividono mesh e icona.
Si ferma se un pezzo esce dalla sua sagoma (8 m di larghezza, da 0 all'altezza; blocchi 8 x 8 m).

Coordinate: le mesh escono come sono in Blender (X spessore con +X verso l'esterno, Y larghezza, Z altezza,
origine al centro della base). L'importatore FBX di Unreal cambia segno alla Y (in Unreal la Y va a destra),
così in gioco i pezzi si vedono uguali alle anteprime. Tutte le misure del JSON sono già nel sistema di Unreal:
centimetri con la Y col segno cambiato, e così i passi dei movimenti delle porte (verificati qui sotto).
I blocchi scendono di metà altezza: le fondazioni del gioco hanno l'origine a metà spessore.

Dalla 0.3.0 ci sono anche fondazioni e tetti (superwalls_found.py): 54 pezzi per finitura e per serie, nella
categoria "Super Foundations", con classe, ologramma, misure e ingombro dei pezzi del gioco corrispondenti.
Restano fuori l'angolo per rampe e il pilastro d'angolo (le pareti del gioco non hanno un ologramma che li posi
come nelle anteprime): 14 pezzi per finitura, 9 stili x chiaro/scuro, più le 20 porte apribili, ognuna con la
sua serie di 14 pezzi. Menu: categoria "Super Walls" con una sottocategoria per finitura, categoria "Super Doors"
con una sottocategoria per porta (la porta e la sua serie).
"""
import hashlib
import json
import math
import sys
from pathlib import Path

import bpy
from mathutils import Matrix, Vector

TOOLS = Path(__file__).resolve().parent
sys.path.insert(0, str(TOOLS))
import superwalls_doors as sd  # noqa: E402
import superwalls_found as sf  # noqa: E402
import superwalls_mesh as sw  # noqa: E402
import superwalls_sets as ss  # noqa: E402

ART = TOOLS.parent / "Art"
MESHES = ART / "Meshes"
PREFIX = sw.PREFIX
CM = 100.0
MAX_PARTS = 8                 # componenti mobili di ASuperWallsDoor (Part0..Part7)
TONES = ("Light", "Dark")
GLOW_STRENGTH = 8.0

# Testi in gioco in inglese, come nelle altre mod dell'utente. Nome, costo in calcestruzzo, descrizione.
PIECE_EN = {
    "Wall8x1": ("Wall 8x1", 1, "Low wall, 8 m wide and 1 m tall."),
    "Wall8x2": ("Wall 8x2", 1, "Wall, 8 m wide and 2 m tall."),
    "Wall8x4": ("Wall 8x4", 2, "Wall, 8 m wide and 4 m tall."),
    "Wall8x8": ("Wall 8x8", 4, "Tall wall, 8 m wide and 8 m tall."),
    "Window8x4": ("Window 8x4", 2, "8 x 4 m wall with a window."),
    "Door8x4": ("Doorway 8x4", 2, "8 x 4 m wall with an open doorway in the middle."),
    "SideDoor8x4": ("Side Doorway 8x4", 2, "8 x 4 m wall with an open doorway on one side."),
    "Gate8x4": ("Gate 8x4", 2, "8 x 4 m wall with a wide opening for vehicles."),
    "Gate8x8": ("Gate 8x8", 4, "8 x 8 m wall with a large opening for vehicles."),
    "Tris8x4": ("Ramp 8x4", 2, "Ramp wall, 8 m wide, rising to 4 m: closes the side of a 4 m ramp."),
    "FlipTris8x4": ("Inv. Ramp 8x4", 2, "Inverted ramp wall, 8 m wide and 4 m tall."),
    "Angular8x4": ("Tilted 8x4", 2, "8 m wide wall that leans 2 m outward over its 4 m height."),
    "Block8x8x4": ("Block 8x8x4", 6, "Solid 8 x 8 m block, 4 m tall. It builds and snaps like a foundation."),
    "Block8x8x8": ("Block 8x8x8", 12, "Solid 8 x 8 m block, 8 m tall. It builds and snaps like a foundation."),
}
PIECES_V1 = [p["id"] for p in sw.PIECES if p["shape"] not in ("corner", "post")]
WALL_NOTE = " It snaps to foundations and walls like the game's walls."

DOOR_EN = {   # nome, descrizione, secondi per aprirsi
    "Security": ("Security Door", "A heavy armoured door on hinges that swings open.", 1.4),
    "GlassSliding": ("Sliding Glass Door", "Two glass leaves slide apart into the wall.", 1.0),
    "Shutter": ("Roller Shutter", "The slats roll up into the box above the opening.", 1.6),
    "SciFi": ("Sci-fi Door", "Two halves cut along a diagonal slide apart.", 1.2),
    "Vault": ("Vault Door", "The wheel turns, then the round door swings open.", 2.4),
}
SCIFI_EN = {
    1: ("Sci-fi Split Door", "Two vertical halves slide into the wall.", 1.2),
    2: ("Sci-fi Quad Door", "Four triangles retract up, down and to the sides.", 1.3),
    3: ("Sci-fi Iris Door", "Six blades retract from the centre like a camera iris.", 1.3),
    4: ("Sci-fi Zigzag Door", "Two halves with a zigzag cut slide apart.", 1.2),
    5: ("Sci-fi Floor Hatch", "A single bulkhead sinks into the floor.", 1.4),
    6: ("Sci-fi Triple Door", "Three telescopic panels slide to one side.", 1.4),
    7: ("Sci-fi Double Bulkhead", "First the side leaves open, then the top and bottom ones.", 2.0),
    8: ("Sci-fi Rolling Door", "A round door rolls into the wall.", 1.8),
    9: ("Sci-fi Slat Door", "Six horizontal slats slide away left and right like a comb.", 1.6),
    10: ("Sci-fi Arrow Door", "Two halves with an arrow-shaped cut slide apart.", 1.2),
}
SINKS = {"SciFi02", "SciFi03", "SciFi05", "SciFi07"}   # parti che scendono sotto la base della parete
DOOR_NOTE = " 8 x 4 m wall with a door that opens by itself when you or a vehicle come near and closes behind you."
SINK_NOTE = " Build it on a foundation: part of the door slides down into the floor."
DOOR_COST = 5
# Categorie del menu: id, asset, nome, priorità, icona (make_icons.py le copia dalle icone dei pezzi)
CATEGORIES = [
    {"id": "Walls", "asset": f"BC_{sw.PREFIX}", "name": "Super Walls", "priority": 952.0,
     "icon": f"I_{sw.PREFIX}_Category"},
    {"id": "Doors", "asset": f"BC_{sw.PREFIX}_Doors", "name": "Super Doors", "priority": 953.0,
     "icon": f"I_{sw.PREFIX}_CategoryDoors"},
    {"id": "Foundations", "asset": f"BC_{sw.PREFIX}_Foundations", "name": "Super Foundations", "priority": 954.0,
     "icon": f"I_{sw.PREFIX}_CategoryFoundations"},
]

# Fondazioni e tetti (dalla 0.3.0, Tools/superwalls_found.py): nome, costo in calcestruzzo, descrizione.
FOUND_EN = {}
for _n in (1, 2, 4):
    _c = {1: 2, 2: 3, 4: 6}[_n]
    FOUND_EN.update({
        f"Foundation8x{_n}": (f"Foundation 8x{_n}", _c, f"8 x 8 m foundation, {_n} m tall."),
        f"Ramp8x{_n}": (f"Ramp 8x{_n}", _c, f"8 x 8 m ramp rising {_n} m."),
        f"InvRamp8x{_n}": (f"Inv. Ramp 8x{_n}", _c, f"Inverted 8 x 8 m ramp, {_n} m tall: flat on top, sloped below."),
        f"DoubleRamp8x{_n}": (f"Double Ramp 8x{_n}", 2 * _c,
                              f"8 x 8 m ramp rising {_n} m with a {_n} m thick sloped slab below, like the game's "
                              f"double ramps."),
        f"UpCorner8x{_n}": (f"Up Corner Ramp 8x{_n}", _c, f"Corner ramp that rises {_n} m towards one corner."),
        f"DownCorner8x{_n}": (f"Down Corner Ramp 8x{_n}", _c, f"Corner ramp: half flat at {_n} m, half sloping down."),
        f"InvUpCorner8x{_n}": (f"Inv. Up Corner Ramp 8x{_n}", _c, f"Inverted up corner ramp, {_n} m tall."),
        f"InvDownCorner8x{_n}": (f"Inv. Down Corner Ramp 8x{_n}", _c, f"Inverted down corner ramp, {_n} m tall."),
        f"Stairs8x{_n}": (f"Stairs 8x{_n}", _c, f"8 x 8 m stairs rising {_n} m, 25 cm steps."),
        f"QPMiddle8x{_n}": (f"Quarter Pipe Middle 8x{_n}", max(1, _c // 2),
                            f"4 x 8 m foundation, {_n} m tall, to fill above or below a quarter pipe."),
        f"QPMiddleIn8x{_n}": (f"QP Middle Inner Corner 8x{_n}", _c,
                              f"8 x 8 m foundation, {_n} m tall, with a curved cut to go with an inner corner quarter "
                              f"pipe."),
        f"QPMiddleOut4x{_n}": (f"QP Middle Outer Corner 4x{_n}", max(1, _c // 3),
                               f"Quarter of a round 8 m foundation, {_n} m tall, to go with an outer corner quarter "
                               f"pipe."),
    })
FOUND_EN.update({
    "QuarterPipe8x4": ("Quarter Pipe 8x4", 6, "Curved 8 x 8 m foundation rising 4 m."),
    "QPInCorner8x4": ("Inner Corner Quarter Pipe", 6, "Inner corner of a quarter pipe, 4 m tall."),
    "QPOutCorner8x4": ("Outer Corner Quarter Pipe", 6, "Outer corner of a quarter pipe, 4 m tall."),
    "InvQuarterPipe8x4": ("Inv. Quarter Pipe 8x4", 6, "Inverted quarter pipe, 4 m tall."),
    "InvQPInCorner8x4": ("Inv. Inner Corner Quarter Pipe", 6, "Inverted inner corner quarter pipe, 4 m tall."),
    "InvQPOutCorner8x4": ("Inv. Outer Corner Quarter Pipe", 6, "Inverted outer corner quarter pipe, 4 m tall."),
    "ConcaveRound8x1": ("Concave Round Foundation 8x1", 2, "1 m tall foundation with a curved concave side."),
    "InvConvexRound8x4": ("Inv. Convex Round Foundation 8x4", 6, "4 m tall foundation with a curved convex underside."),
    "RoofFlat": ("Flat Roof", 1, "Flat 8 x 8 m roof."),
})
for _r in (1, 2, 4):
    FOUND_EN.update({
        f"Roof{_r}m": (f"Roof {_r} m", 2, f"8 x 8 m roof rising {_r} m, with eaves."),
        f"RoofOut{_r}m": (f"Roof {_r} m Outer Corner", 2, f"Outer corner for the {_r} m roofs."),
        f"RoofIn{_r}m": (f"Roof {_r} m Inner Corner", 2, f"Inner corner for the {_r} m roofs."),
    })
FOUND_NOTE = {"Foundation": " It builds and snaps like the game's foundations.",
              "Corner": " It builds and snaps like the game's corner ramps.",
              "Ramp": " It builds and snaps like the game's ramps.",
              "RampDouble": " It builds and snaps like the game's double ramps.",
              "Roof": " It builds and snaps like the game's roofs.",
              "RoofCorner": " It builds and snaps like the game's roof corners."}
OBSOLETE_GROUPS = ["Doors", "SciFiDoors"]   # sottocategorie della 0.1.0: le porte ora stanno con la loro serie


def lin(color):
    return [round(c, 5) for c in sw.srgb(color)]


def to_ue(p):
    """Punto in metri di Blender -> centimetri di Unreal."""
    return [p[0] * CM, -p[1] * CM, p[2] * CM]


def box_ue(lo, hi):
    """Scatola in metri di Blender (min, max) -> min, max in centimetri di Unreal."""
    a, b = to_ue(lo), to_ue(hi)
    return [[min(a[i], b[i]) for i in range(3)], [max(a[i], b[i]) for i in range(3)]]


# ---------------------------------------------------------------- materiali (istanze dei materiali base)

MATERIALS = {}


def finish_materials(style, tone):
    s = sw.STYLES[style]
    f = f"{style}{tone}"
    MATERIALS[f"{f}_Body"] = {"kind": "textured", "base_color": f"T_{PREFIX}_{f}_BC", "normal": f"T_{PREFIX}_{f}_N",
                              "roughness": s["rough"], "metallic": s["metal"]}
    MATERIALS[f"{f}_Trim"] = {"kind": "paint", "color": lin(s["trim"][tone]), "roughness": s["trim_rough"],
                              "metallic": s["trim_metal"]}
    MATERIALS[f"{f}_Glow"] = {"kind": "glow", "color": lin(s.get("glow", {}).get(tone, (1.0, 1.0, 1.0))),
                              "strength": GLOW_STRENGTH}
    MATERIALS[f"Glass{tone}"] = {"kind": "glass", "color": lin(sw.GLASS_TINT[tone]), "opacity": 0.32}
    return {"Body": f"{f}_Body", "Trim": f"{f}_Trim", "Glass": f"Glass{tone}", "Glow": f"{f}_Glow"}


def door_materials(door):
    keys = {}
    for slot, spec in door.mats.items():
        kind = spec[0]
        if kind == "finish":
            keys[slot] = finish_materials(spec[1], spec[2])["Body"]
        elif kind == "glass":
            finish_materials("Glass", spec[1])
            keys[slot] = f"Glass{spec[1]}"
        elif kind == "paint":
            keys[slot] = f"Door{door.id}_{slot}"
            MATERIALS[keys[slot]] = {"kind": "paint", "color": lin(spec[1]), "roughness": spec[2], "metallic": spec[3]}
        elif kind == "glow":
            keys[slot] = f"Door{door.id}_{slot}"
            MATERIALS[keys[slot]] = {"kind": "glow", "color": lin(spec[1]), "strength": GLOW_STRENGTH}
        else:
            raise ValueError(f"{door.id}: materiale {kind} non previsto in Unreal")
    return keys


# ---------------------------------------------------------------- mesh

def placeholder(key):
    name = f"M_{PREFIX}_{key}"
    return bpy.data.materials.get(name) or bpy.data.materials.new(name)


MESH_CACHE = {}       # impronta di geometria e materiali -> riga della prima mesh esportata
ICON_OF = {}          # mesh -> icona del primo pezzo (non porta) che la usa
ICONS_DONE = set()    # icone già assegnate a un pezzo che le disegna (make_icons.py le fa una volta sola)


def digest(verts, mb, keys, used):
    h = hashlib.sha1()
    for v in verts:
        h.update(("%.6f,%.6f,%.6f;" % v).encode())
    for f, s, uv in zip(mb.faces, mb.slots, mb.uvs):
        h.update(("%s|%s|%s;" % (",".join(map(str, f)), keys[s], ";".join("%.6f,%.6f" % u for u in uv))).encode())
    return h.hexdigest()


def export_mesh(mb, name, keys, dz=0.0):
    """FBX di una MeshBuilder (slot -> chiave del materiale). Torna mesh, slot e limiti in cm di Unreal.
    Se una mesh uguale (geometria, UV e materiali) è già stata esportata, torna quella.
    Prima toglie le facce coperte da altre sullo stesso piano (sw.remove_covered): in gioco sfarfallerebbero."""
    mb = sw.remove_covered(mb)
    used = list(dict.fromkeys(mb.slots))
    missing = [s for s in used if s not in keys]
    if missing:
        raise KeyError(f"{name}: materiali mancanti {missing}")
    verts = [(v.x, v.y, v.z + dz) for v in mb.verts]
    key = digest(verts, mb, keys, used)
    if key in MESH_CACHE:
        return dict(MESH_CACHE[key])
    me = bpy.data.meshes.new(name)
    me.from_pydata(verts, [], mb.faces)
    me.update()
    for s in used:
        me.materials.append(placeholder(keys[s]))
    index = {s: i for i, s in enumerate(used)}
    uv_layer = me.uv_layers.new(name="UVMap")
    for poly, slot, uv in zip(me.polygons, mb.slots, mb.uvs):
        poly.material_index = index[slot]
        for li, co in zip(poly.loop_indices, uv):
            uv_layer.data[li].uv = co
    obj = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(obj)
    bpy.ops.object.select_all(action="DESELECT")
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj
    bpy.ops.export_scene.fbx(
        filepath=str(MESHES / f"{name}.fbx"), use_selection=True, object_types={"MESH"},
        axis_forward="-Y", axis_up="Z", apply_unit_scale=True, mesh_smooth_type="FACE",
        add_leaf_bones=False, use_triangles=True, bake_anim=False)
    bpy.data.objects.remove(obj, do_unlink=True)
    bpy.data.meshes.remove(me)
    xs, ys, zs = zip(*verts)
    row = {"mesh": name, "slots": {f"M_{PREFIX}_{keys[s]}": keys[s] for s in used},
           "bounds": box_ue((min(xs), min(ys), min(zs)), (max(xs), max(ys), max(zs))),
           "triangles": sum(len(f) - 2 for f in mb.faces)}
    MESH_CACHE[key] = row
    return dict(row)


def claim_icon(row, icon):
    """Icona del pezzo: quella del primo pezzo con la stessa mesh (le porte, con le ante, non la prestano)."""
    owner = ICON_OF.setdefault(row["mesh"], icon) if row["kind"] != "door" else icon
    row["icon"] = owner
    row["icon_owner"] = owner not in ICONS_DONE
    ICONS_DONE.add(owner)


def check_envelope(mb, piece, label):
    """Niente sporgenze: in larghezza entro gli 8 m, in altezza da 0 a h; i blocchi anche entro 8 m in X."""
    W, h, eps = sw.W, piece["h"], 1e-6
    xs = [v.x for v in mb.verts]
    ys = [v.y for v in mb.verts]
    zs = [v.z for v in mb.verts]
    # i triangoli hanno il lato obliquo RIM fuori dalla linea della falda (outline_fns): fino a h + RIM, da -RIM
    zr = sw.RIM if piece["shape"] in ("tris", "fliptris", "corner") else 0.0
    bad = min(ys) < -W - eps or max(ys) > W + eps or min(zs) < -zr - eps or max(zs) > h + zr + eps   # prima di lift_rims
    if piece["shape"] == "block":
        bad = bad or min(xs) < -W - eps or max(xs) > W + eps
    if bad:
        raise RuntimeError(f"{label}: sporge dalla sagoma (X {min(xs):.3f}..{max(xs):.3f}, "
                           f"Y {min(ys):.3f}..{max(ys):.3f}, Z {min(zs):.3f}..{max(zs):.3f})")


# ---------------------------------------------------------------- ingombri (scatole di clearance)

def clearance(piece):
    """Scatola che blocca altri pezzi sovrapposti: la lastra della parete, un po' rientrata dai bordi."""
    t, w, h = sw.T - 0.02, sw.W - 0.05, piece["h"]
    shape = piece["shape"]
    if shape == "block":
        lo, hi, pitch = (-sw.W + 0.01, -sw.W + 0.01, -h / 2 + 0.01), (sw.W - 0.01, sw.W - 0.01, h / 2 - 0.01), 0.0
    elif shape == "tris":          # sotto la diagonale (alta verso +Y di Blender)
        lo, hi, pitch = (-t, 0.0, 0.05), (t, w, h / 2 - 0.05), 0.0
    elif shape == "fliptris":      # sopra la diagonale
        lo, hi, pitch = (-t, -w, h / 2 + 0.05), (t, 0.0, h - 0.05), 0.0
    elif shape == "angular":       # lastra inclinata: scatola ruotata (beccheggio negativo in Unreal) dentro la lastra
        slant = math.hypot(h, piece["depth"])       # piegata (sw.shear), che è spessa T cos(a) in perpendicolare:
        tilt = math.atan2(piece["depth"], h)        # così non scende sotto il pavimento né sale sopra i 4 m
        u = sw.T * math.cos(tilt) - 0.02
        lo, hi = (-u, -w, 0.15), (u, w, slant - 0.15)
        pitch = -math.degrees(tilt)
    else:
        lo, hi, pitch = (-t, -w, 0.05), (t, w, h - 0.05), 0.0
    box = box_ue(lo, hi)
    return {"min": box[0], "max": box[1], "pitch": round(pitch, 4)}


def wall_type(piece):
    return {"tris": "BWT_DIAGONAL_UP", "fliptris": "BWT_DIAGONAL_DOWN"}.get(piece["shape"], "BWT_NORMAL")


# ---------------------------------------------------------------- movimenti delle porte nel sistema di Unreal

def ue_step(step):
    """Passo di Blender -> Unreal (specchio della Y): spostamenti e perni con la Y cambiata di segno,
    rotazioni attorno all'asse specchiato con l'angolo cambiato di segno, scale uguali."""
    out = {"kind": step["kind"], "start": step["a"], "end": step["b"]}
    if step["kind"] == "move":
        out["offset"] = to_ue(step["vec"])
    elif step["kind"] == "rotate":
        ax = step["axis"]
        out.update(axis=[ax[0], -ax[1], ax[2]], degrees=-step["deg"], pivot=to_ue(step["pivot"]))
    else:
        out.update(offset=list(step["vec"]), pivot=to_ue(step["pivot"]))
    return out


def ue_matrix(steps, t):
    """Come ASuperWallsDoor::PoseAt in C++: M = S0 @ S1 @ ..., ogni passo attorno al suo perno."""
    m = Matrix.Identity(4)
    for s in steps:
        e = sd.ease(t, s["start"], s["end"])
        if s["kind"] == "move":
            step = Matrix.Translation(Vector(s["offset"]) * e)
        else:
            p = Vector(s["pivot"])
            if s["kind"] == "rotate":
                core = Matrix.Rotation(math.radians(s["degrees"]) * e, 4, Vector(s["axis"]))
            else:
                core = Matrix.Diagonal([1.0 + v * e for v in s["offset"]] + [1.0])
            step = Matrix.Translation(p) @ core @ Matrix.Translation(-p)
        m = m @ step
    return m


def check_motion(did, mb, steps, ue_steps):
    """Le parti mosse in Unreal devono finire dove le muove Blender (punti convertiti), a ogni t."""
    conv = Matrix.Diagonal((CM, -CM, CM, 1.0))
    worst = 0.0
    for t in (0.0, 0.2, 0.45, 0.7, 0.9, 1.0):
        mb_m, ue_m = sd.motion_matrix(steps, t), ue_matrix(ue_steps, t)
        for v in mb.verts[::7]:
            a = conv @ (mb_m @ Vector(v))
            b = ue_m @ (conv @ Vector(v))
            worst = max(worst, (a - b).length)
    if worst > 0.05:
        raise RuntimeError(f"{did}: movimento convertito diverso di {worst:.3f} cm")
    return worst


def passage(door):
    """Vano chiuso dalle parti mobili (porta chiusa), limitato alla parete: dove sta il blocco quando è chiusa."""
    pts = [v for _, mb, _ in door.parts for v in mb.verts]
    y0, y1 = max(-sw.W, min(p.y for p in pts)), min(sw.W, max(p.y for p in pts))
    z0, z1 = max(0.0, min(p.z for p in pts)), min(4.0, max(p.z for p in pts))
    lo, hi = box_ue((-sw.T, y0, z0), (sw.T, y1, z1))
    center = [(a + b) / 2 for a, b in zip(lo, hi)]
    extent = [(b - a) / 2 for a, b in zip(lo, hi)]
    return {"center": center, "extent": extent}


def door_text(door):
    """Nome, descrizione, secondi per aprirsi e cartella degli asset (quella della 0.1.0, per i salvataggi)."""
    if door.family == "SciFi":
        name, how, seconds = SCIFI_EN[int(door.id[5:])]
        folder = "SciFiDoors"
    else:
        base = door.id.replace("Light", "").replace("Dark", "")
        tone = "Light" if door.id.endswith("Light") else "Dark"
        label, how, seconds = DOOR_EN[base]
        name = f"{tone} {label}"
        folder = "Doors"
    text = how + DOOR_NOTE + (SINK_NOTE if door.id in SINKS else "")
    return name, text.strip(), seconds, folder


def set_label(door_name):
    """Nome della serie: il nome della porta senza " Door" (es. "Light Vault", "Sci-fi Floor Hatch")."""
    return door_name[:-5] if door_name.endswith(" Door") else door_name


# ---------------------------------------------------------------- fondazioni e tetti

def found_rows(mb, pid, mesh_name, keys, **values):
    """Mesh e riga di un pezzo di fondazione o di tetto: classe, ologramma, misure e ingombro come il pezzo del
    gioco corrispondente (superwalls_found.ue_spec)."""
    spec = sf.ue_spec(pid)
    row = export_mesh(mb, mesh_name, keys, dz=spec["dz"])
    lo, hi = spec["box"]
    box = box_ue(lo, hi)
    row.update(kind=spec["base"], piece=pid, hologram=spec["hologram"], width=spec["width"], depth=spec["depth"],
               height=spec["height"], elevation=spec["elevation"], inverted=spec["inverted"], double=spec["double"],
               roof=spec["roof"], size=spec["size"], clearance={"min": box[0], "max": box[1], "pitch": 0.0},
               **values)
    return row


# ---------------------------------------------------------------- tutto

def piece_row(row, piece, **values):
    block = piece["shape"] == "block"
    row.update(kind="block" if block else "wall", piece=piece["id"], clearance=clearance(piece), width=800.0,
               height=piece["h"] * CM, depth=800.0, wall_type=wall_type(piece),
               angular_depth=piece.get("depth", 0.0) * CM, **values)
    return row


def main():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.context.scene.unit_settings.system = "METRIC"
    bpy.context.scene.unit_settings.scale_length = 1.0
    MESHES.mkdir(parents=True, exist_ok=True)
    for old in MESHES.glob("*.fbx"):
        old.unlink()
    groups, pieces = [], []
    for style in sw.STYLE_ORDER:
        for tone in TONES:
            groups.append({"id": f"{style}{tone}", "name": f"{tone} {style}", "category": "Walls",
                           "priority": float(len(groups))})
    # finiture: 9 stili x chiaro/scuro, 14 pezzi
    for style in sw.STYLE_ORDER:
        for k, pid in enumerate(PIECES_V1):
            piece = sw.PIECE[pid]
            mb = sw.build(style, pid)
            check_envelope(mb, piece, f"{style}_{pid}")
            label, cost, text = PIECE_EN[pid]
            block = piece["shape"] == "block"
            mb = sw.lift_rims(mb, piece["h"], block)
            for tone in TONES:
                keys = finish_materials(style, tone)
                finish = f"{style}{tone}"
                row = export_mesh(mb, f"SM_{PREFIX}_{finish}_{pid}", keys, dz=-piece["h"] / 2 if block else 0.0)
                piece_row(row, piece, id=f"{finish}_{pid}", group=finish, folder=finish, category="Walls",
                          priority=k, style=style, tone=tone, name=f"{tone} {style} {label}", cost=cost,
                          description=f"{text} {style} style, {tone.lower()} finish." + ("" if block else WALL_NOTE))
                claim_icon(row, f"I_{PREFIX}_{finish}_{pid}")
                pieces.append(row)
        print(f"ESPORTATO stile {style}", flush=True)
    # porte apribili, ognuna nella sottocategoria della sua serie (asset nelle cartelle della 0.1.0)
    worst = 0.0
    door_names = {}
    for did in sd.ENTRIES:
        door = sd.build(did)
        if len(door.parts) > MAX_PARTS:
            raise RuntimeError(f"{did}: {len(door.parts)} parti mobili, al massimo {MAX_PARTS}")
        keys = door_materials(door)
        row = export_mesh(sw.lift_rims(door.static, sd.H), f"SM_{PREFIX}_Door{did}", keys)
        parts = []
        for n, (_, mb, steps) in enumerate(door.parts):
            part = export_mesh(mb, f"SM_{PREFIX}_Door{did}_P{n}", keys)
            part["steps"] = [ue_step(s) for s in steps]
            worst = max(worst, check_motion(did, mb, steps, part["steps"]))
            parts.append(part)
        name, text, seconds, folder = door_text(door)
        door_names[did] = name
        row.update(id=f"Door{did}", kind="door", group=f"Set{did}", folder=folder, category="Doors", priority=0,
                   name=name, cost=DOOR_COST, description=text,
                   clearance=clearance(sw.PIECE["Wall8x4"]), width=800.0, height=400.0, depth=800.0,
                   wall_type="BWT_NORMAL", angular_depth=0.0, parts=parts, passage=passage(door),
                   open_seconds=seconds)
        claim_icon(row, f"I_{PREFIX}_Door{did}")
        pieces.append(row)
    # serie a tema: i 14 pezzi di ogni porta
    for tid in ss.THEMES:
        keys = door_materials(ss.Palette(tid))
        style, tone = ss.finish(tid)
        group = f"Set{tid}"
        label_set = set_label(door_names[tid])
        groups.append({"id": group, "name": label_set, "category": "Doors", "priority": float(len(groups))})
        for k, pid in enumerate(ss.SET_PIECES):
            piece = sw.PIECE[pid]
            mb = ss.build(tid, pid)
            check_envelope(mb, piece, f"{tid}_{pid}")
            label, cost, text = PIECE_EN[pid]
            block = piece["shape"] == "block"
            mb = sw.lift_rims(mb, piece["h"], block)
            own = f"{tid}_{pid}" if pid in ss.OPENING_PIECES else f"Plain{style}{tone}_{pid}"
            row = export_mesh(mb, f"SM_{PREFIX}_{own}", keys, dz=-piece["h"] / 2 if block else 0.0)
            piece_row(row, piece, id=f"{tid}_{pid}", group=group, folder=group, category="Doors",
                      priority=k + 1, theme=tid, style=style, tone=tone, name=f"{label_set} {label}", cost=cost,
                      description=f"{text} Part of the {label_set} set: same wall, frames and lights as the "
                                  f"{door_names[tid]}." + ("" if block else WALL_NOTE))
            claim_icon(row, f"I_{PREFIX}_{own}")
            pieces.append(row)
        print(f"ESPORTATA serie {tid}", flush=True)
    # fondazioni e tetti: 54 pezzi per finitura e per serie, nella categoria "Super Foundations"
    for style in sw.STYLE_ORDER:
        for tone in TONES:
            groups.append({"id": f"Found{style}{tone}", "name": f"{tone} {style}", "category": "Foundations",
                           "priority": float(len(groups))})
    for tid in ss.THEMES:
        groups.append({"id": f"FoundSet{tid}", "name": set_label(door_names[tid]), "category": "Foundations",
                       "priority": float(len(groups))})
    for style in sw.STYLE_ORDER:
        for k, p in enumerate(sf.PIECES):
            pid = p["id"]
            mb = sf.export_mesh(style, pid)
            label, cost, text = FOUND_EN[pid]
            for tone in TONES:
                keys = finish_materials(style, tone)
                finish = f"{style}{tone}"
                row = found_rows(mb, pid, f"SM_{PREFIX}_{finish}_{pid}", keys, id=f"{finish}_{pid}",
                                 group=f"Found{finish}", folder=f"Found{finish}", category="Foundations", priority=k,
                                 style=style, tone=tone, name=f"{tone} {style} {label}", cost=cost,
                                 description=f"{text} {style} style, {tone.lower()} finish." + FOUND_NOTE[p["cls"]])
                claim_icon(row, f"I_{PREFIX}_{finish}_{pid}")
                pieces.append(row)
        print(f"ESPORTATE fondazioni {style}", flush=True)
    for tid in ss.THEMES:
        keys = door_materials(ss.Palette(tid))
        label_set = set_label(door_names[tid])
        for k, p in enumerate(sf.PIECES):
            pid = p["id"]
            label, cost, text = FOUND_EN[pid]
            row = found_rows(sf.export_mesh(None, pid, tid), pid, f"SM_{PREFIX}_{tid}_{pid}", keys,
                             id=f"{tid}_{pid}", group=f"FoundSet{tid}", folder=f"FoundSet{tid}",
                             category="Foundations", priority=k, theme=tid, name=f"{label_set} {label}", cost=cost,
                             description=f"{text} Part of the {label_set} set: same surface, frames and lights as "
                                         f"the {door_names[tid]}." + FOUND_NOTE[p["cls"]])
            claim_icon(row, f"I_{PREFIX}_{tid}_{pid}")
            pieces.append(row)
        print(f"ESPORTATE fondazioni serie {tid}", flush=True)
    data = {"categories": CATEGORIES, "groups": groups, "obsolete_groups": OBSOLETE_GROUPS,
            "materials": MATERIALS, "pieces": pieces,
            "textures": sorted({m[k] for m in MATERIALS.values() if m["kind"] == "textured"
                                for k in ("base_color", "normal")})}
    (ART / "SuperWalls.json").write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    tris = sum(p["triangles"] + sum(q["triangles"] for q in p.get("parts", [])) for p in pieces)
    icons = sum(1 for p in pieces if p["icon_owner"])
    print(f"EXPORT OK {len(pieces)} pezzi, {len(list(MESHES.glob('*.fbx')))} FBX, {icons} icone, "
          f"{len(MATERIALS)} materiali, {tris} triangoli, scarto movimenti {worst:.4f} cm", flush=True)


main()
