import os
import time

import bpy
from bpy.props import (
    BoolProperty,
    EnumProperty,
    FloatProperty,
    IntProperty,
    PointerProperty,
    StringProperty,
)

from . import utils

NODES = []

ASSET_TYPES = [
    ("STATIC_MESH", "Static Mesh", "Import the collection as a single static mesh"),
]


def _node_label(node, include_host=False):
    label = utils.engine_label(node.get("project_name"), node.get("engine_version"))
    if include_host:
        label += " ({}@{})".format(node.get("user") or "?", node.get("machine") or "?")
    return label


_NODE_ENUM_CACHE = []


def node_enum_items(self, context):
    include_host = len(NODES) > 1
    items = [
        ("__auto__", "Auto (first found)", "Use the first Unreal editor found on this PC", 0)
    ]
    for index, node in enumerate(NODES, start=1):
        items.append(
            (node["id"], _node_label(node, include_host), node.get("engine_version") or "", index)
        )
    _NODE_ENUM_CACHE[:] = items
    return _NODE_ENUM_CACHE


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
    if self.override_name and self.asset_name.strip() in ("", "SM_Unnamed"):
        self.asset_name = utils.sanitize_asset_name(
            self.collection.name if self.collection else ""
        )


class UEInterchangeSceneProperties(bpy.types.PropertyGroup):
    show_export: BoolProperty(
        name="Export",
        default=True,
        description="Expand or collapse the Export section",
    )
    show_source: BoolProperty(
        name="Source",
        default=True,
        description="Expand or collapse the Source section",
    )
    show_naming: BoolProperty(
        name="Naming",
        default=False,
        description="Expand or collapse the Naming section",
    )
    show_destination: BoolProperty(
        name="Destination",
        default=True,
        description="Expand or collapse the Destination section",
    )
    show_fbx: BoolProperty(
        name="FBX & Transform",
        default=False,
        description="Expand or collapse the FBX & Transform section",
    )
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
    selected_only: BoolProperty(
        name="Selected Only",
        default=False,
        description="Only export mesh objects in the chosen collection that are currently selected",
    )
    add_prefix: BoolProperty(
        name="Add Type Prefix",
        default=True,
        description="Prefix the asset name based on the asset type (SM_)",
    )
    override_name: BoolProperty(
        name="Custom Name",
        default=False,
        description="Use your own name instead of the collection/object name (per-mesh exports are numbered _01, _02, ...)",
        update=_on_override_toggle,
    )
    asset_name: StringProperty(
        name="Asset Name",
        default="",
        description="Custom asset name (the type prefix is added automatically when enabled)",
    )
    item_index: IntProperty(name="Active Item", default=0, min=0)
    engine_path: StringProperty(
        name="Engine Path",
        default="",
        description="Unreal content folder to import into, e.g. /Game/Props or /MyPlugin/Props (must already exist)",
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
    target_node: EnumProperty(name="Engine", items=node_enum_items, update=_on_target_node)
    status: StringProperty(name="Status", default="")
    last_result: StringProperty(name="Last Result", default="")
    running: BoolProperty(name="Running", default=False)
    progress: FloatProperty(name="Progress", default=0.0, min=0.0, max=1.0)


_classes = (UEInterchangeSceneProperties,)


def register():
    for cls in _classes:
        bpy.utils.register_class(cls)
    bpy.types.Scene.ue_interchange = PointerProperty(type=UEInterchangeSceneProperties)


def unregister():
    del bpy.types.Scene.ue_interchange
    for cls in reversed(_classes):
        bpy.utils.unregister_class(cls)
