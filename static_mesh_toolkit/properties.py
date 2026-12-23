import bpy
from bpy.props import (
    BoolProperty,
    EnumProperty,
    FloatProperty,
    IntProperty,
    PointerProperty,
    StringProperty,
)

COLLISION_PREFIX_ITEMS = [
    ("UBX_", "Box (UBX)", "Axis-aligned bounding box collision primitive", 'MESH_CUBE', 0),
    ("USP_", "Sphere (USP)", "Bounding sphere collision primitive", 'MESH_UVSPHERE', 1),
    ("UCP_", "Capsule (UCP)", "Bounding capsule along longest axis", 'MESH_CAPSULE', 2),
    ("UCX_", "Convex Hull (UCX)", "Convex hull wrapped around the geometry", 'MOD_SOLIDIFY', 3),
]

COLLISION_MODE_ITEMS = [
    ("PER_MESH", "Per Mesh", "Generate one collision primitive per selected mesh"),
    ("COMBINED", "Combined", "Generate one collision covering all selected meshes"),
]

COLLISION_ALIGN_ITEMS = [
    ("LOCAL", "Local (Mesh)", "Align collision axes to the active/target mesh's local space"),
    ("WORLD", "World", "Align collision axes to World X/Y/Z"),
]

MATERIAL_SCOPE_ITEMS = [
    ("SELECTED", "Selected", "Operate on selected mesh object(s)", 'RESTRICT_SELECT_OFF', 0),
    ("COLLECTION", "Collection", "Operate on all visual meshes in the chosen collection", 'OUTLINER_COLLECTION', 1),
]


class TameStaticMeshProperties(bpy.types.PropertyGroup):
    show_materials: BoolProperty(
        name="Materials",
        default=True,
        description="Expand or collapse the Materials section",
    )
    show_material_naming: BoolProperty(
        name="Naming & Cleanup",
        default=False,
        description="Expand or collapse material renaming, MI_ prefix, and cleanup tools",
    )
    scope_material_index: IntProperty(
        name="Active Mesh Material",
        default=0,
        min=0,
        description="Selected material in the assigned Mesh Materials list",
    )
    material_index: IntProperty(
        name="Active Material",
        default=0,
        min=0,
        description="Selected material in the project material list",
    )
    material_scope: EnumProperty(
        name="Scope",
        items=MATERIAL_SCOPE_ITEMS,
        default="SELECTED",
        description="Choose whether material actions affect selected meshes or a collection",
    )
    material_collection: PointerProperty(
        name="Collection",
        type=bpy.types.Collection,
        description="Collection to target when Scope is set to Collection",
    )
    debug_material_scope: EnumProperty(
        name="Debug Scope",
        items=MATERIAL_SCOPE_ITEMS,
        default="SELECTED",
        description="Choose whether Material Debug View targets selected meshes or a collection",
    )
    debug_material_collection: PointerProperty(
        name="Debug Collection",
        type=bpy.types.Collection,
        description="Collection to color-code in Material Debug View",
    )
    target_material: PointerProperty(
        name="Material",
        type=bpy.types.Material,
        description="Material to assign, remove, or rename",
    )
    auto_mi_prefix: BoolProperty(
        name="MI_ Prefix",
        default=True,
        description="Automatically prefix created and renamed materials with MI_",
    )
    rename_material_name: StringProperty(
        name="New Name",
        default="",
        description="Name for creating or renaming the target material",
    )

    show_collision: BoolProperty(
        name="Collision Generator",
        default=True,
        description="Expand or collapse the Collision Generator section",
    )
    collision_mode: EnumProperty(
        name="Mode",
        items=COLLISION_MODE_ITEMS,
        default="PER_MESH",
        description="Generate a collision per selected mesh or one combined collision",
    )
    collision_align: EnumProperty(
        name="Align",
        items=COLLISION_ALIGN_ITEMS,
        default="LOCAL",
        description="Align generated collision axes to the mesh's local space or World X/Y/Z",
    )
    collision_align_x: BoolProperty(
        name="X",
        default=True,
        description="Allow collision to rotate around the X axis (roll) to match the mesh",
    )
    collision_align_y: BoolProperty(
        name="Y",
        default=True,
        description="Allow collision to rotate around the Y axis (pitch) to match the mesh",
    )
    collision_align_z: BoolProperty(
        name="Z",
        default=True,
        description="Allow collision to rotate around the Z axis (yaw) to match the mesh",
    )
    select_generated_collision: BoolProperty(
        name="Select New",
        default=True,
        description="Automatically select newly generated collision mesh(es) in Object Mode",
    )
    show_socket: BoolProperty(
        name="Socket Generator",
        default=True,
        description="Expand or collapse the Socket Generator section",
    )
    collision_margin: FloatProperty(
        name="Padding (cm)",
        default=0.0,
        min=-100.0,
        max=1000.0,
        soft_min=0.0,
        soft_max=50.0,
        precision=1,
        step=50,
        unit='NONE',
        description="Expand (or shrink) generated collision primitives by this distance in centimetres",
    )
    combine_selected_collision: BoolProperty(
        name="Combine Selected",
        default=False,
        description="Generate one shared collision primitive around all selected meshes (parented to active)",
    )
    convert_prefix: EnumProperty(
        name="Type",
        items=COLLISION_PREFIX_ITEMS,
        default="UCX_",
        description="Unreal collision prefix to assign when converting selected meshes",
    )
    socket_display_size: FloatProperty(
        name="Socket Size",
        default=0.25,
        min=0.01,
        max=10.0,
        unit='LENGTH',
        description="Viewport display size for newly created SOCKET_ Empties",
    )


_classes = (TameStaticMeshProperties,)


def register():
    for cls in _classes:
        bpy.utils.register_class(cls)
    bpy.types.Scene.tame_static_mesh = PointerProperty(type=TameStaticMeshProperties)


def unregister():
    if hasattr(bpy.types.Scene, "tame_static_mesh"):
        del bpy.types.Scene.tame_static_mesh
    for cls in reversed(_classes):
        bpy.utils.unregister_class(cls)
