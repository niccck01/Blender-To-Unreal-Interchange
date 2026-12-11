# Interchange - Blender to Unreal

One-click export of a Blender collection into a running Unreal Engine editor as a single
static mesh. The exporter runs in Blender, the FBX is handed to Unreal through its Python
Remote Execution channel, and the import runs asynchronously through Unreal's Interchange
framework so the editor stays responsive.

* Collection name becomes the asset name (`SM_<Collection>`).
* The collection's meshes are joined into one static mesh, named after the collection.
* Destination folder is chosen in the panel (`/Game/...`) and created automatically.
* Existing assets with the same name are replaced, so repeated exports do not create `_1` copies.

## Requirements

* Blender 5.0 or newer (tested with 5.3).
* Unreal Engine 5.x (tested against 5.9).
* Both on the same PC, which is what Unreal's remote execution defaults to
  (`239.0.0.1:6766`, bind `127.0.0.1`, multicast TTL 0).

## Unreal setup

1. **Edit > Plugins** - enable **Python Editor Script Plugin** and restart the editor.
2. **Edit > Project Settings > Plugins > Python** - set **Enable Remote Execution?** to on.
   The advanced defaults should stay at `239.0.0.1:6766` / `127.0.0.1`.
3. Leave the editor open. No firewall rule is needed because the sockets are loopback-only.

## Blender install

Either

* **Preferences > Get Extensions > Install from Disk** and pick `dist/unreal_interchange-1.0.0.zip`
  (build it with `python build_extension.py`), or
* copy this folder into your Blender add-ons directory and enable
  **Interchange - Blender to Unreal** in Preferences > Add-ons.

Allow the requested network and file permissions.

## Usage

1. Put the objects you want in a collection (for example `Props/Tree`).
2. Open the 3D View sidebar with `N` and switch to the **Unreal Interchange** tab.
3. Click the refresh icon next to the engine field. The running editor appears in the list;
   `Auto (first found)` also works if only one editor is open.
4. Pick the collection, keep **Static Mesh**, and set the engine path (default `/Game/Interchange`).
   Click the folder icon on **Engine Folder** to browse to a folder inside your Unreal project's
   `Content` directory (for example `...\Booze\Content\Props`); **Engine Path** becomes `/Game/Props`
   automatically. You can also type a `/Game/...` path directly. Set **Source Folder** to where the
   FBX files should be written (defaults to the folder of the current `.blend` file, or `Documents`
   for unsaved files).
5. Keep **Combine Meshes** on to merge the collection into one asset named `SM_<Collection>`, or
   turn it off to export every mesh as its own asset named `SM_<Object>`.
6. Click **Export to Unreal**.

The status line reports progress. On success the imported asset paths are shown and the content
browser is synced to them.

## Export options

* **Combine Meshes** - on: all meshes are joined into one FBX and imported as one asset named after
  the collection. Off: one FBX per mesh, each imported as `SM_<Object>`; names that collide after
  sanitising get `_2`, `_3`, ...
* **Add Type Prefix** - puts `SM_` in front of the name (a name that already starts with `SM_` is
  not prefixed twice). **Custom Name** only applies to combined mode.
* **Engine Folder** - a normal Blender folder field: click the folder icon, browse to a folder
  inside the project's `Content` directory, and **Engine Path** is filled with the matching
  `/Game/...` path. The field preloads itself from the current engine path once the editor has been
  found. `Engine Path` can still be typed directly for folders that don't exist yet (Unreal creates
  them on import).
* **Zero Location** - export assets at `0,0,0` so they drop into a level cleanly. The objects in
  your scene are never moved: the exporter works on temporary duplicates, so there is nothing to
  "put back".
* **Apply on Export: Location / Rotation / Scale** - bake those components into the mesh. Defaults
  (rotation and scale on, location off) keep the pivot at the object origin while baking size and
  orientation. Turning on Location bakes world position and puts the pivot at the world origin.

## What happens under the hood

1. `exporter.py` duplicates the collection's meshes into a hidden temporary collection, applies
   modifiers and the chosen transform options, then either joins everything into one object
   (Combined on) or exports one object at a time (Combined off). Each FBX is written into the
   folder shown under **Source Folder**. Temporary data is removed afterwards and the scene is
   left untouched.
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

* **Export Scale / axes / smoothing / triangulate / tangents** - forwarded to the FBX exporter
  (`FBX_SCALE_ALL` and 1.0 map Blender metres to Unreal centimetres).
* **Save Imported Asset** - save after import.
* **Multicast group/port/bind address, command address** - connection overrides.
* **Timeouts** - discovery, command and import timeouts.

## Troubleshooting

* **"No Unreal editor responded"** - the editor is not running, the Python plugin is disabled, or
  **Enable Remote Execution?** is off. Toggle the setting; it applies without a restart.
* **"Unreal did not open the command channel"** - the editor is on a modal dialog, or another
  app is bound to port 6766. Close it and retry.
* **Asset name has a `.001` suffix in Unreal** - something already exists at that path in the
  scene and could not be replaced; check the status line log.
* **Wrong size or orientation** - verify the export scale in the add-on settings, and that the
  FBX import retains `FBX_SCALE_ALL` (1 m in Blender should be 100 uu in Unreal).

## Limitations

* Static meshes only. The prefix table in `utils.py` is ready for `SK_`/`AS_`, but skeletal
  meshes and animations are not implemented.
* Combined mode joins all meshes into one asset; batch mode creates one asset per mesh and runs
  one FBX export per mesh on Blender's main thread (the Unreal import itself stays async).
* Same machine only (loopback sockets), matching Unreal's default remote execution config.
* Materials are exported with the FBX but textures are stripped.
