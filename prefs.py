import types

import bpy
from bpy.props import (
    BoolProperty,
    EnumProperty,
    FloatProperty,
    IntProperty,
    StringProperty,
)

_AXIS_ITEMS = [(value, value, "") for value in ("X", "Y", "Z", "-X", "-Y", "-Z")]

_SMOOTH_ITEMS = [
    ("OFF", "Normals Only", "Export only normals (recommended for Unreal)"),
    ("FACE", "Face", "Write face smoothing"),
    ("EDGE", "Edge", "Write edge smoothing"),
    ("SMOOTH_GROUP", "Smoothing Groups", "Write face smoothing groups"),
]

PANEL_LOCATION_ITEMS = [
    ("SIDEBAR", "3D Viewport Sidebar (N Panel)", "Show Tame Toolkit as a tab in the 3D Viewport sidebar"),
    ("PROPERTIES_SCENE", "Properties Editor > Scene", "Show Tame Toolkit in the Scene tab of the Properties editor"),
    ("PROPERTIES_OUTPUT", "Properties Editor > Output", "Show Tame Toolkit in the Output tab of the Properties editor"),
    ("PROPERTIES_OBJECT", "Properties Editor > Object", "Show Tame Toolkit in the Object tab of the Properties editor (needs an active object)"),
    ("PROPERTIES_TOOL", "Properties Editor > Tool", "Show Tame Toolkit in the Tool tab of the Properties editor"),
]


def _on_panel_location(self, context):
    from . import toolkit_ui

    toolkit_ui.relocate_panels(self.panel_location, self.sidebar_category)


def _on_subaddons_changed(self, context):
    from . import sync_subaddons

    sync_subaddons(context)


def get_prefs(context=None):
    context = context or bpy.context
    preferences = getattr(context, "preferences", None)
    addons = getattr(preferences, "addons", None)
    addon = addons.get(__package__) if addons is not None else None
    if addon is not None:
        return addon.preferences
    return _default_preferences()


def _default_preferences():
    values = {}
    for prop in TameToolkitPreferences.bl_rna.properties:
        if prop.identifier == "rna_type":
            continue
        values[prop.identifier] = getattr(prop, "default", None)
    return types.SimpleNamespace(**values)


class TameToolkitPreferences(bpy.types.AddonPreferences):
    bl_idname = __package__

    panel_location: EnumProperty(
        name="Panel Location",
        items=PANEL_LOCATION_ITEMS,
        default="SIDEBAR",
        description="Where the Tame Toolkit panels are shown",
        update=_on_panel_location,
    )
    sidebar_category: StringProperty(
        name="Sidebar Tab Name",
        default="Tame Toolkit",
        description="Name of the 3D Viewport sidebar tab (when shown in the sidebar)",
        update=_on_panel_location,
    )

    enable_interchange: BoolProperty(
        name="Unreal Interchange",
        default=True,
        description="Enable the Unreal Engine Interchange exporter module",
        update=_on_subaddons_changed,
    )
    enable_static_mesh_toolkit: BoolProperty(
        name="Static Mesh Toolkit",
        default=True,
        description="Enable the Unreal Collision & Socket Generator module",
        update=_on_subaddons_changed,
    )

    export_scale: FloatProperty(
        name="Export Scale",
        default=1.0,
        min=0.001,
        max=1000.0,
        soft_min=0.01,
        soft_max=100.0,
        description="Scale applied by the FBX exporter (1.0 matches Unreal's centimetre units)",
    )
    axis_forward: EnumProperty(name="Forward Axis", items=_AXIS_ITEMS, default="X")
    axis_up: EnumProperty(name="Up Axis", items=_AXIS_ITEMS, default="Z")
    smoothing: EnumProperty(name="Smoothing", items=_SMOOTH_ITEMS, default="FACE")
    triangulate: BoolProperty(name="Triangulate Faces", default=False)
    generate_tangents: BoolProperty(name="Generate Tangents", default=False)

    save_asset: BoolProperty(
        name="Save Imported Asset",
        default=True,
        description="Save the imported asset after the import finishes",
    )
    import_pipeline: StringProperty(
        name="Interchange Pipeline",
        default="",
        description="Unreal Interchange pipeline asset used for imports (empty uses the engine default)",
    )

    multicast_group: StringProperty(name="Multicast Group", default="239.0.0.1")
    multicast_port: IntProperty(name="Multicast Port", default=6766, min=1, max=65535)
    multicast_bind_ip: StringProperty(
        name="Multicast Bind Address",
        default="127.0.0.1",
        description="Adapter Unreal binds its discovery socket to (same machine by default)",
    )
    command_ip: StringProperty(
        name="Command Address",
        default="127.0.0.1",
        description="Address Unreal uses to reach Blender's command server",
    )

    discover_timeout: FloatProperty(name="Discovery Timeout", default=1.5, min=0.2, max=10.0, unit='TIME')
    command_timeout: FloatProperty(name="Command Timeout", default=30.0, min=1.0, max=600.0, unit='TIME')
    import_timeout: FloatProperty(name="Import Timeout", default=180.0, min=5.0, max=3600.0, unit='TIME')
    poll_interval: FloatProperty(name="Status Poll Interval", default=0.25, min=0.05, max=5.0, unit='TIME')

    def draw(self, context):
        layout = self.layout

        box = layout.box()
        box.label(text="Interface")
        box.prop(self, "panel_location")
        row = box.row()
        row.enabled = self.panel_location == "SIDEBAR"
        row.prop(self, "sidebar_category")

        box = layout.box()
        box.label(text="Sub-Addons")
        box.prop(self, "enable_interchange")
        box.prop(self, "enable_static_mesh_toolkit")

        if self.enable_interchange:
            box = layout.box()
            box.label(text="Unreal Interchange — FBX Export")
            box.prop(self, "export_scale")
            box.prop(self, "axis_forward")
            box.prop(self, "axis_up")
            box.prop(self, "smoothing")
            box.prop(self, "triangulate")
            box.prop(self, "generate_tangents")
            box.prop(self, "save_asset")

            box = layout.box()
            box.label(text="Unreal Interchange — Import")
            box.prop(self, "import_pipeline")

            box = layout.box()
            box.label(text="Unreal Interchange — Remote Execution Connection")
            box.prop(self, "multicast_group")
            box.prop(self, "multicast_port")
            box.prop(self, "multicast_bind_ip")
            box.prop(self, "command_ip")
            box.prop(self, "discover_timeout")
            box.prop(self, "command_timeout")
            box.prop(self, "import_timeout")
            box.prop(self, "poll_interval")


_classes = (TameToolkitPreferences,)


def register():
    for cls in _classes:
        bpy.utils.register_class(cls)


def unregister():
    for cls in reversed(_classes):
        bpy.utils.unregister_class(cls)
