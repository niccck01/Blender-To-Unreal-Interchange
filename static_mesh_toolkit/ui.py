import bpy

from . import collision


def _is_toolkit_active(context):
    try:
        from .. import toolkit_ui

        return toolkit_ui.is_toolkit_active(context, "STATIC_MESH")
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


def _visual_meshes(objects):
    return [obj for obj in objects if obj.type == 'MESH' and not collision.is_collision_object(obj)]


class _StaticMeshPanel:
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = "Tame Toolkit"
    header_icon = 'NONE'

    @classmethod
    def poll(cls, context):
        return _is_toolkit_active(context)

    def draw_header(self, context):
        self.layout.label(text="", icon=self.header_icon)


class TAME_PT_sm_collision(_StaticMeshPanel, bpy.types.Panel):
    bl_idname = "TAME_PT_sm_collision"
    bl_label = "Collision Generator"
    bl_order = 1
    header_icon = 'MOD_PHYSICS'

    def draw(self, context):
        layout = self.layout
        layout.use_property_split = False
        layout.use_property_decorate = False
        props = context.scene.tame_static_mesh

        visual = _visual_meshes(context.selected_objects)
        hint_row = layout.row()
        hint_row.scale_y = 0.8
        if context.mode == 'EDIT_MESH':
            hint_row.label(text="Edit Mode: fit to selected geometry", icon='EDITMODE_HLT')
        elif context.mode == 'OBJECT':
            if visual:
                label = "Object Mode: {} mesh{}".format(
                    len(visual), "" if len(visual) == 1 else "es"
                )
                hint_row.label(text=label, icon='MESH_DATA')
            else:
                hint_row.label(text="Select mesh object(s) to generate collision", icon='INFO')
        else:
            hint_row.label(text="Switch to Object or Edit Mode", icon='ERROR')

        grid = layout.grid_flow(
            row_major=True, columns=2, even_columns=True, even_rows=True, align=True
        )
        op = grid.operator("tame_sm.generate_collision", text="Box (UBX)", icon='MESH_CUBE')
        op.prefix = "UBX_"
        op = grid.operator("tame_sm.generate_collision", text="Sphere (USP)", icon='MESH_UVSPHERE')
        op.prefix = "USP_"
        op = grid.operator("tame_sm.generate_collision", text="Capsule (UCP)", icon='MESH_CAPSULE')
        op.prefix = "UCP_"
        op = grid.operator("tame_sm.generate_collision", text="Convex (UCX)", icon='MOD_SOLIDIFY')
        op.prefix = "UCX_"

        layout.use_property_split = True
        col = layout.column(align=True)
        col.prop(props, "collision_margin", text="Padding")
        if context.mode == 'OBJECT' and len(visual) > 1:
            col.prop(props, "combine_selected_collision", text="Combine Selected")
        layout.use_property_split = False

        layout.separator()
        layout.label(text="Convert Selected to Collision")
        row = layout.row(align=True)
        row.prop(props, "convert_prefix", text="")
        row.operator("tame_sm.convert_to_collision", text="Convert", icon='AUTOMERGE_ON')

        layout.separator()
        row = layout.row(align=True)
        row.operator("tame_sm.toggle_collisions_visibility", text="Show / Hide", icon='HIDE_OFF')
        row.operator("tame_sm.delete_collisions", text="Delete", icon='TRASH')


class TAME_PT_sm_socket(_StaticMeshPanel, bpy.types.Panel):
    bl_idname = "TAME_PT_sm_socket"
    bl_label = "Socket Generator"
    bl_order = 2
    header_icon = 'EMPTY_ARROWS'

    def draw(self, context):
        layout = self.layout
        layout.use_property_split = False
        layout.use_property_decorate = False
        props = context.scene.tame_static_mesh

        active = context.active_object
        valid_parent = (
            context.mode == 'OBJECT'
            and active is not None
            and active.type == 'MESH'
            and not collision.is_collision_object(active)
        )
        loose = (
            [obj for obj in _visual_meshes(context.selected_objects) if obj is not active]
            if valid_parent
            else []
        )

        box = layout.box()
        if valid_parent and loose:
            box.label(text="Parent: {}".format(active.name), icon='MESH_DATA')
            box.label(
                text="Loose: {} mesh{}".format(len(loose), "" if len(loose) == 1 else "es"),
                icon='EMPTY_AXIS',
            )
        else:
            col = box.column(align=True)
            col.scale_y = 0.85
            col.label(text="Select loose mesh(es), then", icon='INFO')
            col.label(text="Shift-select parent mesh last")

        btn = layout.row()
        btn.scale_y = 1.4
        count = len(loose)
        btn_label = "Generate {} Socket{}".format(count, "" if count == 1 else "s") if count else "Generate Socket(s)"
        btn.operator("tame_sm.generate_sockets", text=btn_label, icon='EMPTY_ARROWS')

        layout.use_property_split = True
        layout.prop(props, "socket_display_size", text="Socket Size")
        layout.use_property_split = False

        layout.separator()
        row = layout.row(align=True)
        row.operator("tame_sm.toggle_sockets_visibility", text="Show / Hide", icon='HIDE_OFF')
        row.operator("tame_sm.delete_sockets", text="Delete", icon='TRASH')


_PANELS = (
    TAME_PT_sm_collision,
    TAME_PT_sm_socket,
)


def register():
    _register_panels(_PANELS)


def unregister():
    _unregister_panels(_PANELS)
