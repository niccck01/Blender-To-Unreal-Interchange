import bpy

from . import collision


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


def _visual_meshes(objects):
    return [obj for obj in objects if obj.type == 'MESH' and not collision.is_collision_object(obj)]


def draw_panel(layout, context):
    layout.use_property_split = False
    layout.use_property_decorate = False
    props = context.scene.tame_static_mesh

    visual = _visual_meshes(context.selected_objects)

    # Collision Generator card
    if context.mode == 'EDIT_MESH':
        col_summary = "Edit Mode"
    elif context.mode == 'OBJECT' and visual:
        col_summary = "{} mesh{}".format(len(visual), "" if len(visual) == 1 else "es")
    else:
        col_summary = ""

    box, is_open = _collapsible_box(
        layout,
        props,
        "show_collision",
        "Collision Generator",
        icon='MOD_PHYSICS',
        summary=col_summary,
    )
    if is_open:
        grid = box.grid_flow(
            row_major=True, columns=2, even_columns=True, even_rows=True, align=True
        )
        grid.scale_y = 1.3
        op = grid.operator("tame_sm.generate_collision", text="Box (UBX)", icon='MESH_CUBE')
        op.prefix = "UBX_"
        op = grid.operator("tame_sm.generate_collision", text="Sphere (USP)", icon='MESH_UVSPHERE')
        op.prefix = "USP_"
        op = grid.operator("tame_sm.generate_collision", text="Capsule (UCP)", icon='MESH_CAPSULE')
        op.prefix = "UCP_"
        op = grid.operator("tame_sm.generate_collision", text="Convex (UCX)", icon='MOD_SOLIDIFY')
        op.prefix = "UCX_"

        row = box.row(align=True)
        row.prop(props, "collision_margin", text="Padding")
        if context.mode == 'OBJECT' and len(visual) > 1:
            row.prop(props, "combine_selected_collision", text="Combine", toggle=True)

        conv_row = box.row(align=True)
        conv_row.scale_y = 1.15
        conv_row.prop(props, "convert_prefix", text="")
        conv_row.operator("tame_sm.convert_to_collision", text="Convert Mesh", icon='AUTOMERGE_ON')

        util_row = box.row(align=True)
        util_row.operator("tame_sm.toggle_collisions_visibility", text="Show / Hide", icon='HIDE_OFF')
        util_row.operator("tame_sm.delete_collisions", text="Delete", icon='TRASH')

        hint = box.row()
        hint.scale_y = 0.85
        if context.mode == 'EDIT_MESH':
            hint.label(text="Fits primitive to selected geometry", icon='INFO')
        elif context.mode == 'OBJECT':
            hint.label(
                text=(
                    "Ready for {} selected mesh{}".format(
                        len(visual), "" if len(visual) == 1 else "es"
                    )
                    if visual
                    else "Select mesh object(s) to generate"
                ),
                icon='INFO',
            )
        else:
            hint.alert = True
            hint.label(text="Switch to Object or Edit Mode", icon='ERROR')

    # Socket Generator card
    active = context.active_object
    valid_parent = (
        context.mode == 'OBJECT'
        and active is not None
        and active.type == 'MESH'
        and not collision.is_collision_object(active)
    )
    loose = (
        [obj for obj in visual if obj is not active]
        if valid_parent
        else []
    )
    sock_summary = "{} ready".format(len(loose)) if valid_parent and loose else ""

    box, is_open = _collapsible_box(
        layout,
        props,
        "show_socket",
        "Socket Generator",
        icon='EMPTY_ARROWS',
        summary=sock_summary,
    )
    if is_open:
        count = len(loose)
        btn = box.row()
        btn.scale_y = 1.4
        btn_label = (
            "Generate {} Socket{}".format(count, "" if count == 1 else "s")
            if count
            else "Generate Socket(s)"
        )
        btn.operator("tame_sm.generate_sockets", text=btn_label, icon='EMPTY_ARROWS')

        box.prop(props, "socket_display_size", text="Socket Size")

        util_row = box.row(align=True)
        util_row.operator("tame_sm.toggle_sockets_visibility", text="Show / Hide", icon='HIDE_OFF')
        util_row.operator("tame_sm.delete_sockets", text="Delete", icon='TRASH')

        hint = box.row()
        hint.scale_y = 0.85
        if valid_parent and loose:
            hint.label(
                text="Parent: {} (+{} loose)".format(active.name, len(loose)),
                icon='INFO',
            )
        else:
            hint.label(text="Select loose mesh(es), then parent last", icon='INFO')


class TAME_PT_static_mesh_standalone(bpy.types.Panel):
    """Fallback panel used only when Static Mesh Toolkit is run outside Tame Toolkit."""

    bl_idname = "TAME_PT_static_mesh_standalone"
    bl_label = "Static Mesh Toolkit"
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = "Static Mesh Toolkit"

    def draw(self, context):
        draw_panel(self.layout, context)


_using_host = False


def register():
    global _using_host
    try:
        from .. import toolkit_ui

        toolkit_ui.register_toolkit_drawer("STATIC_MESH", draw_panel)
        _using_host = True
    except Exception:
        bpy.utils.register_class(TAME_PT_static_mesh_standalone)
        _using_host = False


def unregister():
    global _using_host
    if _using_host:
        try:
            from .. import toolkit_ui

            toolkit_ui.unregister_toolkit_drawer("STATIC_MESH")
        except Exception:
            pass
        _using_host = False
    elif TAME_PT_static_mesh_standalone.is_registered:
        bpy.utils.unregister_class(TAME_PT_static_mesh_standalone)
