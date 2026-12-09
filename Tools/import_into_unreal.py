"""Crea gli asset di Super Walls nel progetto starter di SML (Python di Unreal, UnrealEditor-Cmd senza finestra).

Legge Art/SuperWalls.json e Art/Meshes/*.fbx (Tools/export_unreal.py), Art/Icons/*.png (Tools/make_icons.py) e
le texture 4K di Art/ (Tools/make_textures.py). Prepara per Alpakit: texture, quattro materiali base con le
loro istanze, mesh con collisione complessa, i Blueprint dei pezzi (pareti, blocchi, porte; dalla 0.3.0 anche
fondazioni, rampe e tetti) con mesh, ingombri e movimenti, descrittori, ricette, le tre categorie del menu
("Super Walls" con le finiture, "Super Doors" con le porte e le loro serie, "Super Foundations" con fondazioni e
tetti di finiture e serie) e le sottocategorie, la milestone e il modulo Init_SuperWalls. Gli asset di ogni pezzo
stanno in Build/<cartella>: le porte restano nelle cartelle della 0.1.0 (Doors, SciFiDoors) anche se nel menu
stanno con la loro serie, così le porte già costruite nei salvataggi restano al loro posto.
La cartella Art è grande (texture 4K): si legge da work/SuperWalls/Art, senza copiarla in work/SML/Mods.
Tutti i testi visibili in gioco sono in inglese.
"""

import json
import math
from pathlib import Path

import unreal

ROOT = Path(__file__).resolve().parents[1]
ART = ROOT / "Art" if (ROOT / "Art").is_dir() else ROOT.parents[2] / "SuperWalls" / "Art"
MOUNT = "/SuperWalls"
PREFIX = "SuperWalls"
ASSETS = unreal.EditorAssetLibrary
BLUEPRINTS = unreal.BlueprintEditorLibrary
TOOLS = unreal.AssetToolsHelpers.get_asset_tools()
MEL = unreal.MaterialEditingLibrary
MILESTONE_COST = 100


def required(value, message):
    if value is None or value is False:
        raise RuntimeError(message)
    return value


def set_props(obj, **properties):
    for prop, value in properties.items():
        try:
            obj.set_editor_property(prop, value)
        except Exception as original:
            # Le proprietà native di FactoryGame possono avere il nome originale (mDisplayName...).
            if not prop.startswith("m_") or "Failed to find property" not in str(original):
                raise
            native_name = "m" + "".join(word[:1].upper() + word[1:] for word in prop[2:].split("_"))
            try:
                obj.set_editor_property(native_name, value)
            except Exception:
                raise original


def get_prop(obj, prop):
    try:
        return obj.get_editor_property(prop)
    except Exception:
        native_name = "m" + "".join(word[:1].upper() + word[1:] for word in prop[2:].split("_"))
        return obj.get_editor_property(native_name)


def save(asset, label):
    required(ASSETS.save_loaded_asset(asset, only_if_is_dirty=False), f"Salvataggio fallito: {label}")


def get_blueprint(path, parent):
    asset = ASSETS.load_asset(path) if ASSETS.does_asset_exist(path) else (
        BLUEPRINTS.create_blueprint_asset_with_parent(path, parent)
    )
    required(asset, f"Blueprint non creato: {path}")
    cls = required(BLUEPRINTS.generated_class(asset), f"Classe assente: {path}")
    return asset, cls, unreal.get_default_object(cls)


def write_blueprint(path, parent, **values):
    asset, cls, defaults = get_blueprint(path, parent)
    set_props(defaults, **values)
    save(asset, path)
    return cls


def native(name):
    path = f"/Script/{PREFIX}.{name}"
    return required(unreal.load_class(None, path), f"Classe nativa non compilata: {path}")


def vanilla(path):
    return required(ASSETS.load_blueprint_class(f"/Game/FactoryGame/{path}"), f"Risorsa del gioco assente: {path}")


def item(cls, amount):
    entry = unreal.ItemAmount()
    set_props(entry, item_class=cls, amount=amount)
    return entry


def vec(values):
    return unreal.Vector(*[float(v) for v in values])


# ---------------------------------------------------------------- texture e icone

def import_texture(filename, folder, normal=False, icon=False, refresh=False):
    path = f"{folder}/{filename.stem}"
    if ASSETS.does_asset_exist(path) and not refresh:
        return required(ASSETS.load_asset(path), path)
    task = unreal.AssetImportTask()
    set_props(task, filename=str(filename), destination_path=folder, destination_name=filename.stem,
              replace_existing=True, automated=True, save=False)
    TOOLS.import_asset_tasks([task])
    texture = required(ASSETS.load_asset(path), f"Importazione fallita: {filename.name}")
    if normal:
        set_props(texture, srgb=False, flip_green_channel=True,
                  compression_settings=unreal.TextureCompressionSettings.TC_NORMALMAP,
                  lod_group=unreal.TextureGroup.TEXTUREGROUP_WORLD_NORMAL_MAP)
    elif icon:
        set_props(texture, lod_group=unreal.TextureGroup.TEXTUREGROUP_UI,
                  mip_gen_settings=unreal.TextureMipGenSettings.TMGS_NO_MIPMAPS)
    save(texture, path)
    return texture


# ---------------------------------------------------------------- materiali base e istanze

def material_node(material, cls, x, y, **props):
    node = MEL.create_material_expression(material, cls, x, y)
    set_props(node, **props)
    return node


def scalar(material, name, value, x, y):
    return material_node(material, unreal.MaterialExpressionScalarParameter, x, y, parameter_name=name,
                         default_value=value)


def color(material, name, value, x, y):
    return material_node(material, unreal.MaterialExpressionVectorParameter, x, y, parameter_name=name,
                         default_value=unreal.LinearColor(*value, 1.0))


def connect(node, output, prop, label):
    required(MEL.connect_material_property(node, output, prop), f"{label}: collegamento {prop} fallito")


def master_material(kind, defaults):
    """Materiale base M_SuperWalls_<Kind> con i parametri delle istanze; si ricrea a ogni esecuzione."""
    name = f"M_{PREFIX}_{kind}"
    folder = f"{MOUNT}/Materials"
    path = f"{folder}/{name}"
    if ASSETS.does_asset_exist(path):
        material = required(ASSETS.load_asset(path), path)
        MEL.delete_all_material_expressions(material)
    else:
        material = required(TOOLS.create_asset(name, folder, unreal.Material, unreal.MaterialFactoryNew()), path)
    P = unreal.MaterialProperty
    if kind == "Textured":
        base = material_node(material, unreal.MaterialExpressionTextureSampleParameter2D, -700, -200,
                             parameter_name="BaseColor", texture=defaults["base_color"])
        tint = color(material, "Tint", (1.0, 1.0, 1.0), -700, 40)
        mul = material_node(material, unreal.MaterialExpressionMultiply, -360, -120)
        MEL.connect_material_expressions(base, "RGB", mul, "A")
        MEL.connect_material_expressions(tint, "", mul, "B")
        connect(mul, "", P.MP_BASE_COLOR, name)
        normal = material_node(material, unreal.MaterialExpressionTextureSampleParameter2D, -700, 240,
                               parameter_name="Normal", texture=defaults["normal"],
                               sampler_type=unreal.MaterialSamplerType.SAMPLERTYPE_NORMAL)
        connect(normal, "RGB", P.MP_NORMAL, name)
        connect(scalar(material, "Roughness", 0.8, -360, 120), "", P.MP_ROUGHNESS, name)
        connect(scalar(material, "Metallic", 0.0, -360, 200), "", P.MP_METALLIC, name)
    elif kind == "Paint":
        connect(color(material, "Color", (0.5, 0.5, 0.5), -400, -100), "", P.MP_BASE_COLOR, name)
        connect(scalar(material, "Roughness", 0.5, -400, 60), "", P.MP_ROUGHNESS, name)
        connect(scalar(material, "Metallic", 0.0, -400, 140), "", P.MP_METALLIC, name)
    elif kind == "Glass":
        set_props(material, blend_mode=unreal.BlendMode.BLEND_TRANSLUCENT,
                  translucency_lighting_mode=unreal.TranslucencyLightingMode.TLM_SURFACE)
        connect(color(material, "Color", (0.8, 0.9, 0.95), -400, -100), "", P.MP_BASE_COLOR, name)
        connect(scalar(material, "Opacity", 0.3, -400, 60), "", P.MP_OPACITY, name)
        connect(scalar(material, "Roughness", 0.05, -400, 140), "", P.MP_ROUGHNESS, name)
        connect(scalar(material, "Metallic", 0.0, -400, 220), "", P.MP_METALLIC, name)
    elif kind == "Glow":
        set_props(material, shading_model=unreal.MaterialShadingModel.MSM_UNLIT)
        tint = color(material, "Color", (1.0, 1.0, 1.0), -600, -100)
        strength = scalar(material, "Strength", 8.0, -600, 60)
        mul = material_node(material, unreal.MaterialExpressionMultiply, -300, -40)
        MEL.connect_material_expressions(tint, "", mul, "A")
        MEL.connect_material_expressions(strength, "", mul, "B")
        connect(mul, "", P.MP_EMISSIVE_COLOR, name)
    MEL.recompile_material(material)
    save(material, path)
    return material


def material_instance(key, spec, masters, textures):
    name = f"MI_{PREFIX}_{key}"
    folder = f"{MOUNT}/Materials/Instances"
    path = f"{folder}/{name}"
    if ASSETS.does_asset_exist(path):
        mi = required(ASSETS.load_asset(path), path)
    else:
        mi = required(TOOLS.create_asset(name, folder, unreal.MaterialInstanceConstant,
                                         unreal.MaterialInstanceConstantFactoryNew()), path)
    kind = spec["kind"]
    MEL.set_material_instance_parent(mi, masters[kind])
    if kind == "textured":
        MEL.set_material_instance_texture_parameter_value(mi, "BaseColor", textures[spec["base_color"]])
        MEL.set_material_instance_texture_parameter_value(mi, "Normal", textures[spec["normal"]])
    if kind in ("paint", "glass", "glow"):
        MEL.set_material_instance_vector_parameter_value(mi, "Color", unreal.LinearColor(*spec["color"], 1.0))
    if "roughness" in spec:
        MEL.set_material_instance_scalar_parameter_value(mi, "Roughness", float(spec["roughness"]))
    if "metallic" in spec:
        MEL.set_material_instance_scalar_parameter_value(mi, "Metallic", float(spec["metallic"]))
    if kind == "glass":
        MEL.set_material_instance_scalar_parameter_value(mi, "Opacity", float(spec["opacity"]))
    if kind == "glow":
        MEL.set_material_instance_scalar_parameter_value(mi, "Strength", float(spec["strength"]))
    MEL.update_material_instance(mi)
    save(mi, path)
    return mi


# ---------------------------------------------------------------- mesh

def mesh_options():
    option = unreal.FbxImportUI()
    set_props(option, automated_import_should_detect_type=False,
              mesh_type_to_import=unreal.FBXImportType.FBXIT_STATIC_MESH,
              import_mesh=True, import_as_skeletal=False, import_materials=False, import_textures=False,
              reset_to_fbx_on_material_conflict=True)
    data = option.get_editor_property("static_mesh_import_data")
    set_props(data, auto_generate_collision=False, combine_meshes=True, generate_lightmap_u_vs=False,
              reorder_material_to_fbx_order=True, convert_scene=True, convert_scene_unit=True,
              force_front_x_axis=False, remove_degenerates=True)
    return option


def import_meshes(rows, folder):
    """Importa (sempre di nuovo) gli FBX delle righe a gruppi; torna nome -> mesh."""
    meshes = {}
    for start in range(0, len(rows), 24):
        tasks = []
        for row in rows[start:start + 24]:
            task = unreal.AssetImportTask()
            set_props(task, filename=str(ART / "Meshes" / f"{row['mesh']}.fbx"), destination_path=folder,
                      destination_name=row["mesh"], replace_existing=True, automated=True, save=False,
                      factory=unreal.FbxFactory(), options=mesh_options())
            tasks.append(task)
        TOOLS.import_asset_tasks(tasks)
        for row in rows[start:start + 24]:
            path = f"{folder}/{row['mesh']}"
            meshes[row["mesh"]] = required(ASSETS.load_asset(path), f"Importazione fallita: {row['mesh']}")
    return meshes


def finish_mesh(mesh, row, instances, collision):
    name = row["mesh"]
    box = mesh.get_bounding_box()
    measured = [(box.min.x, box.min.y, box.min.z), (box.max.x, box.max.y, box.max.z)]
    if any(abs(a - b) > 2.0 for got, want in zip(measured, row["bounds"]) for a, b in zip(got, want)):
        raise RuntimeError(f"{name}: misure importate {measured}, attese {row['bounds']} in cm.")
    for slot, key in row["slots"].items():
        index = mesh.get_material_index(slot)
        if index < 0:
            raise RuntimeError(f"{name}: manca lo slot {slot}.")
        mesh.set_material(index, instances[key])
    if collision:
        body = required(mesh.get_editor_property("body_setup"), f"{name}: niente BodySetup")
        body.set_editor_property("collision_trace_flag", unreal.CollisionTraceFlag.CTF_USE_COMPLEX_AS_SIMPLE)
    save(mesh, name)


# ---------------------------------------------------------------- pezzi

def clearance(spec):
    """Ingombro (FGClearanceData) dal testo, nel formato del copia e incolla dell'editor: i suoi campi sono
    EditDefaultsOnly e Python non li lascia scrivere su una struttura creata qui (né campo per campo né dal
    costruttore). La rotazione è solo un beccheggio: in Unreal FRotator(p, 0, 0) è il quaternione
    (0, -sin(p/2), 0, cos(p/2)).
    Tipo Soft come le pareti, le porte e le fondazioni del gioco (Build_Wall_8x4_01, Build_Wall_Door_8x4_01,
    Build_Foundation_8x4_01: CT_Soft con SCOR_Default): i pezzi si compenetrano fra loro e con le macchine con
    l'ologramma arancione invece di essere bloccati in rosso. Con CT_Default (fino alla 0.2.0) erano bloccate due pareti
    ad angolo (i box si sovrappongono in un quadrato di 18 cm) e le pareti dentro le macchine."""
    def num(value):
        return f"{float(value):.6f}"
    lo, hi = spec["min"], spec["max"]
    half = math.radians(float(spec["pitch"])) / 2.0
    text = ("(Type=CT_Soft,SoftClearanceResponse=SCOR_Default,"
            f"ClearanceBox=(Min=(X={num(lo[0])},Y={num(lo[1])},Z={num(lo[2])}),"
            f"Max=(X={num(hi[0])},Y={num(hi[1])},Z={num(hi[2])}),IsValid=True),"
            f"RelativeTransform=(Rotation=(X=0,Y={num(-math.sin(half))},Z=0,W={num(math.cos(half))}),"
            "Translation=(X=0,Y=0,Z=0),Scale3D=(X=1,Y=1,Z=1)))")
    data = unreal.FGClearanceData()
    required(data.import_text(text), f"Ingombro non letto: {text}")
    return data


STEP_KINDS = {"move": "MOVE", "rotate": "ROTATE", "scale": "SCALE"}


def part_motion(steps):
    out = []
    for spec in steps:
        step = unreal.SuperWallsMotionStep()
        set_props(step, kind=getattr(unreal.SuperWallsStepKind, STEP_KINDS[spec["kind"]]),
                  start=float(spec["start"]), end=float(spec["end"]))
        if "offset" in spec:
            set_props(step, offset=vec(spec["offset"]))
        if "axis" in spec:
            set_props(step, axis=vec(spec["axis"]), degrees=float(spec["degrees"]))
        if "pivot" in spec:
            set_props(step, pivot=vec(spec["pivot"]))
        out.append(step)
    motion = unreal.SuperWallsPartMotion()
    set_props(motion, steps=out)
    return motion


def set_component_mesh(defaults, component, mesh, label):
    comp = required(defaults.get_editor_property(component), f"{label}: componente {component} assente")
    comp.set_editor_property("static_mesh", mesh)


def build_piece(row, bases, holograms, meshes):
    folder = f"{MOUNT}/Build/{row['folder']}"
    path = f"{folder}/Build_{PREFIX}_{row['id']}"
    asset, cls, defaults = get_blueprint(path, bases[row["kind"]])
    set_props(defaults, m_display_name=row["name"], m_description=row["description"],
              m_clearance_data=[clearance(row["clearance"])])
    hologram = holograms[row.get("hologram", "block" if row["kind"] == "block" else "wall")]
    if row["kind"] == "block":
        set_props(defaults, m_hologram_class=hologram, m_width=row["width"], m_depth=row["depth"],
                  m_height=row["height"], m_elevation=0.0, m_is_frame=False)
    elif row["kind"] == "ramp":
        # rampe, rampe rovesciate e doppie, scale e tetti: come Build_Ramp_Concrete_*, Build_Roof_Orange_*
        set_props(defaults, m_hologram_class=hologram, m_width=row["width"], m_depth=row["depth"],
                  m_height=row["height"], m_elevation=row["elevation"], m_is_frame=False,
                  m_is_inverted=row["inverted"], m_is_double_ramp=row["double"], m_is_roof=row["roof"])
    elif row["kind"] == "corner":
        # angoli dei tetti: come Build_Roof_Orange_InCorner_* / _OutCorner_*
        set_props(defaults, m_hologram_class=hologram, m_size=row["size"], m_height=row["height"],
                  m_is_inverted=row["inverted"])
    else:
        set_props(defaults, m_hologram_class=holograms["wall"], m_width=row["width"], m_height=row["height"],
                  m_elevation=0.0, m_angular_depth=float(row["angular_depth"]),
                  m_wall_type=getattr(unreal.BuildableWallType, row["wall_type"]))
    set_component_mesh(defaults, "wall_mesh", meshes[row["mesh"]], path)
    if row["kind"] == "door":
        parts = row["parts"]
        for index in range(8):
            set_component_mesh(defaults, f"part{index}", meshes[parts[index]["mesh"]] if index < len(parts) else None,
                               path)
        set_props(defaults, motions=[part_motion(part["steps"]) for part in parts],
                  passage_center=vec(row["passage"]["center"]), passage_extent=vec(row["passage"]["extent"]),
                  open_seconds=float(row["open_seconds"]))
    save(asset, path)
    return cls


def check_piece(cls, row):
    """Rilegge dal Blueprint salvato mesh e dati: l'ologramma del gioco copia la mesh dal componente."""
    defaults = unreal.get_default_object(cls)
    mesh = defaults.get_editor_property("wall_mesh").get_editor_property("static_mesh")
    if mesh is None or mesh.get_name() != row["mesh"]:
        raise RuntimeError(f"{row['id']}: mesh del componente {mesh}, attesa {row['mesh']}")
    boxes = get_prop(defaults, "m_clearance_data")
    if len(boxes) != 1:
        raise RuntimeError(f"{row['id']}: ingombro non salvato")
    box = boxes[0].get_editor_property("clearance_box")
    got = [box.min.x, box.min.y, box.min.z, box.max.x, box.max.y, box.max.z]
    want = [float(v) for v in list(row["clearance"]["min"]) + list(row["clearance"]["max"])]
    pitch = boxes[0].get_editor_property("relative_transform").rotation.rotator().pitch
    if (not box.get_editor_property("is_valid") or any(abs(a - b) > 0.01 for a, b in zip(got, want))
            or abs(pitch - float(row["clearance"]["pitch"])) > 0.01):
        raise RuntimeError(f"{row['id']}: ingombro salvato {got} beccheggio {pitch}, atteso {want} {row['clearance']['pitch']}")
    kind = boxes[0].get_editor_property("type")
    if "CT_SOFT" not in str(kind).upper():
        raise RuntimeError(f"{row['id']}: ingombro di tipo {kind}, atteso Soft (CT_Soft) come le pareti del gioco")
    if row["kind"] == "door":
        if len(defaults.get_editor_property("motions")) != len(row["parts"]):
            raise RuntimeError(f"{row['id']}: movimenti non salvati")
        part = defaults.get_editor_property("part0").get_editor_property("static_mesh")
        if part is None or part.get_name() != row["parts"][0]["mesh"]:
            raise RuntimeError(f"{row['id']}: mesh della prima parte {part}")


def main():
    data = json.loads((ART / "SuperWalls.json").read_text(encoding="utf-8"))
    pieces = data["pieces"]
    bases = {"wall": native(f"{PREFIX}Wall"), "block": native(f"{PREFIX}Block"), "door": native(f"{PREFIX}Door"),
             "ramp": native(f"{PREFIX}Ramp"), "corner": native(f"{PREFIX}Corner")}
    descriptor_base, recipe_base, schematic_base, module_base = (
        native(f"{PREFIX}{name}") for name in ("Descriptor", "Recipe", "Schematic", "WorldModule"))
    holograms = {"wall": vanilla("Buildable/Building/-Shared/Holo_Wall"),
                 "block": vanilla("Buildable/Building/-Shared/Holo_Foundation"),
                 # angoli di rampa: ologramma nativo, come Build_Ramp_UpCorner_Concrete_*
                 "FGFoundationHologram": required(unreal.load_class(None, "/Script/FactoryGame.FGFoundationHologram"),
                                                  "FGFoundationHologram assente")}
    for name in ("Holo_Foundation", "Holo_Ramp", "Holo_RampDouble", "Holo_Roof", "Holo_CornerWall"):
        holograms[name] = vanilla(f"Buildable/Building/-Shared/{name}")
    cement = vanilla("Resource/Parts/Cement/Desc_Cement")
    build_gun = vanilla("Equipment/BuildGun/BP_BuildGun")

    textures = {name: import_texture(ART / f"{name}.png", f"{MOUNT}/Textures", normal=name.endswith("_N"))
                for name in data["textures"]}
    unreal.log(f"Super Walls: {len(textures)} texture pronte.")
    first = data["materials"][next(k for k, m in data["materials"].items() if m["kind"] == "textured")]
    masters = {
        "textured": master_material("Textured", {"base_color": textures[first["base_color"]],
                                                 "normal": textures[first["normal"]]}),
        "paint": master_material("Paint", {}),
        "glass": master_material("Glass", {}),
        "glow": master_material("Glow", {}),
    }
    instances = {key: material_instance(key, spec, masters, textures) for key, spec in data["materials"].items()}
    unreal.log(f"Super Walls: {len(instances)} materiali pronti.")

    rows, part_rows = [], []
    for row in pieces:
        rows.append(row)
        part_rows.extend(row.get("parts", []))
    # pezzi uguali condividono la mesh: ogni FBX si importa e si prepara una volta sola
    unique = {}
    for row in rows + part_rows:
        unique.setdefault(row["mesh"], (row, row in part_rows))
    meshes = import_meshes([row for row, _ in unique.values()], f"{MOUNT}/Meshes")
    for name, (row, is_part) in unique.items():
        finish_mesh(meshes[name], row, instances, collision=not is_part)
    unreal.log(f"Super Walls: {len(meshes)} mesh pronte.")

    icon_size = unreal.DeprecateSlateVector2D()
    set_props(icon_size, x=128, y=128)
    category_icons, categories = {}, {}
    for spec in data["categories"]:
        icon = import_texture(ART / "Icons" / f"{spec['icon']}.png", f"{MOUNT}/Icons", icon=True, refresh=True)
        brush = unreal.SlateBrush(resource_object=icon, draw_as=unreal.SlateBrushDrawType.IMAGE, image_size=icon_size)
        category_icons[spec["id"]] = icon
        categories[spec["id"]] = write_blueprint(f"{MOUNT}/Build/{spec['asset']}", unreal.FGBuildCategory,
                                                 m_display_name=spec["name"], m_menu_priority=spec["priority"],
                                                 m_category_icon=brush)
    groups = {
        group["id"]: write_blueprint(f"{MOUNT}/Build/SC_{PREFIX}_{group['id']}", unreal.FGBuildSubCategory,
                                     m_display_name=group["name"], m_menu_priority=float(group["priority"]))
        for group in data["groups"]
    }

    recipes, icons = [], {}
    for row in rows:
        folder = f"{MOUNT}/Build/{row['folder']}"
        if row["icon"] not in icons:
            icons[row["icon"]] = import_texture(ART / "Icons" / f"{row['icon']}.png", f"{MOUNT}/Icons", icon=True,
                                                refresh=True)
        icon = icons[row["icon"]]
        buildable = build_piece(row, bases, holograms, meshes)
        check_piece(buildable, row)
        descriptor = write_blueprint(f"{folder}/Desc_{PREFIX}_{row['id']}", descriptor_base,
                                     m_buildable_class=buildable, m_category=categories[row["category"]],
                                     m_sub_categories=[groups[row["group"]]], m_small_icon=icon,
                                     m_persistent_big_icon=icon, m_menu_priority=float(row["priority"]))
        recipes.append(write_blueprint(f"{folder}/Recipe_{PREFIX}_{row['id']}", recipe_base,
                                       m_product=[item(descriptor, 1)], m_ingredients=[item(cement, row["cost"])],
                                       m_produced_in=[build_gun]))
    unreal.log(f"Super Walls: {len(recipes)} pezzi nel menu.")

    milestone_icon = category_icons["Walls"]
    brush = unreal.SlateBrush(resource_object=milestone_icon, draw_as=unreal.SlateBrushDrawType.IMAGE,
                              image_size=icon_size)
    schematic = write_blueprint(
        f"{MOUNT}/Progression/Milestone_{PREFIX}", schematic_base, wall_recipes=recipes,
        m_display_name="Super Walls",
        m_description="Unlocks walls in 9 styles, light and dark, 8 x 8 m blocks, the full set of foundations, "
                      "ramps, stairs, quarter pipes and roofs in every style, and 20 doors that open by themselves, "
                      "each with a matching set of walls, windows, doorways, gates, ramps, blocks, foundations and "
                      "roofs.",
        m_cost=[item(cement, MILESTONE_COST)], m_schematic_icon=brush, m_small_schematic_icon=milestone_icon)
    write_blueprint(f"{MOUNT}/Init_{PREFIX}", module_base, m_schematics=[schematic])
    # sottocategorie non più usate (0.1.0: "Doors" e "Sci-fi Doors"): nessun descrittore le cita più
    for old in data.get("obsolete_groups", []):
        path = f"{MOUNT}/Build/SC_{PREFIX}_{old}"
        if ASSETS.does_asset_exist(path) and not ASSETS.delete_asset(path):
            unreal.log_warning(f"Super Walls: sottocategoria vecchia non cancellata: {path}")
    unreal.log(f"Super Walls: {len(recipes)} pezzi pronti per Alpakit.")


if __name__ == "__main__":
    main()
