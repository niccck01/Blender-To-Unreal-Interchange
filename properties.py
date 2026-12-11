import bpy
from bpy.props import BoolProperty, EnumProperty, PointerProperty, StringProperty

from . import utils

NODES = []

ASSET_TYPES = [
    ("STATIC_MESH", "Static Mesh", "Import the collection as a single static mesh"),
]

DEFAULT_ENGINE_PATH = "/Game/Interchange"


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


CONTENT_DIR = ""
_applying_hint = False
_syncing_name = False


def _generated_name(props):
    return utils.asset_name(
        props.collection.name if props.collection else "",
        props.asset_type,
        props.add_prefix,
    )


def _set_asset_name(props, value):
    global _syncing_name
    _syncing_name = True
    try:
        props.asset_name = value
    finally:
        _syncing_name = False


def _sync_asset_name(props):
    if props.override_name:
        return
    name = _generated_name(props)
    if props.asset_name != name:
        _set_asset_name(props, name)


def _on_name_source(self, context):
    _sync_asset_name(self)


def _on_asset_name(self, context):
    if _syncing_name:
        return
    if not self.override_name:
        self.override_name = True


def set_content_dir(path):
    global CONTENT_DIR
    CONTENT_DIR = path or ""


def apply_engine_folder_hint(props):
    global _applying_hint
    if props.engine_folder:
        return
    hint = utils.engine_folder_hint(props.engine_path, CONTENT_DIR)
    if hint:
        _applying_hint = True
        try:
            props.engine_folder = hint
        finally:
            _applying_hint = False


def _on_engine_folder(self, context):
    global _applying_hint
    if _applying_hint or not self.engine_folder:
        return
    try:
        path = utils.engine_path_from_folder(self.engine_folder, CONTENT_DIR)
    except ValueError as exc:
        self.status = str(exc)
        return
    self.engine_path = path
    if self.status.startswith("Select a folder inside"):
        self.status = ""


def _on_engine_path(self, context):
    global _applying_hint
    hint = utils.engine_folder_hint(self.engine_path, CONTENT_DIR)
    if not hint or hint == self.engine_folder:
        return
    current = ""
    if self.engine_folder:
        try:
            current = utils.engine_path_from_folder(self.engine_folder, CONTENT_DIR)
        except ValueError:
            current = ""
    if current == self.engine_path:
        return
    _applying_hint = True
    try:
        self.engine_folder = hint
    finally:
        _applying_hint = False


def _on_override_toggle(self, context):
    if self.override_name:
        if not self.asset_name:
            _set_asset_name(self, _generated_name(self))
    else:
        _sync_asset_name(self)


class UEInterchangeSceneProperties(bpy.types.PropertyGroup):
    collection: PointerProperty(
        name="Collection",
        type=bpy.types.Collection,
        description="Collection to export as one static mesh",
        update=_on_name_source,
    )
    asset_type: EnumProperty(
        name="Asset Type",
        items=ASSET_TYPES,
        default="STATIC_MESH",
        update=_on_name_source,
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
        update=_on_name_source,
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
        update=_on_asset_name,
    )
    engine_path: StringProperty(
        name="Engine Path",
        default=DEFAULT_ENGINE_PATH,
        description="Content folder inside Unreal, for example /Game/Props",
        update=_on_engine_path,
    )
    engine_folder: StringProperty(
        name="Engine Folder",
        default="",
        subtype='DIR_PATH',
        description="Browse to a folder inside your Unreal project's Content folder; Engine Path updates automatically",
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
    target_node: EnumProperty(name="Engine", items=node_enum_items)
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
