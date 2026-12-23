# Tame Toolkit — Repository Guidelines

## Architecture & Modularity
- Keep each toolkit in its own self-contained subpackage (`interchange/`, `static_mesh_toolkit/`) with fallback-safe host adapters (`get_prefs`, standalone panel fallback) so any subpackage can be extracted as a standalone add-on later.
- Keep pure-Python naming, parsing, and math helpers in `*/utils.py` (no `bpy` imports) so unit tests run outside Blender.
- Keep `importlib.reload(...)` dependency-order blocks intact in `__init__.py`, `interchange/__init__.py`, and `static_mesh_toolkit/__init__.py` for `F3 > Reload Scripts`.
- Any new sub-addon must be wired into `SUBADDONS` in `__init__.py` with a live enable/disable `BoolProperty` in `prefs.py`.

## UI Conventions
- Render everything inside the single root panel `TAME_PT_main` using `toolkit_ui.register_toolkit_drawer`, `toolkit_ui.register_toolkit_header`, and `toolkit_ui.collapsible_box` rounded cards — do not create stacked Blender sub-panels inside the main UI.
- Keep the top navigation bar single-row: active toolkit icon + title on the left, right-aligned icon-only tab buttons on the right.
- Panel header displays `Tame Toolkit vX.Y.Z` read from `blender_manifest.toml` (do not duplicate the version label in `draw_header_preset`).
- Never mutate RNA properties inside `draw()`; schedule side effects (like Unreal auto-discovery) via a one-shot `bpy.app.timers` callback.
- Keep Interchange option cards hidden while `not properties.NODES`, showing only the connection/status bar in the header.
- Keep `"__auto__"` labeled `"Auto (first found)"` — never replace its label with a discovered node's name.

## Blender 5.3 & Extension Invariants
- Guard `bpy.data.scenes`, `bpy.data.materials`, and `context.preferences` access during `register()` because Blender passes `_RestrictData` at startup.
- Always roll back previously registered modules if `register()` raises an exception.
- Always retain dynamic `EnumProperty` item lists in a module-level cache, assign distinct non-colliding integer IDs (reserve `0` for `NONE`), and inspect raw IDProp values (`props.get(...)`) before reading an enum after its items shrink.
- Use 1-arg `materials.pop(index=idx)` (Blender 5.3 rejects `update_data=True`).
- Always read assigned materials via `obj.material_slots` (not just `obj.data.materials`) so `OBJECT`-linked slots are included.
- Wrap material slot removal/cleanup in a temporary Object Mode context manager so operations work seamlessly from Edit Mode without exiting it.
- Keep `blender_manifest.toml` `tagline` ≤ 64 characters and preserve `schema_version = "1.0.0"` (careful with global version string replacements).

## Unreal Engine Defaults & Tool Behavior
- Default FBX export preferences: `export_scale=1.0`, `axis_forward="X"`, `axis_up="Z"`, `smoothing="FACE"`, `triangulate=False`, `generate_tangents=False`, `save_asset=True`.
- Material naming defaults to Unreal's `MI_` prefix (toggleable, ON by default).
- Collision `Local (Mesh)` alignment fits the actual mesh geometry via minimum-volume OBB (dominant face normals + PCA, canonicalized with local Z closest to world +Z) — never rely solely on `obj.rotation_euler`.
- Collision padding is authored in **centimetres (`cm`)** and converted via `(padding_cm * 0.01) / scene.unit_settings.scale_length`.
- Always exclude `UBX_`, `USP_`, `UCP_`, and `UCX_` meshes from visual mesh lists/joins and `SOCKET_*` empties from parent-empty export expansion.
- In `Selected Only` export, selecting a non-socket `EMPTY` parent exports its descendant visual meshes as one static mesh (batch mode) or includes them in the combined export, preserving original scene object names via temporary swap/restore.

## Development & Verification Workflow
- Leave changes **uncommitted** during active iteration so the user can test immediately via the local dev junction (`scripts/link_dev.ps1`) and **`F3 > Reload Scripts`**; only commit/push when explicitly asked.
- Verify changes with:
  1. `python -m unittest discover -s tests -v`
  2. Headless Blender 5.3 smoke tests (`--background --factory-startup`, adding `--online-mode` when testing discovery/timers) against the live repo.
  3. Before building/publishing a release, run `python build_extension.py` and `"C:\Program Files\Blender Foundation\Blender 5.3\blender.exe" --command extension validate dist/tame_toolkit-<version>.zip`.
