"""Shared root panel, Hard Ops-style top navigation bar, and panel registry for Tame Toolkit."""

import sys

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
        0,
    ),
    (
        "STATIC_MESH",
        "Static Mesh Toolkit",
        "Collision and socket generators for Unreal static meshes",
        'MESH_CUBE',
        1,
    ),
]

_TOOLKIT_LABELS = {item[0]: item[1] for item in TOOLKIT_ITEMS}
_TOOLKIT_ICONS = {item[0]: item[3] for item in TOOLKIT_ITEMS}

_TOOLKIT_PANELS = []
_CURRENT_LOCATION = "SIDEBAR"
_CURRENT_CATEGORY = DEFAULT_CATEGORY


def _addon_version():
    module = sys.modules.get(__package__)
    info = getattr(module, "bl_info", None) or {}
    version = info.get("version") or ()
    if isinstance(version, (tuple, list)) and version:
        return "v" + ".".join(str(part) for part in version)
    if version:
        return "v{}".format(version)
    return ""


def is_toolkit_active(context, toolkit_id):
    scene = getattr(context, "scene", None)
    props = getattr(scene, "tame_toolkit", None)
    if props is None:
        return toolkit_id == "INTERCHANGE"
    return props.active_toolkit == toolkit_id


class TameToolkitSceneProperties(bpy.types.PropertyGroup):
    active_toolkit: EnumProperty(
        name="Active Toolkit",
        items=TOOLKIT_ITEMS,
        default="INTERCHANGE",
        description="Switch between Tame Toolkit modules",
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
        layout = self.layout
        version = _addon_version()
        if version:
            layout.label(text=version)
        layout.menu(TAME_MT_panel_menu.bl_idname, text="", icon='THREE_DOTS')

    def draw(self, context):
        layout = self.layout
        layout.use_property_split = False
        layout.use_property_decorate = False
        props = context.scene.tame_toolkit

        row = layout.row(align=True)
        row.scale_y = 1.35
        row.prop(props, "active_toolkit", expand=True, icon_only=True)

        active = props.active_toolkit
        title_row = layout.row(align=True)
        title_row.label(
            text=_TOOLKIT_LABELS.get(active, active),
            icon=_TOOLKIT_ICONS.get(active, 'DOT'),
        )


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
        if cls is not TAME_PT_main:
            cls.bl_parent_id = TAME_PT_main.bl_idname


def _saved_location():
    try:
        from .prefs import get_prefs

        prefs = get_prefs()
        return prefs.panel_location, prefs.sidebar_category
    except Exception:
        return "SIDEBAR", DEFAULT_CATEGORY


def register_toolkit_panels(panels):
    """Register sub-panels belonging to a toolkit module so they follow the root panel."""
    for cls in panels:
        if cls not in _TOOLKIT_PANELS:
            _TOOLKIT_PANELS.append(cls)
        _configure_panel(cls, _CURRENT_LOCATION, _CURRENT_CATEGORY)
        if not cls.is_registered:
            bpy.utils.register_class(cls)


def unregister_toolkit_panels(panels):
    """Unregister sub-panels previously registered via register_toolkit_panels."""
    for cls in reversed(list(panels)):
        if cls.is_registered:
            bpy.utils.unregister_class(cls)
        if cls in _TOOLKIT_PANELS:
            _TOOLKIT_PANELS.remove(cls)


def relocate_panels(location, category=DEFAULT_CATEGORY):
    global _CURRENT_LOCATION, _CURRENT_CATEGORY
    _CURRENT_LOCATION = location
    _CURRENT_CATEGORY = (category or "").strip() or DEFAULT_CATEGORY

    all_panels = [TAME_PT_main] + list(_TOOLKIT_PANELS)
    were_registered = [cls for cls in all_panels if cls.is_registered]
    for cls in reversed(were_registered):
        bpy.utils.unregister_class(cls)
    for cls in all_panels:
        _configure_panel(cls, _CURRENT_LOCATION, _CURRENT_CATEGORY)
    for cls in were_registered:
        bpy.utils.register_class(cls)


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
    _configure_panel(TAME_PT_main, _CURRENT_LOCATION, _CURRENT_CATEGORY)
    bpy.utils.register_class(TAME_PT_main)


def unregister():
    for cls in reversed(list(_TOOLKIT_PANELS)):
        if cls.is_registered:
            bpy.utils.unregister_class(cls)
    _TOOLKIT_PANELS.clear()
    if TAME_PT_main.is_registered:
        bpy.utils.unregister_class(TAME_PT_main)
    if hasattr(bpy.types.Scene, "tame_toolkit"):
        del bpy.types.Scene.tame_toolkit
    for cls in reversed(_base_classes):
        bpy.utils.unregister_class(cls)
