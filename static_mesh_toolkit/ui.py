import bpy

from . import collision, materials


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


_SCOPE_MAT_NAMES = set()


class TAME_UL_mesh_materials(bpy.types.UIList):
    """Materials assigned across the current scope (Selected meshes or Collection)."""

    bl_idname = "TAME_UL_mesh_materials"

    def draw_item(self, context, layout, data, item, icon, active_data, active_propname, index):
        row = layout.row(align=True)
        swatch = row.row(align=True)
        swatch.scale_x = 0.35
        swatch.prop(item, "diffuse_color", text="")
        row.prop(item, "name", text="", emboss=False)

    def filter_items(self, context, data, propname):
        items = getattr(data, propname)
        props = context.scene.tame_static_mesh
        scope_meshes = materials.get_target_meshes(
            context, props.material_scope, props.material_collection
        )
        scope_names = {mat.name for mat in materials.get_scope_materials(scope_meshes)}
        visible = self.bitflag_filter_item
        flags = [visible if item.name in scope_names else 0 for item in items]
        if self.filter_name:
            by_name = bpy.types.UI_UL_list.filter_items_by_name(
                self.filter_name, visible, items, "name", reverse=False
            )
            flags = [a & b for a, b in zip(flags, by_name)]
        order = []
        if self.use_filter_sort_alpha:
            order = bpy.types.UI_UL_list.sort_items_by_name(items, "name")
        return flags, order


class TAME_UL_materials(bpy.types.UIList):
    """Searchable project material list with live color swatches and scope-usage indicator."""

    bl_idname = "TAME_UL_materials"

    def draw_item(self, context, layout, data, item, icon, active_data, active_propname, index):
        row = layout.row(align=True)
        swatch = row.row(align=True)
        swatch.scale_x = 0.35
        swatch.prop(item, "diffuse_color", text="")
        row.prop(item, "name", text="", emboss=False)

        if item.name in _SCOPE_MAT_NAMES:
            sub = row.row(align=True)
            sub.alignment = 'RIGHT'
            sub.label(text="", icon='CHECKMARK')

    def filter_items(self, context, data, propname):
        items = getattr(data, propname)
        visible = self.bitflag_filter_item
        flags = [visible] * len(items)
        if self.filter_name:
            flags = bpy.types.UI_UL_list.filter_items_by_name(
                self.filter_name, visible, items, "name", reverse=False
            )
        order = []
        if self.use_filter_sort_alpha:
            order = bpy.types.UI_UL_list.sort_items_by_name(items, "name")
        return flags, order


def _visual_meshes(objects):
    return [obj for obj in objects if obj.type == 'MESH' and not collision.is_collision_object(obj)]


def draw_panel(layout, context):
    layout.use_property_split = False
    layout.use_property_decorate = False
    props = context.scene.tame_static_mesh

    visual = _visual_meshes(context.selected_objects)

    # Materials card (first)
    scope_meshes = materials.get_target_meshes(
        context, props.material_scope, props.material_collection
    )
    scope_mats = materials.get_scope_materials(scope_meshes)
    mat_summary = "{} mat{}".format(len(scope_mats), "" if len(scope_mats) == 1 else "s") if scope_meshes else ""
    box, is_open = _collapsible_box(
        layout,
        props,
        "show_materials",
        "Materials",
        icon='MATERIAL',
        summary=mat_summary,
    )
    if is_open:
        _SCOPE_MAT_NAMES.clear()
        _SCOPE_MAT_NAMES.update(mat.name for mat in scope_mats)

        # Scope selector (applies to both Mesh Materials and Project Materials actions)
        scope_row = box.row(align=True)
        scope_row.prop(props, "material_scope", expand=True)
        if props.material_scope == "COLLECTION":
            box.prop(props, "material_collection", text="")

        # 1a. List 1: Materials assigned across current scope
        box.label(text="Mesh Materials ({})".format(len(scope_mats)), icon='MESH_DATA')
        mesh_row = box.row(align=True)
        mesh_row.template_list(
            "TAME_UL_mesh_materials",
            "",
            bpy.data,
            "materials",
            props,
            "scope_material_index",
            rows=3,
        )
        side = mesh_row.column(align=True)
        side.operator("tame_sm.remove_active_slot", text="", icon='REMOVE')

        # 1b. List 2: All materials in blend file
        box.label(text="Project Materials ({})".format(len(bpy.data.materials)), icon='MATERIAL')
        box.template_list(
            "TAME_UL_materials",
            "",
            bpy.data,
            "materials",
            props,
            "material_index",
            rows=4,
        )

        act_row = box.row(align=True)
        act_row.scale_y = 1.25
        act_row.operator("tame_sm.assign_material", text="Assign", icon='CHECKMARK')
        act_row.operator("tame_sm.remove_material", text="Remove", icon='REMOVE')
        act_row.operator("tame_sm.new_material", text="New", icon='ADD')

        # 2. Naming & Cleanup (collapsible sub-section, closed by default)
        sub_box, sub_open = _collapsible_box(
            box,
            props,
            "show_material_naming",
            "Naming & Cleanup",
            icon='GREASEPENCIL',
        )
        if sub_open:
            ren_row = sub_box.row(align=True)
            ren_row.prop(props, "rename_material_name", text="")
            ren_row.operator("tame_sm.rename_material", text="Rename", icon='GREASEPENCIL')

            pref_row = sub_box.row(align=True)
            pref_row.prop(props, "auto_mi_prefix", text="MI_ Prefix", toggle=True)
            pref_row.operator("tame_sm.prefix_all_materials", text="Prefix All (MI_)", icon='SORTALPHA')

            util_row = sub_box.row(align=True)
            util_row.operator("tame_sm.clear_materials", text="Clear All", icon='TRASH')
            util_row.operator("tame_sm.clean_unused_materials", text="Clean Unused", icon='BRUSH_DATA')

        # 3. Debug View bar (independent scope)
        debug_active = materials.is_debug_active()
        dbg_box = box.box()
        dbg_scope = dbg_box.row(align=True)
        dbg_scope.prop(props, "debug_material_scope", expand=True)
        if props.debug_material_scope == "COLLECTION":
            dbg_box.prop(props, "debug_material_collection", text="")
        dbg_row = dbg_box.row(align=True)
        dbg_row.scale_y = 1.25
        dbg_row.operator(
            "tame_sm.toggle_material_debug",
            text="Exit Debug View" if debug_active else "Material Debug View",
            icon='SHADING_SOLID',
            depress=debug_active,
        )
        if debug_active:
            dbg_row.operator("tame_sm.shuffle_material_debug", text="", icon='FILE_REFRESH')

        hint = box.row()
        hint.scale_y = 0.85
        if debug_active:
            hint.label(text="Debug view active (Solid > Material)", icon='INFO')
        elif props.material_scope == "COLLECTION" and props.material_collection is None:
            hint.label(text="Pick a collection to target", icon='INFO')
        elif props.debug_material_scope == "COLLECTION" and props.debug_material_collection is None:
            hint.label(text="Pick a collection for Debug View", icon='INFO')
        elif context.mode == 'EDIT_MESH':
            hint.label(text="Edit Mode: Assign faces / Remove slot", icon='EDITMODE_HLT')
        elif scope_meshes:
            hint.label(
                text="{} mesh{}, {} material{}".format(
                    len(scope_meshes),
                    "" if len(scope_meshes) == 1 else "es",
                    len(scope_mats),
                    "" if len(scope_mats) == 1 else "s",
                ),
                icon='INFO',
            )
        else:
            hint.label(text="Select mesh object(s) to edit materials", icon='INFO')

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
        mode_row = box.row(align=True)
        mode_row.prop(props, "collision_mode", expand=True)

        align_row = box.row(align=True)
        align_row.prop(props, "collision_align", expand=True)

        if props.collision_align == "LOCAL":
            axes_row = box.row(align=True)
            axes_row.label(text="Axes:")
            axes_row.prop(props, "collision_align_x", text="X", toggle=True)
            axes_row.prop(props, "collision_align_y", text="Y", toggle=True)
            axes_row.prop(props, "collision_align_z", text="Z", toggle=True)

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

        opt_row = box.row(align=True)
        opt_row.prop(props, "collision_margin", text="Padding (cm)")
        opt_row.prop(props, "select_generated_collision", text="Select New", toggle=True)

        conv_row = box.row(align=True)
        conv_row.scale_y = 1.15
        conv_row.prop(props, "convert_prefix", text="")
        conv_row.operator("tame_sm.convert_to_collision", text="Convert Mesh", icon='AUTOMERGE_ON')

        util_row = box.row(align=True)
        util_row.operator("tame_sm.select_collisions", text="Select", icon='RESTRICT_SELECT_OFF')
        util_row.operator("tame_sm.toggle_collisions_visibility", text="Show / Hide", icon='HIDE_OFF')
        util_row.operator("tame_sm.delete_collisions", text="Delete", icon='TRASH')

        hint = box.row()
        hint.scale_y = 0.85
        align_label = "mesh-aligned" if props.collision_align == "LOCAL" else "world-aligned"
        if context.mode == 'EDIT_MESH':
            hint.label(
                text=(
                    "Combined ({}) across selected geometry".format(align_label)
                    if props.collision_mode == "COMBINED"
                    else "Fits primitive to selected geometry per mesh"
                ),
                icon='INFO',
            )
        elif context.mode == 'OBJECT':
            if not visual:
                hint.label(text="Select mesh object(s) to generate", icon='INFO')
            elif props.collision_mode == "COMBINED":
                hint.label(
                    text="1 {} collision for {} mesh{}".format(
                        align_label, len(visual), "" if len(visual) == 1 else "es"
                    ),
                    icon='INFO',
                )
            else:
                hint.label(
                    text="Ready ({}) for {} mesh{}".format(
                        align_label, len(visual), "" if len(visual) == 1 else "es"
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


_OTHER_CLASSES = (TAME_UL_mesh_materials, TAME_UL_materials)
_using_host = False


def register():
    global _using_host
    for cls in _OTHER_CLASSES:
        bpy.utils.register_class(cls)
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
    for cls in reversed(_OTHER_CLASSES):
        bpy.utils.unregister_class(cls)
