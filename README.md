# Interchange - Blender to Unreal

One-click export of a Blender collection into a running Unreal Engine editor as a single
static mesh. The exporter runs in Blender, the FBX is handed to Unreal through its Python
Remote Execution channel, and the import runs asynchronously through Unreal's Interchange
framework so the editor stays responsive.

* Collection name becomes the asset name (`SM_<Collection>`).
* The collection's meshes are joined into one static mesh, named after the collection.
* The destination folder must be chosen in the panel from existing Unreal content folders;
  nothing is created automatically.
* Existing assets with the same name are replaced in-place, preserving level and Blueprint
  references, so repeated exports do not create `_1` copies.

## Requirements

* Blender 5.0 or newer (tested with 5.3).
* Unreal Engine 5.x (tested with 5.9).
* Both on the same PC, which is what Unreal's remote execution defaults to
  (`239.0.0.1:6766`, bind `127.0.0.1`, multicast TTL 0).

## Unreal setup

1. **Edit > Plugins** - enable **Python Editor Script Plugin** and restart the editor.
2. **Edit > Project Settings > Plugins > Python** - set **Enable Remote Execution?** to on.
   The advanced defaults should stay at `239.0.0.1:6766` / `127.0.0.1`.
3. Leave the editor open. No firewall rule is needed because the sockets are loopback-only.

## Blender install

Either

* **Preferences > Get Extensions > Install from Disk** and pick `dist/unreal_interchange-1.1.0.zip`
  (build it with `python build_extension.py`), or
* copy this folder into your Blender add-ons directory and enable
  **Interchange - Blender to Unreal** in Preferences > Add-ons.

Allow the requested network and file permissions.

## Usage

1. Put the objects you want in a collection (for example `Props/Tree`).
2. Open the 3D View sidebar with `N` and switch to the **Unreal Interchange** tab.
3. Click the refresh icon on the top row. The running editor appears as
   `<Project> - UE <version>`; `Auto` also works if only one editor is open.
4. **Source** - pick the collection. Keep **Combine Meshes** on to merge it into one asset
   named `SM_<Collection>`, or turn it off to export every mesh as its own `SM_<Object>` asset.
   Turn on **Selected Only** to export just the selected meshes in that collection.
5. **Destination** - choose the Unreal folder (required, no default): click the folder icon and
   browse to an existing folder inside your project's `Content` directory (or a plugin's
   `Content` directory), or type an existing `/Game/...` or `/<PluginName>/...` path. Optionally set
   **FBX Output Folder** (defaults to the `.blend` file's folder, or `Documents` if unsaved).
6. Optionally open **FBX & Transform** to pick a saved Blender FBX preset and set Zero Location /
   Apply transform options.
7. Click **Export N Assets to Unreal**.

The add-on is split into separate Blender panels in the **Unreal Interchange** tab:
**Interchange** (connection, status and the export button), **Source**, **Naming**,
**Destination** and **FBX & Transform**. Each panel collapses on its own, can be dragged to
reorder, and shows a summary in its header (collection, final asset name, Unreal path, preset).

The status line above the button explains why export is unavailable, and a progress bar is shown
while exporting and importing. On success the imported asset paths are shown and the content
browser is synced to them.

## Export options

* **FBX Preset** - defaults to **Add-on Defaults** (using the FBX settings in Add-on Preferences),
  or lets you pick any FBX export preset saved in Blender (*File > Export > FBX*, stored in
  Blender's `operator/export_scene.fbx` presets folder). Click the refresh icon next to the
  dropdown to reload newly saved presets from disk. Pipeline-critical options (`filepath`, target
  temporary `collection`, `batch_mode`, selection/visibility flags, and `object_types`) remain
  managed by the add-on so collection export and batching continue to work reliably.
* **Combine Meshes** - on: all meshes are joined into one FBX and imported as one asset
  named after the collection, using the collection's instance offset (world origin `0,0,0` by
  default) as the pivot. Off: one FBX per mesh, each exported one per timer tick so Blender stays
  responsive and imported as `SM_<Object>`; names that collide after sanitising get `_2`, `_3`, ...
* **Selected Only** - when enabled, only currently selected mesh objects that belong to the chosen
  collection are exported (works in both combined and batch modes). Selected objects outside the
  chosen collection are ignored. The panel shows how many of the collection's meshes are selected.
* **Type Prefix** - puts `SM_` in front of the name (a name that already starts with `SM_` is
  not prefixed twice).
* **Custom Name** - use your own name instead of the collection/object name. Turning it on
  pre-fills the collection name. In combined mode it is the asset name; in per-mesh mode it is a
  base name and assets are numbered `SM_<Name>_01`, `SM_<Name>_02`, ... (a single mesh just uses
  `SM_<Name>`).
* **Export list** - the Naming panel shows a native Blender list of the meshes that will be
  exported (only the selected ones when **Selected Only** is on), with the resulting asset name
  next to each in per-mesh mode. Drag the list's bottom edge to show more rows, use its filter to
  search, and double-click an entry to rename the Blender object.
* **Unreal Folder** - click the folder icon to browse inside the connected project's `Content`
  directory, or type a `/Game/...` / `/<PluginName>/...` path. Export is disabled until a folder
  is set; folders are not created automatically, so pick or type one that already exists.
* **Zero Location** - export assets at `0,0,0` so they drop into a level cleanly. Scene objects are
  never moved: the exporter works on temporary duplicates.
* **Apply: Location / Rotation / Scale** - bake those components into the mesh. Defaults (rotation
  and scale on, location off) keep the pivot at the object origin while baking size and
  orientation. Turning on Location bakes world position and puts the pivot at the world origin.

## What happens under the hood

1. `exporter.py` duplicates the collection's meshes into a hidden temporary collection, applies
   modifiers and the chosen transform options (fixing normals on negative scales), then either joins
   everything into one object around the collection's instance offset (Combined on) or steps through
   one object per timer tick (Combined off). Each FBX is written into the folder shown under
   **Source Folder**. Temporary data is removed afterwards and the scene is left untouched.
2. `remote.py` sends a UDP multicast `ping` to `239.0.0.1:6766`, receives the editor's `pong`,
   then asks the editor to dial back into a local TCP server it opened (`open_connection`).
3. The Unreal-side bridge (`bridge_source.py`) is written to
   `<Project>/Saved/InterchangeBridge/ue_interchange_bridge.py` and loaded over the TCP channel.
4. All FBX paths are passed to `start_import_batch`, which queues one `AssetImportTask` per file
   with `async_ = True`.
5. A Slate post-tick callback polls `is_async_import_complete()` for every task, renames each
   imported asset to the requested name, saves it and syncs the browser. Blender polls the job
   status with short `EvaluateStatement` commands, so neither UI blocks while the import runs.

## Settings (Add-on Settings)

* **Panel Location** - where the add-on appears: the 3D Viewport sidebar (`N` panel, default) or
  the **Scene**, **Output**, **Object** or **Tool** tab of the Properties editor. In the Properties
  editor the sections are grouped under one collapsible **Unreal Interchange** panel. The change
  applies immediately. (Blender doesn't let add-ons add their own tab icon to the Properties
  editor, so an existing tab is used.)
* **Sidebar Tab Name** - name of the sidebar tab when shown in the `N` panel.
* **Export Scale / axes / smoothing / triangulate / tangents** - forwarded to the FBX exporter
  (`FBX_SCALE_ALL` and 1.0 map Blender metres to Unreal centimetres).
* **Save Imported Asset** - save after import.
* **Interchange Pipeline** - Unreal asset used as the import pipeline override (empty by default,
  which uses UE 5.9's default Interchange pipeline stack). If a configured asset is missing, the
  import falls back to the engine default and logs a note.
* **Multicast group/port/bind address, command address** - connection overrides.
* **Timeouts** - discovery, command and import timeouts.

## Troubleshooting

* **"No Unreal editor responded"** - the editor is not running, the Python plugin is disabled, or
  **Enable Remote Execution?** is off. Toggle the setting; it applies without a restart.
* **"Destination folder does not exist in Unreal"** - the addon no longer creates folders; browse to
  (or type) an existing content folder and export again.
* **"Choose an export folder inside Unreal Content"** - no engine path is set yet; use **Engine
  Folder** to pick one.
* **"Unreal did not open the command channel"** - the editor is on a modal dialog, or another
  app is bound to port 6766. Close it and retry.
* **Asset name has a `.001` suffix in Unreal** - something already exists at that path in the
  scene and could not be replaced; check the status line log.
* **Wrong size or orientation** - verify the export scale in the add-on settings, and that the
  FBX import retains `FBX_SCALE_ALL` (1 m in Blender should be 100 uu in Unreal).

## Limitations

* Static meshes only. The prefix table in `utils.py` is ready for `SK_`/`AS_`, but skeletal
  meshes and animations are not implemented.
* Combined mode joins all meshes into one asset; batch mode creates one asset per mesh and steps
  one FBX export per Blender timer tick so neither Blender nor Unreal blocks.
* Same machine only (loopback sockets), matching Unreal's default remote execution config.
* Materials are exported with the FBX but textures are stripped.
