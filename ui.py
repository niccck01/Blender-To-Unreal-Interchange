import os
import sys
import textwrap

import bpy

from . import properties, utils


def _wrapped(layout, text, width=56, max_lines=10):
    lines = textwrap.wrap(str(text), width) or [""]
    for line in lines[:max_lines]:
        layout.label(text=line)
    if len(lines) > max_lines:
        layout.label(text="...")


def _addon_version():
    module = sys.modules.get(__package__)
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


def _export_file_text(props):
    source_dir = utils.resolve_source_dir(props.source_dir)
    if props.combine:
        name = utils.asset_name(
            props.collection.name if props.collection else "",
            props.asset_type,
            props.add_prefix,
            props.asset_name if props.override_name else "",
        )
        return _elide_path(os.path.join(source_dir, name + ".fbx"))
    meshes = (
        [obj for obj in props.collection.all_objects if obj.type == 'MESH']
        if props.collection
        else []
    )
    if meshes:
        return "{} FBX file{} in {}".format(
            len(meshes),
            "" if len(meshes) == 1 else "s",
            _elide_path(source_dir),
        )
    return _elide_path(source_dir)


def _status(props, context):
    if props.status == "Error":
        return (props.last_result or "Export failed", 'ERROR', True)
    if props.running:
        return (props.status or "Working...", 'INFO', False)
    if not getattr(bpy.app, "online_access", True):
        return ("Enable online access in Preferences > System", 'ERROR', True)
    if context.mode != 'OBJECT':
        return ("Switch to Object Mode to export", 'ERROR', True)
    if not properties.CONTENT_DIR and not props.engine_path.strip():
        return ("Click refresh to connect to a running Unreal Editor", 'INFO', False)
    if not props.engine_path.strip():
        return ("Choose an export folder inside Unreal Content", 'INFO', True)
    if props.collection is None:
        return ("Select a collection to export", 'INFO', False)
    meshes = [obj for obj in props.collection.all_objects if obj.type == 'MESH']
    if not meshes:
        return (
            "Collection '{}' has no mesh objects".format(props.collection.name),
            'ERROR',
            True,
        )
    if props.status.startswith("Done") and props.last_result:
        return (props.last_result, 'CHECKMARK', False)
    count = 1 if props.combine else len(meshes)
    return (
        "Ready to export {} selected asset{}.".format(count, "" if count == 1 else "s"),
        'CHECKMARK',
        False,
    )


def _collapsible_box(layout, props, prop_name, title, icon):
    box = layout.box()
    expanded = getattr(props, prop_name)
    row = box.row(align=True)
    row.alignment = 'LEFT'
    row.prop(
        props,
        prop_name,
        text="",
        icon='DISCLOSURE_TRI_DOWN' if expanded else 'DISCLOSURE_TRI_RIGHT',
        emboss=False,
    )
    row.prop(props, prop_name, text=title, icon=icon, emboss=False)
    return box, expanded


def _draw_target(layout, props):
    box, expanded = _collapsible_box(layout, props, "show_target", "Target Connection", 'TRACKER')
    if not expanded:
        return

    row = box.row()
    split = row.split(factor=0.5)
    split.label(text="Target Editor")
    status = split.column()
    status.alignment = 'RIGHT'
    if properties.NODES:
        status.label(text="Connected", icon='CHECKMARK')
    else:
        status.alert = True
        status.label(text="Not connected", icon='ERROR')

    row = box.row(align=True)
    row.prop(props, "target_node", text="")
    row.operator("ue_interchange.find_engines", text="", icon='FILE_REFRESH')

    if properties.NODES:
        count = len(properties.NODES)
        box.label(
            text="Found {} Unreal Editor{}".format(count, "" if count == 1 else "s"),
            icon='CHECKMARK',
        )
    elif props.running:
        box.label(text=props.status or "Searching for Unreal editors...", icon='INFO')
    else:
        box.label(text="No Unreal Editor found yet", icon='INFO')


def _draw_asset_naming(layout, props):
    box, expanded = _collapsible_box(layout, props, "show_asset_naming", "Asset & Naming", 'PACKAGE')
    if not expanded:
        return

    row = box.row(align=True)
    left = row.column(align=True)
    left.label(text="Asset Type")
    left.prop(props, "asset_type", text="")
    right = row.column(align=True)
    right.label(text="Collection")
    right.prop(props, "collection", text="")

    row = box.row(align=True)
    row.label(text="Naming")
    naming = row.column(align=True)
    naming.prop(props, "add_prefix")
    custom = naming.row()
    custom.enabled = props.combine
    custom.prop(props, "override_name")

    if props.combine:
        collection_name = props.collection.name if props.collection else ""
        grid = box.grid_flow(row_major=True, columns=2, align=True)
        grid.label(text="Asset Name")
        if props.override_name:
            grid.prop(props, "asset_name", text="")
            override = props.asset_name
        else:
            preview = utils.asset_name(
                collection_name, props.asset_type, props.add_prefix
            )
            grid.label(text=preview)
            override = ""

        prefix, base = utils.asset_name_parts(
            collection_name, props.asset_type, props.add_prefix, override
        )
        box.label(text="Prefix: {} | Base: {}".format(prefix or "none", base))
    else:
        meshes = (
            [obj for obj in props.collection.all_objects if obj.type == 'MESH']
            if props.collection
            else []
        )
        names = [
            utils.asset_name(obj.name, props.asset_type, props.add_prefix)
            for obj in meshes
        ]
        box.label(text="Assets")
        if names:
            shown = ", ".join(names[:6])
            if len(names) > 6:
                shown += ", ..."
            _wrapped(
                box,
                "{} asset(s): {}".format(len(names), shown),
                width=40,
                max_lines=4,
            )
        else:
            box.label(text="No mesh objects in the collection")


def _draw_paths(layout, props):
    box, expanded = _collapsible_box(layout, props, "show_paths", "Paths & Destination", 'LINKED')
    if not expanded:
        return

    grid = box.grid_flow(row_major=True, columns=2, align=True)
    grid.label(text="Engine Folder")
    folder_row = grid.row(align=True)
    folder_row.enabled = bool(properties.CONTENT_DIR)
    folder_row.prop(props, "engine_folder", text="")
    folder_row.operator("ue_interchange.browse_engine_folder", text="", icon='FILE_FOLDER')
    grid.label(text="Source Folder")
    grid.prop(props, "source_dir", text="")

    row = box.row()
    split = row.split(factor=0.78)
    split.label(text="Export File: {}".format(_export_file_text(props)))
    badge = split.column()
    badge.alignment = 'RIGHT'
    badge.label(text=".FBX")


def _draw_export_settings(layout, props):
    box, expanded = _collapsible_box(layout, props, "show_export_settings", "Export Settings", 'SETTINGS')
    if not expanded:
        return

    box.label(text="FBX Preset")
    preset_row = box.row(align=True)
    preset_row.prop(props, "fbx_preset", text="")
    preset_row.operator("ue_interchange.refresh_presets", text="", icon='FILE_REFRESH')

    box.label(text="Mesh Options")
    box.prop(props, "combine")
    box.prop(props, "zero_location")

    box.label(text="Apply on Export")
    row = box.row(align=True)
    row.prop(props, "apply_location")
    row.prop(props, "apply_rotation")
    row.prop(props, "apply_scale")


def _draw_actions(layout, context, props):
    box, expanded = _collapsible_box(layout, props, "show_actions", "Actions & Configuration", 'TOOL_SETTINGS')
    if not expanded:
        return

    has_meshes = bool(
        props.collection and any(obj.type == 'MESH' for obj in props.collection.all_objects)
    )
    column = box.column()
    column.enabled = (
        not props.running
        and context.mode == 'OBJECT'
        and bool(props.engine_path.strip())
        and has_meshes
    )
    column.operator("ue_interchange.export_selected", text="Export to Unreal", icon='EXPORT')
    box.operator(
        "preferences.addon_show", text="Add-on Settings", icon='PREFERENCES'
    ).module = __package__

    if props.running:
        box.operator("ue_interchange.cancel_export", icon='CANCEL')

    text, icon, alert = _status(props, context)
    if len(text) > 40:
        _wrapped(box, text, width=34)
    else:
        row = box.row()
        row.alert = alert
        row.label(text=text, icon=icon)


class UE_MT_panel_menu(bpy.types.Menu):
    bl_idname = "UE_MT_panel_menu"
    bl_label = "Export Options"

    def draw(self, context):
        layout = self.layout
        props = context.scene.ue_interchange
        layout.operator("ue_interchange.find_engines", icon='FILE_REFRESH')
        if props.running:
            layout.operator("ue_interchange.cancel_export", icon='CANCEL')
        layout.separator()
        layout.operator(
            "preferences.addon_show", text="Add-on Settings", icon='PREFERENCES'
        ).module = __package__


class UE_PT_export(bpy.types.Panel):
    bl_label = "Export to Unreal"
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = "Unreal Interchange"

    def draw_header(self, context):
        layout = self.layout
        version = _addon_version()
        if version:
            layout.label(text=version)
        layout.menu(UE_MT_panel_menu.bl_idname, text="", icon='THREE_DOTS')

    def draw(self, context):
        layout = self.layout
        props = context.scene.ue_interchange

        _draw_target(layout, props)
        _draw_asset_naming(layout, props)
        _draw_paths(layout, props)
        _draw_export_settings(layout, props)
        _draw_actions(layout, context, props)


_classes = (UE_MT_panel_menu, UE_PT_export)


def register():
    for cls in _classes:
        bpy.utils.register_class(cls)


def unregister():
    for cls in reversed(_classes):
        bpy.utils.unregister_class(cls)
