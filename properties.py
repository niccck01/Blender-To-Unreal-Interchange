import os
import time

import bpy
from bpy.props import BoolProperty, EnumProperty, PointerProperty, StringProperty

from . import utils

NODES = []

ASSET_TYPES = [
    ("STATIC_MESH", "Static Mesh", "Import the collection as a single static mesh"),
]


def _node_label(node, include_host=False):
    project = node.get("project_name") or "(no project)"
    version = node.get("engine_version") or ""
    if version:
        label = "Unreal Engine {} - Project: {}".format(version, project)
    else:
        label = "Unreal Engine - Project: {}".format(project)
    if include_host:
        label += " ({}@{})".format(node.get("user") or "?", node.get("machine") or "?")
    return label


def node_enum_items(self, context):
    include_host = len(NODES) > 1
    auto_label = _node_label(NODES[0], include_host) if len(NODES) == 1 else "Auto (first found)"
    items = [
        ("__auto__", auto_label, "Use the first Unreal editor found on this PC", 0)
    ]
    for node in NODES:
        items.append(
            (node["id"], _node_label(node, include_host), node.get("engine_version") or "", 1)
        )
    return items


def set_nodes(nodes):
    global NODES
    NODES = list(nodes)


_FBX_PRESET_ITEMS = []
_FBX_PRESETS_LOADED_AT = 0.0
_FBX_PRESET_CACHE_TTL = 2.0


def refresh_fbx_presets():
    global _FBX_PRESET_ITEMS, _FBX_PRESETS_LOADED_AT
    items = [
        (
            utils.FBX_PRESET_DEFAULT,
            "Add-on Defaults",
            "Use FBX export settings from Add-on Preferences",
        )
    ]
    for filepath, name in utils.discover_fbx_presets():
        items.append((filepath, name, filepath))
    _FBX_PRESET_ITEMS = items
    _FBX_PRESETS_LOADED_AT = time.monotonic()
    return _FBX_PRESET_ITEMS


def fbx_preset_enum_items(self, context):
    if not _FBX_PRESET_ITEMS or (time.monotonic() - _FBX_PRESETS_LOADED_AT) >= _FBX_PRESET_CACHE_TTL:
        refresh_fbx_presets()
    return _FBX_PRESET_ITEMS


PROJECT_ROOT = ""
CONTENT_DIR = ""
_applying_hint = False


def _generated_name(props):
    return utils.asset_name(
        props.collection.name if props.collection else "",
        props.asset_type,
        props.add_prefix,
    )


def set_project_root(path):
    global PROJECT_ROOT, CONTENT_DIR
    PROJECT_ROOT = path or ""
    CONTENT_DIR = os.path.join(PROJECT_ROOT, "Content") if PROJECT_ROOT else ""


def set_content_dir(path):
    global CONTENT_DIR
    CONTENT_DIR = path or ""


def apply_engine_folder_hint(props):
    global _applying_hint
    if props.engine_folder:
        return
    hint = utils.engine_folder_hint(
        props.engine_path, CONTENT_DIR, project_root=PROJECT_ROOT
    )
    if hint:
        _applying_hint = True
        try:
            props.engine_folder = hint
        finally:
            _applying_hint = False


def sync_selected_node(props):
    selected = next(
        (node for node in NODES if node.get("id") == props.target_node),
        None,
    )
    if selected is None:
        selected = next((node for node in NODES if node.get("project_root")), None)
    root = str(selected["project_root"]) if selected and selected.get("project_root") else ""
    set_project_root(root)
    if props.engine_folder and CONTENT_DIR and not utils.is_within(props.engine_folder, CONTENT_DIR):
        props.engine_folder = ""
        props.engine_path = ""


def _on_target_node(self, context):
    sync_selected_node(self)


def _on_engine_folder(self, context):
    global _applying_hint
    if _applying_hint:
        return
    if not self.engine_folder.strip():
        self.engine_path = ""
        return
    if CONTENT_DIR and not utils.is_within(self.engine_folder, CONTENT_DIR):
        self.engine_path = ""
        self.status = "Select a folder inside the connected Unreal project's Content folder"
        return
    try:
        path = utils.engine_path_from_folder(
            self.engine_folder, CONTENT_DIR, project_root=PROJECT_ROOT
        )
    except ValueError as exc:
        self.engine_path = ""
        self.status = str(exc)
        return
    self.engine_path = path
    if self.status.startswith("Select a folder inside"):
        self.status = ""


def _on_override_toggle(self, context):
    if self.override_name and not self.asset_name:
        self.asset_name = _generated_name(self)


class UEInterchangeSceneProperties(bpy.types.PropertyGroup):
    collection: PointerProperty(
        name="Collection",
        type=bpy.types.Collection,
        description="Collection to export as one static mesh",
    )
    asset_type: EnumProperty(
        name="Asset Type",
        items=ASSET_TYPES,
        default="STATIC_MESH",
    )
    combine: BoolProperty(
        name="Combine Meshes",
        default=True,
        description="Export the whole collection as one joined asset; disable to export each mesh as its own asset",
    )
    add_prefix: BoolProperty(
        name="Add Type Prefix",
        default=True,
        description="Prefix the asset name based on the asset type (SM_)",
    )
    override_name: BoolProperty(
        name="Custom Name",
        default=False,
        description="Override the name generated from the collection",
        update=_on_override_toggle,
    )
    asset_name: StringProperty(
        name="Asset Name",
        default="SM_Unnamed",
    )
    engine_path: StringProperty(
        name="Engine Path",
        default="",
        description="Content folder inside Unreal, derived from Engine Folder",
    )
    engine_folder: StringProperty(
        name="Engine Folder",
        default="",
        description="Browse to a folder inside the connected Unreal project's Content folder",
        update=_on_engine_folder,
    )
    source_dir: StringProperty(
        name="Source Folder",
        default="",
        subtype='DIR_PATH',
        description="Folder where the exported FBX files are written (empty uses the blend folder)",
    )
    zero_location: BoolProperty(
        name="Zero Location",
        default=True,
        description="Export assets at 0,0,0 (the objects in the scene are not moved)",
    )
    apply_location: BoolProperty(
        name="Location",
        default=False,
        description="Bake the object location into the exported mesh (pivot moves to the world origin)",
    )
    apply_rotation: BoolProperty(
        name="Rotation",
        default=True,
        description="Bake rotation into the exported mesh",
    )
    apply_scale: BoolProperty(
        name="Scale",
        default=True,
        description="Bake scale into the exported mesh",
    )
    fbx_preset: EnumProperty(
        name="FBX Preset",
        items=fbx_preset_enum_items,
        description="Blender FBX export preset to apply during export (created in File > Export > FBX)",
    )
    show_target: BoolProperty(
        name="Target Connection",
        default=True,
        description="Show or hide the Target Connection section",
    )
    show_asset_naming: BoolProperty(
        name="Asset & Naming",
        default=True,
        description="Show or hide the Asset & Naming section",
    )
    show_paths: BoolProperty(
        name="Paths & Destination",
        default=True,
        description="Show or hide the Paths & Destination section",
    )
    show_export_settings: BoolProperty(
        name="Export Settings",
        default=True,
        description="Show or hide the Export Settings section",
    )
    show_actions: BoolProperty(
        name="Actions & Configuration",
        default=True,
        description="Show or hide the Actions & Configuration section",
    )
    target_node: EnumProperty(name="Engine", items=node_enum_items, update=_on_target_node)
    status: StringProperty(name="Status", default="")
    last_result: StringProperty(name="Last Result", default="")
    running: BoolProperty(name="Running", default=False)


_classes = (UEInterchangeSceneProperties,)


def register():
    for cls in _classes:
        bpy.utils.register_class(cls)
    bpy.types.Scene.ue_interchange = PointerProperty(type=UEInterchangeSceneProperties)


def unregister():
    del bpy.types.Scene.ue_interchange
    for cls in reversed(_classes):
        bpy.utils.unregister_class(cls)
