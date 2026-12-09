# Super Walls

Source of **Super Walls**, an original Satisfactory mod that adds **walls in nine styles**, each light and dark, and **20 doors that open by themselves**, each with a **matching set** of walls, windows, doorways, gates, ramps and blocks in the same look. Since 0.3.0 every finish and every door set also has its own **foundations and roofs**.

- Game: Satisfactory 1.2.5.2 (CL 523335) or later
- Requires: Satisfactory Mod Loader (SML) 3.12.1 or later
- Install: through Satisfactory Mod Manager / [ficsit.app](https://ficsit.app/mod/SuperWalls)

![Light Security set: the door and its 14 matching pieces](images/set-SecurityLight.jpg)

## Pieces

The **Super Walls** milestone is set for HUB tier 2 (100 Concrete). Once it is unlocked, the Build Gun has two new categories.

**Super Walls**: 18 finishes, one subcategory each. Nine styles, **Concrete**, **Road**, **Industrial**, **Glass**, **Cyberpunk**, **Futuristic**, **Modern**, **Roman** and **Greek**, each **Light** or **Dark**. Every finish has 14 pieces: Wall 8x1, 8x2, 8x4 and 8x8, Window 8x4, Doorway 8x4, Side Doorway 8x4, Gate 8x4, Gate 8x8, Ramp 8x4, Inv. Ramp 8x4, Tilted 8x4, Block 8x8x4 and Block 8x8x8.

**Super Doors**: 20 walls with a door that opens by itself when you or a vehicle come near and closes behind you. Each door has its own subcategory: the door first, then its **set**, the same 14 pieces with the door's wall, frames and lights.

- Security, Sliding Glass, Roller Shutter, Sci-fi and Vault doors, each light and dark.
- Ten sci-fi variants: Split, Quad, Iris, Zigzag, Floor Hatch, Triple, Double Bulkhead, Rolling, Slat and Arrow.

**Foundations and roofs** (0.3.0): every finish and every door set has 44 foundations, shaped like the game's concrete set (foundations, ramps, inverted and double ramps, ramp corners, stairs, quarter pipes with their corners and middles, the concave and inverted convex rounds, in 1, 2 and 4 m heights where the game has them), and 10 roofs (flat, 1, 2 and 4 m pitches, inner and outer corners). They use the game's foundation, ramp, roof and roof-corner holograms, so they snap like the game's pieces. Faces of neighbouring pieces never share a plane, so there is no flicker (z-fighting) where pieces meet.

Walls, doors, ramps and the tilted wall use the game's wall hologram and snap to foundations and walls like the game's walls; blocks build and snap like foundations. Cost in Concrete: 1 for the 8x1 and 8x2 walls, 2 for the 8x4 pieces, 4 for the 8x8 pieces, 5 for a door, 6 and 12 for the blocks.

![Foundations and roofs, light finishes](images/foundations-light.jpg)

![Dark Vault set](images/set-VaultDark.jpg)

![Sci-fi Iris set](images/set-SciFi03.jpg)

## Building

1. Set up the [SML v3.12.1 Starter Project](https://github.com/satisfactorymodding/SatisfactoryModLoader/tree/v3.12.1) with [Unreal Engine CSS 5.6.1 and Wwise](https://docs.ficsit.app/satisfactory-modding/latest/Development/BeginnersGuide/dependencies.html).
2. Generate the textures with `python Tools/make_textures.py` (Python 3 with numpy and Pillow). It writes the 4096 px colour and normal maps of the 18 finishes into `Art/`. They are not in this repository because of their size; the noise is seeded, so they come out the same every time.
3. To change the geometry, edit `Tools/superwalls_mesh.py` (walls), `Tools/superwalls_doors.py` / `Tools/superwalls_sets.py` (doors and sets) or `Tools/superwalls_found.py` (foundations and roofs), then run `Tools/export_unreal.py` in Blender 5.2 (`blender --background --factory-startup --python Tools/export_unreal.py`). It writes `Art/Meshes/*.fbx` and `Art/SuperWalls.json`. `Tools/make_icons.py`, also run in Blender, draws `Art/Icons/`.
4. Put the `SuperWalls` folder into the Starter Project's `Mods` folder, so that `Mods/SuperWalls/SuperWalls.uplugin` exists. Build the `FactoryEditor` target in `Win64 Development`.
5. Run `Tools/import_into_unreal.py` with Python in the CSS editor opened on the Starter Project (**Tools → Execute Python Script**), or headless with `UnrealEditor-Cmd -ExecutePythonScript`. The script creates the textures, materials, meshes, Blueprints, build menu, recipes and milestone.
6. Package with [Alpakit](https://docs.ficsit.app/satisfactory-modding/latest/Development/BeginnersGuide/project_setup.html) for the Windows and WindowsServer targets.

## Layout

| Path | Content |
|---|---|
| `SuperWalls.uplugin` | Plugin manifest |
| `Resources/Icon128.png` | Mod icon in the game's Mods menu |
| `Config/PluginSettings.ini` | Stages `Resources` into the packaged mod, so the icon ships with it |
| `Source/SuperWalls` | C++ module: walls, blocks and doors built on the game's wall and foundation classes; doors that open for nearby players and vehicles |
| `Art` | FBX meshes, icons and `SuperWalls.json` (pieces, names, costs, clearance, materials and door motions); the textures are generated |
| `Tools/make_textures.py` | Python with numpy and Pillow: the tiling textures of the 18 finishes |
| `Tools/superwalls_mesh.py` | Blender 5.2: shapes of the pieces in the nine styles |
| `Tools/superwalls_doors.py` | Blender 5.2: the 20 doors, their moving parts and motions |
| `Tools/superwalls_sets.py` | Blender 5.2: the matching 14-piece set of each door |
| `Tools/superwalls_found.py` | Blender 5.2: the 44 foundations and 10 roofs of every finish and set |
| `Tools/export_unreal.py` | Blender 5.2: FBX meshes and `SuperWalls.json` |
| `Tools/check_pieces.py` | Blender 5.2: checks every foundation and roof for overlapping faces and holes |
| `Tools/check_snap.py` | Blender 5.2: snaps pieces together in the game's positions and reports visible coplanar faces (flicker); optionally also against the game's own pieces, extracted locally (not included) |
| `Tools/make_icons.py` | Blender 5.2: the build menu icons |
| `Tools/import_into_unreal.py` | Unreal editor script: textures, materials, meshes, Blueprints, menu, recipes and milestone |
| `images` | Renders for the mod page, made in Blender with the mod's own pieces on the game's foundations |

Super Walls is by the same author as Street 32, Street 16 and Street Rail and can be installed with them. The code, build scripts and texts were written with the help of AI coding assistants, under the author's direction and testing in game.
