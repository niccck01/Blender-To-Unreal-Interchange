"""Shared root panel, Hard Ops-style top navigation bar, and collapsible card registry for Tame Toolkit."""

import os
import sys
import tomllib

import bpy
from bpy.props import EnumProperty, PointerProperty

DEFAULT_CATEGORY = "Tame Toolkit"
PROPERTIES_CONTEXTS = {
    "PROPERTIES_SCENE": "scene",
    "PROPERTIES_OUTPUT": "output",
    "PROPERTIES_OBJECT": "object",
    "PROPERTIES_TOOL": "tool",
}

TOOLKIT_ITEMS = [
    (
        "INTERCHANGE",
        "Unreal Interchange",
        "Export static meshes to a running Unreal Engine editor",
        'EXPORT',
        1,
    ),
    (
        "STATIC_MESH",
        "Static Mesh Toolkit",
        "Collision and socket generators for Unreal static meshes",
        'MESH_CUBE',
        2,
    ),
]

_TOOLKIT_LABELS = {item[0]: item[1] for item in TOOLKIT_ITEMS}
_TOOLKIT_ICONS = {item[0]: item[3] for item in TOOLKIT_ITEMS}
_TOOLKIT_VALUES = {item[0]: item[4] for item in TOOLKIT_ITEMS}
_EMPTY_ENUM_ITEM = (
    "NONE",
    "No Modules Enabled",
    "Enable a sub-addon in Tame Toolkit Preferences",
    'INFO',
    0,
)
_ENUM_CACHE = []

_TOOLKIT_DRAWERS = {}
_TOOLKIT_HEADER_DRAWERS = {}
_CURRENT_LOCATION = "SIDEBAR"
_CURRENT_CATEGORY = DEFAULT_CATEGORY


def _addon_version():
    manifest_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "blender_manifest.toml")
    try:
        with open(manifest_path, "rb") as handle:
            data = tomllib.load(handle)
        version = str(data.get("version") or "").strip()
        if version:
            return version if version.startswith("v") else "v" + version
    except Exception:
        pass
    module = sys.modules.get(__package__)
    info = getattr(module, "bl_info", None) or {}
    version = info.get("version") or ()
    if isinstance(version, (tuple, list)) and version:
        return "v" + ".".join(str(part) for part in version)
    if version:
        return "v{}".format(version)
    return ""


def _enabled_ids(context=None):
    try:
        from . import enabled_toolkit_ids

        return enabled_toolkit_ids(context)
    except Exception:
        return [item[0] for item in TOOLKIT_ITEMS]


def _toolkit_enum_items(self, context):
    enabled = set(_enabled_ids(context))
    items = [item for item in TOOLKIT_ITEMS if item[0] in enabled]
    if not items:
        items = [_EMPTY_ENUM_ITEM]
    _ENUM_CACHE[:] = items
    return _ENUM_CACHE


def _redraw_ui():
    try:
        wm = getattr(bpy.context, "window_manager", None)
        if wm is None:
            return
        for window in wm.windows:
            for area in window.screen.areas:
                if area.type in {'VIEW_3D', 'PROPERTIES'}:
                    area.tag_redraw()
    except Exception:
        pass


def sync_active_toolkit(enabled_ids):
    """Ensure every scene points at an enabled toolkit (or NONE) and redraw panels."""
    fallback = enabled_ids[0] if enabled_ids else "NONE"
    allowed_values = {_TOOLKIT_VALUES[tid] for tid in enabled_ids} if enabled_ids else {0}
    scenes = getattr(bpy.data, "scenes", None)
    if scenes is not None:
        for scene in scenes:
            props = getattr(scene, "tame_toolkit", None)
            if props is None:
                continue
            current_value = props.get("active_toolkit")
            if current_value is None or current_value not in allowed_values:
                props.active_toolkit = fallback
    _redraw_ui()


def is_toolkit_active(context, toolkit_id):
    enabled = _enabled_ids(context)
    if toolkit_id not in enabled:
        return False
    scene = getattr(context, "scene", None)
    props = getattr(scene, "tame_toolkit", None)
    if props is None:
        return toolkit_id == enabled[0]
    active = props.active_toolkit
    if active not in enabled:
        return toolkit_id == enabled[0]
    return active == toolkit_id


def collapsible_box(
    layout,
    props,
    prop_name,
    title,
    icon='NONE',
    summary="",
    summary_alert=False,
):
    """Draw a rounded card box with a clickable collapsible header and optional summary."""
    box = layout.box()
    is_open = bool(getattr(props, prop_name))
    header = box.row(align=True)
    header.prop(
        props,
        prop_name,
        text="",
        icon='TRIA_DOWN' if is_open else 'TRIA_RIGHT',
        emboss=False,
    )
    header.prop(props, prop_name, text=title, icon=icon, emboss=False)
    if summary:
        sub = header.row(align=True)
        sub.alignment = 'RIGHT'
        sub.alert = summary_alert
        sub.label(text=summary)
    return box, is_open


def register_toolkit_drawer(toolkit_id, draw_fn):
    """Register a draw(layout, context) callback for a toolkit inside TAME_PT_main."""
    _TOOLKIT_DRAWERS[toolkit_id] = draw_fn
    _redraw_ui()


def unregister_toolkit_drawer(toolkit_id):
    """Remove a previously registered toolkit drawer callback."""
    _TOOLKIT_DRAWERS.pop(toolkit_id, None)
    _redraw_ui()


def register_toolkit_header(toolkit_id, draw_fn):
    """Register a draw(nav_box, context) callback inside the header box for a toolkit."""
    _TOOLKIT_HEADER_DRAWERS[toolkit_id] = draw_fn
    _redraw_ui()


def unregister_toolkit_header(toolkit_id):
    """Remove a previously registered toolkit header callback."""
    _TOOLKIT_HEADER_DRAWERS.pop(toolkit_id, None)
    _redraw_ui()


class TameToolkitSceneProperties(bpy.types.PropertyGroup):
    active_toolkit: EnumProperty(
        name="Active Toolkit",
        items=_toolkit_enum_items,
        description="Switch between enabled Tame Toolkit modules",
    )


class TAME_MT_panel_menu(bpy.types.Menu):
    bl_idname = "TAME_MT_panel_menu"
    bl_label = "Tame Toolkit Options"

    def draw(self, context):
        layout = self.layout
        layout.operator(
            "preferences.addon_show", text="Add-on Settings", icon='PREFERENCES'
        ).module = __package__


class TAME_PT_main(bpy.types.Panel):
    bl_idname = "TAME_PT_main"
    bl_label = "Tame Toolkit"
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = DEFAULT_CATEGORY
    bl_order = 0

    def draw_header_preset(self, context):
        self.layout.menu(TAME_MT_panel_menu.bl_idname, text="", icon='THREE_DOTS')

    def draw(self, context):
        layout = self.layout
        layout.use_property_split = False
        layout.use_property_decorate = False
        props = context.scene.tame_toolkit
        enabled = _enabled_ids(context)

        if not enabled:
            box = layout.box()
            box.label(text="No sub-addons enabled", icon='INFO')
            box.operator(
                "preferences.addon_show",
                text="Open Preferences",
                icon='PREFERENCES',
            ).module = __package__
            return

        nav_box = layout.box()
        active = props.active_toolkit if props.active_toolkit in enabled else enabled[0]
        row = nav_box.row(align=True)
        row.scale_y = 1.25
        row.label(
            text=_TOOLKIT_LABELS.get(active, active),
            icon=_TOOLKIT_ICONS.get(active, 'DOT'),
        )
        tabs = row.row(align=True)
        tabs.alignment = 'RIGHT'
        tabs.prop(props, "active_toolkit", expand=True, icon_only=True)

        header_drawer = _TOOLKIT_HEADER_DRAWERS.get(active)
        if header_drawer is not None:
            header_drawer(nav_box, context)

        drawer = _TOOLKIT_DRAWERS.get(active)
        if drawer is not None:
            drawer(layout, context)


def _configure_panel(cls, location, category):
    context_name = PROPERTIES_CONTEXTS.get(location)
    for attr in ("bl_context", "bl_parent_id"):
        if attr in cls.__dict__:
            delattr(cls, attr)
    if context_name is None:
        cls.bl_space_type = 'VIEW_3D'
        cls.bl_region_type = 'UI'
        cls.bl_category = (category or "").strip() or DEFAULT_CATEGORY
    else:
        cls.bl_space_type = 'PROPERTIES'
        cls.bl_region_type = 'WINDOW'
        cls.bl_context = context_name


def _saved_location():
    try:
        from .prefs import get_prefs

        prefs = get_prefs()
        return prefs.panel_location, prefs.sidebar_category
    except Exception:
        return "SIDEBAR", DEFAULT_CATEGORY


def relocate_panels(location, category=DEFAULT_CATEGORY):
    global _CURRENT_LOCATION, _CURRENT_CATEGORY
    _CURRENT_LOCATION = location
    _CURRENT_CATEGORY = (category or "").strip() or DEFAULT_CATEGORY

    was_registered = TAME_PT_main.is_registered
    if was_registered:
        bpy.utils.unregister_class(TAME_PT_main)
    _configure_panel(TAME_PT_main, _CURRENT_LOCATION, _CURRENT_CATEGORY)
    if was_registered:
        bpy.utils.register_class(TAME_PT_main)


_base_classes = (
    TameToolkitSceneProperties,
    TAME_MT_panel_menu,
)


def register():
    global _CURRENT_LOCATION, _CURRENT_CATEGORY
    for cls in _base_classes:
        bpy.utils.register_class(cls)
    bpy.types.Scene.tame_toolkit = PointerProperty(type=TameToolkitSceneProperties)
    _CURRENT_LOCATION, _CURRENT_CATEGORY = _saved_location()
    version = _addon_version()
    TAME_PT_main.bl_label = "Tame Toolkit {}".format(version).strip()
    _configure_panel(TAME_PT_main, _CURRENT_LOCATION, _CURRENT_CATEGORY)
    bpy.utils.register_class(TAME_PT_main)


def unregister():
    _TOOLKIT_DRAWERS.clear()
    _TOOLKIT_HEADER_DRAWERS.clear()
    if TAME_PT_main.is_registered:
        bpy.utils.unregister_class(TAME_PT_main)
    if hasattr(bpy.types.Scene, "tame_toolkit"):
        del bpy.types.Scene.tame_toolkit
    for cls in reversed(_base_classes):
        bpy.utils.unregister_class(cls)
