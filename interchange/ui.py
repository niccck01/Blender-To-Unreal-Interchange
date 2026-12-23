import os
import sys
import textwrap

import bpy

from . import properties, root_package, utils


def _is_toolkit_active(context):
    try:
        from .. import toolkit_ui

        return toolkit_ui.is_toolkit_active(context, "INTERCHANGE")
    except Exception:
        return True


def _register_panels(panels):
    try:
        from .. import toolkit_ui

        toolkit_ui.register_toolkit_panels(panels)
    except Exception:
        for cls in panels:
            bpy.utils.register_class(cls)


def _unregister_panels(panels):
    try:
        from .. import toolkit_ui

        toolkit_ui.unregister_toolkit_panels(panels)
    except Exception:
        for cls in reversed(panels):
            if cls.is_registered:
                bpy.utils.unregister_class(cls)


def _addon_version():
    module = sys.modules.get(root_package())
    info = getattr(module, "bl_info", None) or {}
    version = info.get("version") or ()
    if isinstance(version, (tuple, list)) and version:
        return "v" + ".".join(str(part) for part in version)
    if version:
        return "v{}".format(version)
    return ""


def _elide_path(path, max_chars=40):
    value = os.path.normpath(path).replace("\\", "/")
    if len(value) <= max_chars:
        return value
    head_len = max(2, max_chars // 2 - 2)
    tail_len = max(3, max_chars - head_len - 3)
    return value[:head_len] + "..." + value[-tail_len:]


def _plural(count, word):
    return "{} {}{}".format(count, word, "" if count == 1 else "s")


def _meshes(props, context):
    return utils.collection_meshes(
        props.collection, props.selected_only, context.selected_objects
    )


def _combined_name(props):
    return utils.asset_name(
        props.collection.name if props.collection else "",
        props.asset_type,
        props.add_prefix,
        props.asset_name if props.override_name else "",
    )


def _asset_count(props, meshes):
    if not meshes:
        return 0
    return 1 if props.combine else len(meshes)


def _source_dir_hint(props):
    if props.source_dir.strip():
        return ""
    if bpy.data.filepath:
        return "Default: blend file folder"
    return "Default: Documents (blend file not saved)"


def _preset_label(props):
    if props.fbx_preset in ("", utils.FBX_PRESET_DEFAULT):
        return "Add-on Defaults"
    return utils.preset_display_name(props.fbx_preset)


def _status(props, context, meshes):
    if props.status == "Error":
        return (props.last_result or "Export failed", 'ERROR', True)
    if props.running:
        return (props.status or "Working...", 'INFO', False)
    if not getattr(bpy.app, "online_access", True):
        return ("Enable online access in Preferences > System", 'ERROR', True)
    if context.mode != 'OBJECT':
        return ("Switch to Object Mode to export", 'ERROR', True)
    if not properties.NODES and not props.engine_path.strip():
        return ("Click refresh to connect to a running Unreal Editor", 'INFO', False)
    if props.collection is None:
        return ("Pick a collection to export", 'INFO', False)
    if not meshes:
        if props.selected_only:
            return (
                "No selected mesh objects in '{}'".format(props.collection.name),
                'ERROR',
                True,
            )
        return (
            "Collection '{}' has no mesh objects".format(props.collection.name),
            'ERROR',
            True,
        )
    if not props.engine_path.strip():
        return ("Choose an Unreal destination folder", 'INFO', True)
    if props.status.startswith("Done") and props.last_result:
        return (props.last_result, 'CHECKMARK', False)
    count = _asset_count(props, meshes)
    return (
        "Ready: {} to {}".format(_plural(count, "asset"), props.engine_path),
        'CHECKMARK',
        False,
    )



def _header_summary(layout, text, alert=False):
    row = layout.row(align=True)
    row.alert = alert
    row.label(text=utils.short_summary(text))


def _hint(layout, text, icon='INFO'):
    row = layout.row()
    row.scale_y = 0.8
    row.label(text=text, icon=icon)


def _draw_status(layout, text, icon, alert):
    col = layout.column(align=True)
    col.alert = alert
    lines = textwrap.wrap(text, 44) or [""]
    col.label(text=lines[0], icon=icon)
    for line in lines[1:6]:
        col.label(text=line)
    if len(lines) > 6:
        col.label(text="...")


_LIST_NAMES = {}


def _per_mesh_name_map(props, meshes):
    names = utils.per_mesh_asset_names(
        [obj.name for obj in meshes],
        props.asset_type,
        props.add_prefix,
        props.asset_name if props.override_name else "",
    )
    return {obj.name: name for obj, name in zip(meshes, names)}


class UE_UL_export_items(bpy.types.UIList):
    """Meshes in the chosen collection that will be exported (selected only when enabled)."""

    bl_idname = "UE_UL_export_items"

    def draw_item(self, context, layout, data, item, icon, active_data, active_propname, index):
        props = context.scene.ue_interchange
        row = layout.row(align=True)
        row.prop(item, "name", text="", emboss=False, icon='MESH_DATA')
        if not props.combine:
            asset = _LIST_NAMES.get(item.name, "")
            if asset:
                sub = row.row(align=True)
                sub.alignment = 'RIGHT'
                sub.label(text=asset, icon='FORWARD')

    def filter_items(self, context, data, propname):
        objects = getattr(data, propname)
        props = context.scene.ue_interchange
        selected = (
            {obj.name for obj in context.selected_objects} if props.selected_only else None
        )
        visible = self.bitflag_filter_item
        flags = [
            visible
            if obj.type == 'MESH'
            and not utils.is_collision_object(obj)
            and (selected is None or obj.name in selected)
            else 0
            for obj in objects
        ]
        if self.filter_name:
            by_name = bpy.types.UI_UL_list.filter_items_by_name(
                self.filter_name, visible, objects, "name", reverse=False
            )
            flags = [a & b for a, b in zip(flags, by_name)]
        order = []
        if self.use_filter_sort_alpha:
            order = bpy.types.UI_UL_list.sort_items_by_name(objects, "name")
        return flags, order


class UE_MT_panel_menu(bpy.types.Menu):
    bl_idname = "UE_MT_panel_menu"
    bl_label = "Interchange Options"

    def draw(self, context):
        layout = self.layout
        props = context.scene.ue_interchange
        layout.operator("ue_interchange.find_engines", icon='FILE_REFRESH')
        layout.operator("ue_interchange.refresh_presets", icon='PRESET')
        if props.running:
            layout.operator("ue_interchange.cancel_export", icon='CANCEL')
        layout.separator()
        layout.operator(
            "preferences.addon_show", text="Add-on Settings", icon='PREFERENCES'
        ).module = root_package()


class _InterchangePanel:
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = "Tame Toolkit"

    header_icon = 'NONE'

    @classmethod
    def poll(cls, context):
        return _is_toolkit_active(context)

    def draw_header(self, context):
        self.layout.label(text="", icon=self.header_icon)

    def setup(self, context):
        layout = self.layout
        layout.use_property_split = False
        layout.use_property_decorate = False
        props = context.scene.ue_interchange
        return layout, props, _meshes(props, context)


class UE_PT_export(_InterchangePanel, bpy.types.Panel):
    bl_idname = "UE_PT_export"
    bl_label = "Export"
    bl_order = 1
    header_icon = 'EXPORT'

    def draw_header_preset(self, context):
        layout = self.layout
        layout.menu(UE_MT_panel_menu.bl_idname, text="", icon='THREE_DOTS')

    def draw(self, context):
        layout, props, meshes = self.setup(context)

        row = layout.row(align=True)
        if properties.NODES:
            row.label(text="", icon='LINKED')
        else:
            sub = row.row(align=True)
            sub.alert = True
            sub.label(text="", icon='UNLINKED')
        row.prop(props, "target_node", text="")
        row.operator("ue_interchange.find_engines", text="", icon='FILE_REFRESH')

        layout.separator()
        text, icon, alert = _status(props, context, meshes)
        if props.running:
            layout.progress(factor=props.progress, type='BAR', text=text)
            layout.operator("ue_interchange.cancel_export", icon='CANCEL')
            return

        _draw_status(layout, text, icon, alert)
        count = _asset_count(props, meshes)
        button = layout.row()
        button.scale_y = 1.5
        button.enabled = (
            context.mode == 'OBJECT' and bool(props.engine_path.strip()) and count > 0
        )
        label = (
            "Export {} to Unreal".format(_plural(count, "Asset")) if count else "Export to Unreal"
        )
        button.operator("ue_interchange.export_selected", text=label, icon='EXPORT')


class UE_PT_source(_InterchangePanel, bpy.types.Panel):
    bl_idname = "UE_PT_source"
    bl_label = "Source"
    bl_order = 2
    header_icon = 'OUTLINER_COLLECTION'

    def draw_header_preset(self, context):
        props = context.scene.ue_interchange
        name = props.collection.name if props.collection else "None"
        _header_summary(self.layout, name, alert=props.collection is None)

    def draw(self, context):
        layout, props, meshes = self.setup(context)
        if len(properties.ASSET_TYPES) > 1:
            layout.prop(props, "asset_type", text="")
        layout.prop(props, "collection", text="")

        layout.use_property_split = True
        col = layout.column(heading="Export", align=True)
        col.prop(props, "combine", text="Combine Meshes")
        col.prop(props, "selected_only", text="Selected Only")
        layout.use_property_split = False

        if props.collection is not None:
            total = len(utils.collection_meshes(props.collection))
            if props.selected_only:
                text = "{} of {} meshes selected".format(len(meshes), total)
            else:
                text = _plural(total, "mesh").replace("meshs", "meshes")
            row = layout.row()
            row.scale_y = 0.8
            row.alert = not meshes
            row.label(text=text, icon='MESH_DATA')


class UE_PT_naming(_InterchangePanel, bpy.types.Panel):
    bl_idname = "UE_PT_naming"
    bl_label = "Naming"
    bl_order = 3
    header_icon = 'SORTALPHA'

    def draw_header_preset(self, context):
        props = context.scene.ue_interchange
        if props.combine:
            text = _combined_name(props)
        else:
            text = _plural(len(_meshes(props, context)), "asset")
        _header_summary(self.layout, text)

    def draw(self, context):
        layout, props, meshes = self.setup(context)

        layout.use_property_split = True
        col = layout.column(heading="Naming", align=True)
        col.prop(props, "add_prefix", text="Type Prefix")
        col.prop(props, "override_name", text="Custom Name")
        if props.override_name:
            col.prop(props, "asset_name", text="Name" if props.combine else "Base Name")
        layout.use_property_split = False

        if props.collection is None:
            _hint(layout, "Pick a collection in Source")
            return

        _LIST_NAMES.clear()
        if props.combine:
            box = layout.box()
            box.label(text=_combined_name(props), icon='MESH_DATA')
            caption = "{} joined into this asset".format(_plural(len(meshes), "mesh"))
        else:
            _LIST_NAMES.update(_per_mesh_name_map(props, meshes))
            caption = "{} to export".format(_plural(len(meshes), "asset"))
        caption = caption.replace("meshs", "meshes")
        if props.selected_only:
            caption += " (selected only)"

        row = layout.row()
        row.alert = not meshes
        row.label(text=caption)
        layout.template_list(
            "UE_UL_export_items",
            "",
            props.collection,
            "all_objects",
            props,
            "item_index",
            rows=5,
        )


class UE_PT_destination(_InterchangePanel, bpy.types.Panel):
    bl_idname = "UE_PT_destination"
    bl_label = "Destination"
    bl_order = 4
    header_icon = 'FILE_FOLDER'

    def draw_header_preset(self, context):
        props = context.scene.ue_interchange
        path = props.engine_path.strip()
        _header_summary(self.layout, path or "Not set", alert=not path)

    def draw(self, context):
        layout, props, _meshes_unused = self.setup(context)

        layout.label(text="Unreal Folder")
        row = layout.row(align=True)
        row.prop(props, "engine_path", text="")
        browse = row.row(align=True)
        browse.enabled = bool(properties.CONTENT_DIR)
        browse.operator("ue_interchange.browse_engine_folder", text="", icon='FILE_FOLDER')

        layout.label(text="FBX Output Folder")
        layout.prop(props, "source_dir", text="")
        hint = _source_dir_hint(props)
        if hint:
            _hint(layout, hint)


class UE_PT_fbx(_InterchangePanel, bpy.types.Panel):
    bl_idname = "UE_PT_fbx"
    bl_label = "FBX & Transform"
    bl_order = 5
    bl_options = {'DEFAULT_CLOSED'}
    header_icon = 'OBJECT_ORIGIN'

    def draw_header_preset(self, context):
        _header_summary(self.layout, _preset_label(context.scene.ue_interchange))

    def draw(self, context):
        layout, props, _meshes_unused = self.setup(context)

        layout.label(text="FBX Preset")
        row = layout.row(align=True)
        row.prop(props, "fbx_preset", text="")
        row.operator("ue_interchange.refresh_presets", text="", icon='FILE_REFRESH')
        if props.fbx_preset not in ("", utils.FBX_PRESET_DEFAULT):
            _hint(layout, "Scale, axes and smoothing come from the preset")

        layout.separator()
        layout.use_property_split = True
        col = layout.column(heading="Placement", align=True)
        col.prop(props, "zero_location", text="Zero Location")

        col = layout.column(heading="Apply", align=True)
        col.prop(props, "apply_location", text="Location")
        col.prop(props, "apply_rotation", text="Rotation")
        col.prop(props, "apply_scale", text="Scale")


_classes = (
    UE_UL_export_items,
    UE_MT_panel_menu,
    UE_PT_export,
    UE_PT_source,
    UE_PT_naming,
    UE_PT_destination,
    UE_PT_fbx,
)

_PANELS = (UE_PT_export, UE_PT_source, UE_PT_naming, UE_PT_destination, UE_PT_fbx)
_OTHER_CLASSES = (UE_UL_export_items, UE_MT_panel_menu)

DEFAULT_CATEGORY = "Unreal Interchange"
PROPERTIES_CONTEXTS = {
    "PROPERTIES_SCENE": "scene",
    "PROPERTIES_OUTPUT": "output",
    "PROPERTIES_OBJECT": "object",
    "PROPERTIES_TOOL": "tool",
}


def _configure_panels(location, category):
    """Point every panel class at the sidebar or a Properties editor tab."""
    context_name = PROPERTIES_CONTEXTS.get(location)
    for cls in _PANELS:
        for attr in ("bl_context", "bl_parent_id"):
            if attr in cls.__dict__:
                delattr(cls, attr)
        if context_name is None:
            cls.bl_space_type = 'VIEW_3D'
            cls.bl_region_type = 'UI'
            cls.bl_category = (category or "").strip() or DEFAULT_CATEGORY
        else:
            # One collapsible "Unreal Interchange" panel with the sections nested inside,
            # so it doesn't scatter between Blender's own panels in that tab.
            cls.bl_space_type = 'PROPERTIES'
            cls.bl_region_type = 'WINDOW'
            cls.bl_context = context_name
            if cls is not UE_PT_export:
                cls.bl_parent_id = UE_PT_export.bl_idname
    UE_PT_export.bl_label = "Interchange" if context_name is None else "Unreal Interchange"


def _register_panels():
    for cls in _PANELS:
        bpy.utils.register_class(cls)


def _unregister_panels():
    for cls in reversed(_PANELS):
        if cls.is_registered:
            bpy.utils.unregister_class(cls)


def relocate_panels(location, category=DEFAULT_CATEGORY):
    was_registered = UE_PT_export.is_registered
    if was_registered:
        _unregister_panels()
    _configure_panels(location, category)
    if was_registered:
        _register_panels()


def _saved_location():
    try:
        from .prefs import get_prefs

        prefs = get_prefs()
        return prefs.panel_location, prefs.sidebar_category
    except Exception:
        return "SIDEBAR", DEFAULT_CATEGORY


def register():
    for cls in _OTHER_CLASSES:
        bpy.utils.register_class(cls)
    _register_panels(_PANELS)


def unregister():
    _unregister_panels(_PANELS)
    for cls in reversed(_OTHER_CLASSES):
        bpy.utils.unregister_class(cls)
