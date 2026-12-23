import bpy
from bpy.props import BoolProperty, EnumProperty, FloatProperty, PointerProperty

COLLISION_PREFIX_ITEMS = [
    ("UBX_", "Box (UBX)", "Axis-aligned bounding box collision primitive", 'MESH_CUBE', 0),
    ("USP_", "Sphere (USP)", "Bounding sphere collision primitive", 'MESH_UVSPHERE', 1),
    ("UCP_", "Capsule (UCP)", "Bounding capsule along longest axis", 'MESH_CAPSULE', 2),
    ("UCX_", "Convex Hull (UCX)", "Convex hull wrapped around the geometry", 'MOD_SOLIDIFY', 3),
]


class TameStaticMeshProperties(bpy.types.PropertyGroup):
    show_collision: BoolProperty(
        name="Collision Generator",
        default=True,
        description="Expand or collapse the Collision Generator section",
    )
    show_socket: BoolProperty(
        name="Socket Generator",
        default=True,
        description="Expand or collapse the Socket Generator section",
    )
    collision_margin: FloatProperty(
        name="Padding",
        default=0.0,
        min=-1.0,
        max=10.0,
        soft_min=0.0,
        soft_max=0.5,
        unit='LENGTH',
        description="Expand (or shrink) generated collision primitives by this distance",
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
