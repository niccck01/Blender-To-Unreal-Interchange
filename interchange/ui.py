import os
import textwrap

import bpy

from . import operators, properties, root_package, utils


def _collapsible_box(layout, props, prop_name, title, icon='NONE', summary="", summary_alert=False):
    try:
        from .. import toolkit_ui

        return toolkit_ui.collapsible_box(
            layout,
            props,
            prop_name,
            title,
            icon=icon,
            summary=summary,
            summary_alert=summary_alert,
        )
    except Exception:
        box = layout.box()
        is_open = bool(getattr(props, prop_name))
        row = box.row(align=True)
        row.prop(
            props,
            prop_name,
            text="",
            icon='TRIA_DOWN' if is_open else 'TRIA_RIGHT',
            emboss=False,
        )
        row.prop(props, prop_name, text=title, icon=icon, emboss=False)
        if summary:
            sub = row.row(align=True)
            sub.alignment = 'RIGHT'
            sub.alert = summary_alert
            sub.label(text=summary)
        return box, is_open


def _plural(count, word):
    return "{} {}{}".format(count, word, "" if count == 1 else "s")


def _meshes(props, context):
    return utils.collection_meshes(
        props.collection, props.selected_only, context.selected_objects
    )


def _export_items(props, context):
    if props.combine:
        return utils.collection_meshes(
            props.collection, props.selected_only, context.selected_objects
        )
    return utils.collection_batch_items(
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
        return ("Click refresh to connect to Unreal", 'INFO', False)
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


def _hint(layout, text, icon='INFO'):
    row = layout.row()
    row.scale_y = 0.85
    row.label(text=text, icon=icon)


def _draw_status(layout, text, icon, alert):
    col = layout.column(align=True)
    col.scale_y = 0.85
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
        row_icon = 'EMPTY_AXIS' if item.type == 'EMPTY' else 'MESH_DATA'
        row.prop(item, "name", text="", emboss=False, icon=row_icon)
        if not props.combine:
            asset = _LIST_NAMES.get(item.name, "")
            if asset:
                sub = row.row(align=True)
                sub.alignment = 'RIGHT'
                sub.label(text=asset, icon='FORWARD')

    def filter_items(self, context, data, propname):
        objects = getattr(data, propname)
        props = context.scene.ue_interchange
        allowed = set(_export_items(props, context))
        visible = self.bitflag_filter_item
        flags = [visible if obj in allowed else 0 for obj in objects]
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


def draw_header_extra(nav_box, context):
    props = context.scene.ue_interchange
    row = nav_box.row(align=True)
    if properties.NODES:
        row.label(text="", icon='LINKED')
        row.prop(props, "target_node", text="")
        row.operator("ue_interchange.find_engines", text="", icon='FILE_REFRESH')
        row.menu(UE_MT_panel_menu.bl_idname, text="", icon='THREE_DOTS')
        return

    operators.schedule_auto_discover()
    sub = row.row(align=True)
    sub.alert = not props.running
    sub.label(text="", icon='UNLINKED')
    if props.running:
        row.label(text=props.status or "Searching for Unreal editors...")
    else:
        row.label(text="No Unreal editor found")
    row.operator("ue_interchange.find_engines", text="", icon='FILE_REFRESH')
    row.menu(UE_MT_panel_menu.bl_idname, text="", icon='THREE_DOTS')

    if props.status == "Error" and props.last_result:
        _draw_status(nav_box, props.last_result, 'ERROR', True)


def draw_panel(layout, context):
    if not properties.NODES:
        return

    layout.use_property_split = False
    layout.use_property_decorate = False
    props = context.scene.ue_interchange
    meshes = _meshes(props, context)
    items = _export_items(props, context)
    count = 1 if (props.combine and meshes) else (len(items) if not props.combine else 0)

    # Export card
    box, is_open = _collapsible_box(
        layout, props, "show_export", "Export", icon='EXPORT'
    )
    if is_open:
        text, icon, alert = _status(props, context, meshes)
        if props.running:
            box.progress(factor=props.progress, type='BAR', text=text)
            box.operator("ue_interchange.cancel_export", icon='CANCEL')
        else:
            button = box.row()
            button.scale_y = 1.45
            button.enabled = (
                context.mode == 'OBJECT' and bool(props.engine_path.strip()) and count > 0
            )
            label = (
                "Export {} to Unreal".format(_plural(count, "Asset"))
                if count
                else "Export to Unreal"
            )
            button.operator("ue_interchange.export_selected", text=label, icon='EXPORT')
            _draw_status(box, text, icon, alert)

    # Source card
    col_name = props.collection.name if props.collection else "None"
    box, is_open = _collapsible_box(
        layout,
        props,
        "show_source",
        "Source",
        icon='OUTLINER_COLLECTION',
        summary=utils.short_summary(col_name),
        summary_alert=props.collection is None,
    )
    if is_open:
        if len(properties.ASSET_TYPES) > 1:
            box.prop(props, "asset_type", text="")
        box.prop(props, "collection", text="")

        toggles = box.row(align=True)
        toggles.prop(props, "combine", text="Combine Meshes", toggle=True)
        toggles.prop(props, "selected_only", text="Selected Only", toggle=True)

        if props.collection is not None:
            total = len(utils.collection_meshes(props.collection))
            if props.selected_only:
                info = "{} of {} meshes selected".format(len(meshes), total)
            else:
                info = _plural(total, "mesh").replace("meshs", "meshes")
            row = box.row()
            row.scale_y = 0.85
            row.alert = not meshes
            row.label(text=info, icon='MESH_DATA')

    # Naming card
    naming_summary = (
        _combined_name(props) if props.combine else _plural(len(items), "asset")
    )
    box, is_open = _collapsible_box(
        layout,
        props,
        "show_naming",
        "Naming",
        icon='SORTALPHA',
        summary=utils.short_summary(naming_summary),
    )
    if is_open:
        toggles = box.row(align=True)
        toggles.prop(props, "add_prefix", text="Type Prefix", toggle=True)
        toggles.prop(props, "override_name", text="Custom Name", toggle=True)
        if props.override_name:
            box.prop(props, "asset_name", text="Name" if props.combine else "Base Name")

        if props.collection is None:
            _hint(box, "Pick a collection in Source")
        else:
            _LIST_NAMES.clear()
            if props.combine:
                name_box = box.box()
                name_box.label(text=_combined_name(props), icon='MESH_DATA')
                caption = "{} joined into this asset".format(_plural(len(meshes), "mesh"))
            else:
                _LIST_NAMES.update(_per_mesh_name_map(props, items))
                caption = "{} to export".format(_plural(len(items), "asset"))
            caption = caption.replace("meshs", "meshes")
            if props.selected_only:
                caption += " (selected only)"

            row = box.row()
            row.scale_y = 0.85
            row.alert = not items
            row.label(text=caption, icon='INFO')
            box.template_list(
                "UE_UL_export_items",
                "",
                props.collection,
                "all_objects",
                props,
                "item_index",
                rows=5,
            )

    # Destination card
    engine_path = props.engine_path.strip()
    box, is_open = _collapsible_box(
        layout,
        props,
        "show_destination",
        "Destination",
        icon='FILE_FOLDER',
        summary=utils.short_summary(engine_path or "Not set"),
        summary_alert=not engine_path,
    )
    if is_open:
        box.label(text="Unreal Folder")
        row = box.row(align=True)
        row.prop(props, "engine_path", text="")
        browse = row.row(align=True)
        browse.enabled = bool(properties.CONTENT_DIR)
        browse.operator("ue_interchange.browse_engine_folder", text="", icon='FILE_FOLDER')

        box.label(text="FBX Output Folder")
        box.prop(props, "source_dir", text="")
        hint = _source_dir_hint(props)
        if hint:
            _hint(box, hint)

    # FBX & Transform card
    box, is_open = _collapsible_box(
        layout,
        props,
        "show_fbx",
        "FBX & Transform",
        icon='OBJECT_ORIGIN',
        summary=utils.short_summary(_preset_label(props)),
    )
    if is_open:
        row = box.row(align=True)
        row.prop(props, "fbx_preset", text="")
        row.operator("ue_interchange.refresh_presets", text="", icon='FILE_REFRESH')
        if props.fbx_preset not in ("", utils.FBX_PRESET_DEFAULT):
            _hint(box, "Scale, axes and smoothing come from the preset")

        box.prop(props, "zero_location", text="Zero Location", toggle=True)

        box.label(text="Apply Transforms")
        apply_row = box.row(align=True)
        apply_row.prop(props, "apply_location", text="Location", toggle=True)
        apply_row.prop(props, "apply_rotation", text="Rotation", toggle=True)
        apply_row.prop(props, "apply_scale", text="Scale", toggle=True)


class UE_PT_interchange_standalone(bpy.types.Panel):
    """Fallback panel used only when Interchange is run outside Tame Toolkit."""

    bl_idname = "UE_PT_interchange_standalone"
    bl_label = "Unreal Interchange"
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = "Unreal Interchange"

    def draw(self, context):
        draw_header_extra(self.layout.box(), context)
        draw_panel(self.layout, context)


_OTHER_CLASSES = (UE_UL_export_items, UE_MT_panel_menu)
_using_host = False


def register():
    global _using_host
    for cls in _OTHER_CLASSES:
        bpy.utils.register_class(cls)
    try:
        from .. import toolkit_ui

        toolkit_ui.register_toolkit_header("INTERCHANGE", draw_header_extra)
        toolkit_ui.register_toolkit_drawer("INTERCHANGE", draw_panel)
        _using_host = True
    except Exception:
        bpy.utils.register_class(UE_PT_interchange_standalone)
        _using_host = False


def unregister():
    global _using_host
    if _using_host:
        try:
            from .. import toolkit_ui

            toolkit_ui.unregister_toolkit_header("INTERCHANGE")
            toolkit_ui.unregister_toolkit_drawer("INTERCHANGE")
        except Exception:
            pass
        _using_host = False
    elif UE_PT_interchange_standalone.is_registered:
        bpy.utils.unregister_class(UE_PT_interchange_standalone)
    for cls in reversed(_OTHER_CLASSES):
        bpy.utils.unregister_class(cls)
