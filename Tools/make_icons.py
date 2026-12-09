"""Icone del menu di costruzione di Super Walls (Blender 5.2, Cycles): 256 x 256 px, sfondo trasparente.

    blender -b --factory-startup -P Tools/make_icons.py [-- <testo>]

Una icona per pezzo e finitura, una per porta (aperta a metà) e una per pezzo delle serie a tema delle porte
(i pezzi con la stessa mesh di un altro usano la sua icona: lo dice "icon_owner" nel JSON), con gli stessi
materiali delle anteprime,
vista di tre quarti dal lato esterno e inquadrata col pezzo intero (la rampa da destra, dove il lato alto è vicino:
da sinistra il triangolo si vede quasi di taglio). Con <testo> rifà solo le icone il cui id lo
contiene (per esempio "Door" o "GreekDark"); con "fondazioni" solo fondazioni e tetti. Legge Art/SuperWalls.json (scritto da export_unreal.py) e scrive
Art/Icons/I_SuperWalls_<id>.png più le icone delle due categorie del menu (I_SuperWalls_Category.png, che è
anche quella della milestone, I_SuperWalls_CategoryDoors.png e I_SuperWalls_CategoryFoundations.png), copiate
da tre icone dei pezzi. Fondazioni e tetti (dalla 0.3.0) si vedono un po' più dall'alto.
"""
import json
import math
import shutil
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
ICONS = ART / "Icons"
SIZE = 256
SAMPLES = 48
VIEW = Vector((1.0, -0.78, 0.62)).normalized()     # dal lato esterno (+X), un po' da sinistra e dall'alto
VIEWS = {"Tris8x4": Vector((1.0, 0.78, 0.62)).normalized()}   # eccezioni per pezzo
CATEGORY_FROM = {"Category": "CyberpunkLight_Window8x4", "CategoryDoors": "DoorSciFiDark",
                 "CategoryFoundations": "CyberpunkLight_QuarterPipe8x4"}
FOUND_VIEW = Vector((0.85, -1.0, 0.75)).normalized()   # fondazioni e tetti: un po' più dall'alto, dal lato del piede
args = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []


def setup():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    sc = bpy.context.scene
    prefs = bpy.context.preferences.addons["cycles"].preferences
    device = "CPU"
    for kind in ("OPTIX", "CUDA"):
        try:
            prefs.compute_device_type = kind
            prefs.get_devices()
            if any(d.type == kind for d in prefs.devices):
                for d in prefs.devices:
                    d.use = d.type == kind
                device = "GPU"
                break
        except TypeError:
            continue
    sc.render.engine = "CYCLES"
    sc.cycles.device = device
    sc.cycles.samples = SAMPLES
    sc.cycles.use_denoising = True
    sc.render.resolution_x = sc.render.resolution_y = SIZE
    sc.render.film_transparent = True
    sc.render.image_settings.file_format = "PNG"
    sc.render.image_settings.color_mode = "RGBA"
    sc.view_settings.view_transform = "AgX"
    sc.view_settings.look = "AgX - Medium High Contrast"
    world = bpy.data.worlds.new("Icone")
    sc.world = world
    world.use_nodes = True
    bg = world.node_tree.nodes["Background"]
    bg.inputs["Color"].default_value = (0.62, 0.68, 0.78, 1.0)
    bg.inputs["Strength"].default_value = 0.9
    bpy.ops.object.light_add(type="SUN", rotation=(math.radians(48), 0, math.radians(-25)))
    sun = bpy.context.active_object
    sun.data.energy = 4.2
    sun.data.angle = math.radians(6)
    cam_data = bpy.data.cameras.new("Camera")
    cam_data.type = "ORTHO"
    cam = bpy.data.objects.new("Camera", cam_data)
    sc.collection.objects.link(cam)
    sc.camera = cam
    print("ICONE dispositivo", device, flush=True)
    return cam


def frame(cam, objects, view=VIEW):
    """Camera ortogonale lungo view, centrata sul pezzo e larga quanto basta a contenerlo."""
    pts = [o.matrix_world @ v.co for o in objects for v in o.data.vertices]
    center = sum(pts, Vector()) / len(pts)
    rot = (-view).to_track_quat("-Z", "Y")
    right, up = rot @ Vector((1, 0, 0)), rot @ Vector((0, 1, 0))
    xs = [(p - center).dot(right) for p in pts]
    ys = [(p - center).dot(up) for p in pts]
    mid = center + right * (max(xs) + min(xs)) / 2 + up * (max(ys) + min(ys)) / 2
    cam.data.ortho_scale = max(max(xs) - min(xs), max(ys) - min(ys)) * 1.1
    cam.location = mid + view * 60.0
    cam.rotation_euler = rot.to_euler()
    cam.data.clip_end = 200.0


def render(path):
    bpy.context.scene.render.filepath = str(path)
    bpy.ops.render.render(write_still=True)


def clear(objects):
    for o in objects:
        me = o.data
        bpy.data.objects.remove(o, do_unlink=True)
        bpy.data.meshes.remove(me)


def main():
    rows = json.loads((ART / "SuperWalls.json").read_text(encoding="utf-8"))["pieces"]
    ICONS.mkdir(parents=True, exist_ok=True)
    cam = setup()
    done = 0
    geometry = {}
    palettes = {}
    for row in rows:
        if args and args[0] == "fondazioni":
            if row.get("piece") not in sf.PIECE:
                continue
        elif args and args[0] not in row["id"]:
            continue
        if not row.get("icon_owner", True):
            continue
        out = ICONS / f"{row['icon']}.png"
        if row["kind"] == "door":
            door = sd.build(row["id"][4:])
            objs = sd.DoorObjects(door, Matrix.Identity(4))
            objs.pose(0.6)
            objects = [objs.static] + [o for o, _ in objs.parts]
        elif row["piece"] in sf.PIECE:
            tid = row.get("theme")
            if tid:
                if tid not in palettes:
                    palettes[tid] = ss.blender_materials(tid)
                mats = palettes[tid]
                objects = [sd.to_object(sf.export_mesh(None, row["piece"], tid), f"I_{row['id']}", mats)]
            else:
                objects = [sw.to_object(sf.export_mesh(row["style"], row["piece"]), f"I_{row['id']}",
                                        sw.materials(row["style"], row["tone"]))]
            frame(cam, objects, FOUND_VIEW)
            render(out)
            clear(objects)
            done += 1
            print(f"ICONA {done} {out.name}", flush=True)
            continue
        elif row.get("theme"):
            tid = row["theme"]
            if tid not in palettes:
                palettes[tid] = ss.blender_materials(tid)
            objects = [sd.to_object(ss.build(tid, row["piece"]), f"I_{row['id']}", palettes[tid])]
        else:
            style, tone, pid = row["style"], row["tone"], row["piece"]
            key = (style, pid)
            if key not in geometry:
                geometry = {key: sw.build(style, pid)}
            objects = [sw.to_object(geometry[key], f"I_{row['id']}", sw.materials(style, tone))]
        frame(cam, objects, VIEWS.get(row.get("piece"), VIEW))
        render(out)
        clear(objects)
        done += 1
        print(f"ICONA {done} {out.name}", flush=True)
    for name, source in CATEGORY_FROM.items():
        icon = ICONS / f"I_{sw.PREFIX}_{source}.png"
        if icon.exists():
            shutil.copyfile(icon, ICONS / f"I_{sw.PREFIX}_{name}.png")
    print(f"ICONE OK {done}", flush=True)


main()
