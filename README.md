# Tame Toolkit

Modular Blender 5.0+ extension housing Unreal Engine static mesh authoring tools and one-click Interchange export inside a single Hard Ops–style top navigation bar.

## Architecture

Each toolkit lives in its own self-contained subpackage so it can be maintained cleanly or extracted into a standalone add-on later:

- `toolkit_ui.py` — Root `Tame Toolkit` panel with icon-only top bar switcher and dynamic panel registry.
- `interchange/` — **Unreal Interchange** (one-click FBX export & live import into a running Unreal Engine editor via Remote Execution).
- `static_mesh_toolkit/` — **Static Mesh Toolkit** (Unreal collision generator and `SOCKET_` Empty generator).
- `prefs.py` — Unified add-on preferences (per-sub-addon enable/disable toggles, panel location in Sidebar or Properties Editor, FBX export settings, and Unreal Remote Execution options).

## Features

### 1. Unreal Interchange
- Discovers running Unreal Editor instances over local Remote Execution.
- Exports a collection either combined into one Static Mesh or per-mesh in a responsive batch.
- Supports Blender FBX export presets, custom naming / `SM_` prefixing, Selected Only mode, and direct Content/Plugins folder browsing.
- **Smart Collision & Socket Bundling**:
  - Automatically filters `UBX_`, `USP_`, `UCP_`, and `UCX_` collision meshes out of the visual mesh list and join step.
  - Automatically bundles associated collision primitives (renamed to `<PREFIX><FinalAssetName>_01`, `_02`, ...) and `SOCKET_*` Empties into the exported FBX with aligned transforms.
  - Temporarily swaps conflicting scene object names during export so Blender never appends `.001` suffixes inside the FBX.

### 2. Static Mesh Toolkit

#### Collision Generator
Generates Unreal Engine primitive collisions fitted to your selection:
- **Box (`UBX_`)**
- **Sphere (`USP_`)**
- **Capsule (`UCP_`)** — aligned to the longest bounding axis
- **Convex Hull (`UCX_`)**

Workflows:
- **Object Mode**: per-mesh collision or optional **Combine Selected** into one shared collider parented to the active mesh.
- **Edit Mode**: generate a collision primitive fitted to the currently selected vertices/edges/faces (great for compound collisions).
- **Convert Selected to Collision**: select custom mesh(es), Shift-select the parent mesh last, choose a prefix, and click **Convert**.
- Generated colliders are parented to the target mesh in the same collection, set to **Wireframe**, and excluded from rendering/shadows. Includes **Show / Hide** and **Delete** controls.

#### Socket Generator
- Uses standard Blender `Ctrl+P` selection order: select loose mesh(es), Shift-select the parent mesh last (active), and click **Generate Socket(s)**.
- Creates `SOCKET_<LooseName>` Empties (stripping any leading `SM_` prefix) parented to the parent mesh at each loose mesh's world origin and rotation with `(1, 1, 1)` scale.
- Leaves loose meshes untouched in place.
- Includes **Socket Size**, **Show / Hide**, and **Delete** controls.

## Development & Building

Run unit tests:

```powershell
python -m unittest discover -s tests -v
```

Build the installable Blender extension zip (`dist/tame_toolkit-1.0.0.zip`):

```powershell
python build_extension.py
```

Requires Blender 5.0+ and `io_scene_fbx` enabled. For Unreal Interchange live import, enable the **Python Editor Script Plugin** and **Remote Execution** in your Unreal project settings.
