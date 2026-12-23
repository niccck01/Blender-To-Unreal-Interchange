# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [1.0.0] - 2026-12-23 (Tame Toolkit)

### Added
- **Modular Master Add-on (`tame_toolkit`)**: Organized `interchange/` and `static_mesh_toolkit/` as self-contained subpackages with fallback-safe host adapters so each toolkit can be extracted into a standalone add-on later.
- **Single-Panel Navigation & Card UI (`toolkit_ui.py`)**: Added a Hard Ops–style top bar inside a single `TAME_PT_main` panel with the active toolkit icon and title on the left, right-aligned icon-only tab buttons on the right, and collapsible rounded cards (`collapsible_box`).
- **Per-Sub-Addon Toggles (`prefs.py`)**: Added live enable/disable checkboxes in Add-on Preferences (`enable_interchange`, `enable_static_mesh_toolkit`) that register and unregister modules immediately without restarting Blender. Interchange preference sections automatically hide when disabled.
- **Static Mesh Toolkit — Collision Generator (`static_mesh_toolkit/collision.py`)**:
  - Generates Unreal Engine primitive collisions: Box (`UBX_`), Sphere (`USP_`), Capsule (`UCP_`, aligned to the longest axis), and Convex Hull (`UCX_`), with configurable padding.
  - Supports Object Mode (per-mesh or combined), Edit Mode (fitted to selected vertices/edges/faces), and **Convert Selected to Collision** (`Ctrl+P` selection order).
  - Parents colliders to the target mesh in the same collection, sets Wireframe display, disables rendering/shadows, and provides **Show / Hide** and **Delete** controls.
- **Static Mesh Toolkit — Socket Generator (`static_mesh_toolkit/socket.py`)**:
  - Generates `SOCKET_<LooseName>` Empties using Blender `Ctrl+P` selection order (strips leading `SM_` prefix and deduplicates with `_02`, `_03`, ...).
  - Parents sockets to the active mesh at each loose mesh's world origin and rotation with `(1, 1, 1)` scale while leaving loose meshes untouched.
  - Includes **Socket Size**, **Show / Hide**, and **Delete** controls.
- **Smart Collision & Socket FBX Bundling (`interchange/exporter.py`, `interchange/utils.py`)**:
  - Automatically filters `UBX_`, `USP_`, `UCP_`, and `UCX_` meshes out of the visual mesh list and join step.
  - Enables `EMPTY` export in FBX `object_types` so `SOCKET_*` Empties export alongside the mesh.
  - Bundles associated colliders (renamed to `<PREFIX><FinalAssetName>_01`, ...) and `SOCKET_*` Empties with matched transform and pivot shifts, temporarily swapping conflicting scene object names during export to prevent `.001` suffixes.
- **Unit Tests**: Added `tests/test_static_mesh_toolkit.py` and expanded `tests/test_utils.py` with collision and socket helper coverage.

### Changed
- Refactored extension ID and branding from `unreal_interchange` to `tame_toolkit` (`blender_manifest.toml`, `build_extension.py`, `prefs.py`, `README.md`).
- Updated both toolkits' UIs to render as compact collapsible cards with aligned toggle rows, prominent primary action buttons, and subtle status/info captions inside `TAME_PT_main`.

### Fixed
- Removed shadowed legacy panel helpers in `interchange/ui.py` and added rollback cleanup to `register()` so partial registrations cannot leave `TameToolkitPreferences` stuck registered.
- Guarded `bpy.data.scenes` and `context.preferences` access during Blender's restricted startup registration (`_RestrictData`).
- Assigned distinct integer enum IDs (`1`, `2`, and `0` for `NONE`) and read raw IDProp values when syncing `active_toolkit` to eliminate Blender RNA enum warnings when disabling sub-addons.

---

## Previous Releases (Unreal Interchange)

### [1.1.0]
- Added Blender FBX export preset support, collapsible UI subsections, selected-only export mode, and panel location preference (Sidebar or Properties Editor).

### [1.0.0]
- Initial release of `unreal_interchange` with one-click static mesh FBX export and live import into a running Unreal Engine editor via Remote Execution.
