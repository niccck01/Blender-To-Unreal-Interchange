import bpy
from bpy.props import EnumProperty

from . import collision, materials, socket
from .properties import COLLISION_PREFIX_ITEMS


def _visual_meshes(objects):
    return [obj for obj in objects if obj.type == 'MESH' and not collision.is_collision_object(obj)]


def _resolve_visual_targets(objects):
    """Return visual meshes, resolving any selected collision mesh to its visual parent."""
    found = []
    seen = set()
    for obj in objects:
        target = None
        if obj.type == 'MESH' and not collision.is_collision_object(obj):
            target = obj
        elif collision.is_collision_object(obj) and obj.parent is not None:
            parent = obj.parent
            if parent.type == 'MESH' and not collision.is_collision_object(parent):
                target = parent
        if target is not None and target not in seen:
            seen.add(target)
            found.append(target)
    return found


def _select_objects(context, objects):
    bpy.ops.object.select_all(action='DESELECT')
    for obj in objects:
        try:
            obj.hide_set(False)
        except Exception:
            pass
        obj.select_set(True)
    if objects:
        context.view_layer.objects.active = objects[-1]


def _all_collisions(context):
    return [obj for obj in context.view_layer.objects if collision.is_collision_object(obj)]


def _all_sockets(context):
    return [obj for obj in context.view_layer.objects if socket.is_socket_object(obj)]


def _target_collisions(context):
    selected = list(context.selected_objects)
    found = []
    seen = set()
    visual = _visual_meshes(selected)
    if visual:
        for mesh in visual:
            for col in collision.get_object_collisions(mesh):
                if col not in seen:
                    seen.add(col)
                    found.append(col)
    for obj in selected:
        if collision.is_collision_object(obj) and obj not in seen:
            seen.add(obj)
            found.append(obj)
    return found


def _target_sockets(context):
    selected = list(context.selected_objects)
    found = []
    seen = set()
    visual = _visual_meshes(selected)
    if visual:
        for mesh in visual:
            for sock in socket.get_object_sockets(mesh):
                if sock not in seen:
                    seen.add(sock)
                    found.append(sock)
    for obj in selected:
        if socket.is_socket_object(obj) and obj not in seen:
            seen.add(obj)
            found.append(obj)
    return found


class TAME_OT_generate_collision(bpy.types.Operator):
    bl_idname = "tame_sm.generate_collision"
    bl_label = "Generate Collision"
    bl_description = "Generate an Unreal Engine collision primitive fitted to the active selection"
    bl_options = {'REGISTER', 'UNDO'}

    prefix: EnumProperty(
        name="Primitive",
        items=COLLISION_PREFIX_ITEMS,
        default="UBX_",
    )

    @classmethod
    def poll(cls, context):
        if context.mode == 'EDIT_MESH':
            return context.active_object is not None and context.active_object.type == 'MESH'
        if context.mode == 'OBJECT':
            return bool(_resolve_visual_targets(context.selected_objects))
        return False

    def execute(self, context):
        props = context.scene.tame_static_mesh
        scale_len = context.scene.unit_settings.scale_length or 1.0
        margin = (props.collision_margin * 0.01) / scale_len
        world_align = props.collision_align == "WORLD"
        align_axes = (
            props.collision_align_x,
            props.collision_align_y,
            props.collision_align_z,
        )
        try:
            if context.mode == 'EDIT_MESH':
                in_mode = getattr(context, "objects_in_mode", None) or [context.active_object]
                edit_meshes = _visual_meshes(in_mode)
                if not edit_meshes and context.active_object is not None:
                    edit_meshes = [context.active_object]
                active = (
                    context.active_object
                    if context.active_object in edit_meshes
                    else edit_meshes[0]
                )
                if props.collision_mode == "COMBINED":
                    col = collision.generate_combined_collision_from_edit_selection(
                        context,
                        edit_meshes,
                        active,
                        self.prefix,
                        margin=margin,
                        world_align=world_align,
                        align_axes=align_axes,
                    )
                    self.report({'INFO'}, "Created combined collision {}".format(col.name))
                    return {'FINISHED'}

                created = []
                for obj in edit_meshes:
                    if collision.extract_edit_selected_local_vertices(obj):
                        created.append(
                            collision.generate_collision_from_edit_selection(
                                context,
                                obj,
                                self.prefix,
                                margin=margin,
                                world_align=world_align,
                                align_axes=align_axes,
                            )
                        )
                if not created:
                    raise ValueError("Select at least one vertex, edge, or face in Edit Mode")
                self.report({'INFO'}, "Created {} collision mesh(es)".format(len(created)))
                return {'FINISHED'}

            targets = _resolve_visual_targets(context.selected_objects)
            if props.collision_mode == "COMBINED":
                active = context.active_object if context.active_object in targets else targets[0]
                col = collision.generate_combined_collision(
                    context,
                    targets,
                    active,
                    self.prefix,
                    margin=margin,
                    world_align=world_align,
                    align_axes=align_axes,
                )
                if props.select_generated_collision:
                    _select_objects(context, [col])
                self.report({'INFO'}, "Created combined collision {}".format(col.name))
                return {'FINISHED'}

            created = []
            for target in targets:
                created.append(
                    collision.generate_collision_for_object(
                        context,
                        target,
                        self.prefix,
                        margin=margin,
                        world_align=world_align,
                        align_axes=align_axes,
                    )
                )
            if props.select_generated_collision and created:
                _select_objects(context, created)
            self.report({'INFO'}, "Created {} collision mesh(es)".format(len(created)))
            return {'FINISHED'}
        except Exception as exc:
            self.report({'ERROR'}, str(exc))
            return {'CANCELLED'}


class TAME_OT_convert_to_collision(bpy.types.Operator):
    bl_idname = "tame_sm.convert_to_collision"
    bl_label = "Convert to Collision"
    bl_description = "Convert selected mesh(es) into Unreal collision meshes parented to the active mesh"
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        if context.mode != 'OBJECT':
            return False
        active = context.active_object
        if active is None or active.type != 'MESH' or collision.is_collision_object(active):
            return False
        others = [
            obj
            for obj in context.selected_objects
            if obj is not active and obj.type == 'MESH'
        ]
        return bool(others)

    def execute(self, context):
        props = context.scene.tame_static_mesh
        active = context.active_object
        others = [
            obj
            for obj in context.selected_objects
            if obj is not active and obj.type == 'MESH'
        ]
        try:
            converted = collision.convert_meshes_to_collision(
                context, active, others, props.convert_prefix
            )
            self.report(
                {'INFO'},
                "Converted {} mesh(es) to {} collision".format(
                    len(converted), props.convert_prefix
                ),
            )
            return {'FINISHED'}
        except Exception as exc:
            self.report({'ERROR'}, str(exc))
            return {'CANCELLED'}


class TAME_OT_select_collisions(bpy.types.Operator):
    bl_idname = "tame_sm.select_collisions"
    bl_label = "Select Collisions"
    bl_description = "Select all collision meshes belonging to the selected mesh(es)"
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        return context.mode == 'OBJECT' and bool(_target_collisions(context))

    def execute(self, context):
        targets = _target_collisions(context)
        _select_objects(context, targets)
        self.report({'INFO'}, "Selected {} collision mesh(es)".format(len(targets)))
        return {'FINISHED'}


class TAME_OT_toggle_collisions_visibility(bpy.types.Operator):
    bl_idname = "tame_sm.toggle_collisions_visibility"
    bl_label = "Show/Hide Collisions"
    bl_description = "Toggle viewport visibility for collision meshes (selected meshes' colliders, or all if none selected)"

    def execute(self, context):
        targets = _target_collisions(context) or _all_collisions(context)
        if not targets:
            self.report({'INFO'}, "No collision meshes found")
            return {'CANCELLED'}
        hide_next = any(not obj.hide_get() for obj in targets)
        for obj in targets:
            obj.hide_set(hide_next)
        state = "Hidden" if hide_next else "Shown"
        self.report({'INFO'}, "{} {} collision mesh(es)".format(state, len(targets)))
        return {'FINISHED'}


class TAME_OT_delete_collisions(bpy.types.Operator):
    bl_idname = "tame_sm.delete_collisions"
    bl_label = "Delete Collisions"
    bl_description = "Delete collision meshes belonging to the selected object(s) or selected collision meshes"
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        return bool(_target_collisions(context))

    def execute(self, context):
        targets = _target_collisions(context)
        count = 0
        for obj in targets:
            data = obj.data
            bpy.data.objects.remove(obj, do_unlink=True)
            if data is not None and data.users == 0:
                try:
                    bpy.data.meshes.remove(data)
                except Exception:
                    pass
            count += 1
        self.report({'INFO'}, "Deleted {} collision mesh(es)".format(count))
        return {'FINISHED'}


class TAME_OT_generate_sockets(bpy.types.Operator):
    bl_idname = "tame_sm.generate_sockets"
    bl_label = "Generate Socket(s)"
    bl_description = "Create SOCKET_ Empties on the active parent mesh at each other selected mesh's origin & rotation"
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        if context.mode != 'OBJECT':
            return False
        active = context.active_object
        if active is None or active.type != 'MESH' or collision.is_collision_object(active):
            return False
        loose = [
            obj
            for obj in context.selected_objects
            if obj is not active and obj.type == 'MESH' and not collision.is_collision_object(obj)
        ]
        return bool(loose)

    def execute(self, context):
        props = context.scene.tame_static_mesh
        parent_mesh = context.active_object
        loose_meshes = [
            obj
            for obj in context.selected_objects
            if obj is not parent_mesh and obj.type == 'MESH' and not collision.is_collision_object(obj)
        ]
        try:
            created = socket.generate_sockets_from_selection(
                context,
                parent_mesh,
                loose_meshes,
                display_size=props.socket_display_size,
            )
            self.report(
                {'INFO'},
                "Created {} socket(s) on '{}'".format(len(created), parent_mesh.name),
            )
            return {'FINISHED'}
        except Exception as exc:
            self.report({'ERROR'}, str(exc))
            return {'CANCELLED'}


class TAME_OT_toggle_sockets_visibility(bpy.types.Operator):
    bl_idname = "tame_sm.toggle_sockets_visibility"
    bl_label = "Show/Hide Sockets"
    bl_description = "Toggle viewport visibility for SOCKET_ Empties (selected meshes' sockets, or all if none selected)"

    def execute(self, context):
        targets = _target_sockets(context) or _all_sockets(context)
        if not targets:
            self.report({'INFO'}, "No SOCKET_ empties found")
            return {'CANCELLED'}
        hide_next = any(not obj.hide_get() for obj in targets)
        for obj in targets:
            obj.hide_set(hide_next)
        state = "Hidden" if hide_next else "Shown"
        self.report({'INFO'}, "{} {} socket(s)".format(state, len(targets)))
        return {'FINISHED'}


class TAME_OT_delete_sockets(bpy.types.Operator):
    bl_idname = "tame_sm.delete_sockets"
    bl_label = "Delete Sockets"
    bl_description = "Delete SOCKET_ Empties parented to selected mesh(es) or selected socket empties"
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        return bool(_target_sockets(context))

    def execute(self, context):
        targets = _target_sockets(context)
        count = 0
        for obj in targets:
            bpy.data.objects.remove(obj, do_unlink=True)
            count += 1
        self.report({'INFO'}, "Deleted {} socket(s)".format(count))
        return {'FINISHED'}


class TAME_OT_new_material(bpy.types.Operator):
    bl_idname = "tame_sm.new_material"
    bl_label = "New Material"
    bl_description = "Create a new material (respecting the MI_ Prefix toggle) and select it"
    bl_options = {'REGISTER', 'UNDO'}

    def execute(self, context):
        props = context.scene.tame_static_mesh
        base_name = props.rename_material_name.strip() or "Material"
        mat = materials.create_material(base_name, add_mi_prefix=props.auto_mi_prefix)
        props.target_material = mat
        idx = bpy.data.materials.find(mat.name)
        if idx >= 0:
            props.material_index = idx
        self.report({'INFO'}, "Created material '{}'".format(mat.name))
        return {'FINISHED'}


class TAME_OT_assign_material(bpy.types.Operator):
    bl_idname = "tame_sm.assign_material"
    bl_label = "Assign Material"
    bl_description = "Object Mode: replace material on target meshes. Edit Mode: assign to selected faces"
    bl_options = {'REGISTER', 'UNDO'}

    def execute(self, context):
        props = context.scene.tame_static_mesh
        mat = materials.resolve_target_material(context, props)
        if mat is None:
            self.report({'ERROR'}, "Choose or create a material first")
            return {'CANCELLED'}
        meshes = materials.get_target_meshes(
            context, props.material_scope, props.material_collection
        )
        try:
            count = materials.assign_material(context, meshes, mat)
            if context.mode == 'EDIT_MESH':
                self.report({'INFO'}, "Assigned '{}' to {} face(s)".format(mat.name, count))
            else:
                self.report({'INFO'}, "Assigned '{}' to {} mesh(es)".format(mat.name, count))
            return {'FINISHED'}
        except Exception as exc:
            self.report({'ERROR'}, str(exc))
            return {'CANCELLED'}


class TAME_OT_remove_material(bpy.types.Operator):
    bl_idname = "tame_sm.remove_material"
    bl_label = "Remove Material"
    bl_description = "Remove the selected material from target meshes (works in Object & Edit Mode)"
    bl_options = {'REGISTER', 'UNDO'}

    def execute(self, context):
        props = context.scene.tame_static_mesh
        mat = materials.resolve_target_material(context, props)
        meshes = materials.get_target_meshes(
            context, props.material_scope, props.material_collection
        )
        try:
            removed = materials.remove_material(context, meshes, mat)
            self.report(
                {'INFO'},
                "Removed {} slot(s) of '{}'".format(removed, mat.name),
            )
            return {'FINISHED'}
        except Exception as exc:
            self.report({'ERROR'}, str(exc))
            return {'CANCELLED'}


class TAME_OT_clear_materials(bpy.types.Operator):
    bl_idname = "tame_sm.clear_materials"
    bl_label = "Clear All Materials"
    bl_description = "Clear all material slots from target meshes"
    bl_options = {'REGISTER', 'UNDO'}

    def execute(self, context):
        props = context.scene.tame_static_mesh
        meshes = materials.get_target_meshes(
            context, props.material_scope, props.material_collection
        )
        try:
            cleared = materials.clear_materials(context, meshes)
            self.report({'INFO'}, "Cleared materials on {} mesh(es)".format(cleared))
            return {'FINISHED'}
        except Exception as exc:
            self.report({'ERROR'}, str(exc))
            return {'CANCELLED'}


class TAME_OT_clean_unused_materials(bpy.types.Operator):
    bl_idname = "tame_sm.clean_unused_materials"
    bl_label = "Clean Unused Slots"
    bl_description = "Remove unused or empty material slots from target meshes"
    bl_options = {'REGISTER', 'UNDO'}

    def execute(self, context):
        props = context.scene.tame_static_mesh
        meshes = materials.get_target_meshes(
            context, props.material_scope, props.material_collection
        )
        try:
            removed = materials.clean_unused_materials(context, meshes)
            self.report({'INFO'}, "Removed {} unused slot(s)".format(removed))
            return {'FINISHED'}
        except Exception as exc:
            self.report({'ERROR'}, str(exc))
            return {'CANCELLED'}


class TAME_OT_rename_material(bpy.types.Operator):
    bl_idname = "tame_sm.rename_material"
    bl_label = "Rename Material"
    bl_description = "Rename the selected material (respecting the MI_ Prefix toggle)"
    bl_options = {'REGISTER', 'UNDO'}

    def execute(self, context):
        props = context.scene.tame_static_mesh
        mat = materials.resolve_target_material(context, props)
        try:
            new_name = materials.rename_material(
                mat, props.rename_material_name, add_mi_prefix=props.auto_mi_prefix
            )
            self.report({'INFO'}, "Renamed material to '{}'".format(new_name))
            return {'FINISHED'}
        except Exception as exc:
            self.report({'ERROR'}, str(exc))
            return {'CANCELLED'}


class TAME_OT_prefix_all_materials(bpy.types.Operator):
    bl_idname = "tame_sm.prefix_all_materials"
    bl_label = "Prefix All (MI_)"
    bl_description = "Ensure every material used in scope begins with MI_"
    bl_options = {'REGISTER', 'UNDO'}

    def execute(self, context):
        props = context.scene.tame_static_mesh
        meshes = materials.get_target_meshes(
            context, props.material_scope, props.material_collection
        )
        if not meshes:
            self.report({'ERROR'}, "No target meshes in scope")
            return {'CANCELLED'}
        renamed = materials.prefix_all_materials(meshes)
        self.report({'INFO'}, "Prefixed {} material(s) with MI_".format(renamed))
        return {'FINISHED'}


class TAME_OT_toggle_material_debug(bpy.types.Operator):
    bl_idname = "tame_sm.toggle_material_debug"
    bl_label = "Material Debug View"
    bl_description = "Temporarily color-code materials in Solid view to check coherency across the asset"

    def execute(self, context):
        if materials.is_debug_active():
            materials.disable_debug_view()
            self.report({'INFO'}, "Material Debug View disabled")
            return {'FINISHED'}

        props = context.scene.tame_static_mesh
        meshes = materials.get_target_meshes(
            context, props.debug_material_scope, props.debug_material_collection
        )
        try:
            count = materials.enable_debug_view(context, meshes)
            self.report({'INFO'}, "Debug view active for {} material(s)".format(count))
            return {'FINISHED'}
        except Exception as exc:
            self.report({'ERROR'}, str(exc))
            return {'CANCELLED'}


class TAME_OT_remove_active_slot(bpy.types.Operator):
    bl_idname = "tame_sm.remove_active_slot"
    bl_label = "Remove Scope Material"
    bl_description = "Remove the selected assigned material from all meshes in scope (works in Object & Edit Mode)"
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        props = getattr(context.scene, "tame_static_mesh", None)
        if props is None:
            return False
        meshes = materials.get_target_meshes(
            context, props.material_scope, props.material_collection
        )
        scope_mats = materials.get_scope_materials(meshes)
        return bool(scope_mats)

    def execute(self, context):
        props = context.scene.tame_static_mesh
        meshes = materials.get_target_meshes(
            context, props.material_scope, props.material_collection
        )
        idx = int(props.scope_material_index)
        if not (0 <= idx < len(bpy.data.materials)):
            self.report({'ERROR'}, "Select a material in Mesh Materials")
            return {'CANCELLED'}
        mat = bpy.data.materials[idx]
        try:
            removed = materials.remove_material(context, meshes, mat)
            self.report(
                {'INFO'},
                "Removed {} slot(s) of '{}'".format(removed, mat.name),
            )
            return {'FINISHED'}
        except Exception as exc:
            self.report({'ERROR'}, str(exc))
            return {'CANCELLED'}


class TAME_OT_shuffle_material_debug(bpy.types.Operator):
    bl_idname = "tame_sm.shuffle_material_debug"
    bl_label = "Shuffle Debug Colors"
    bl_description = "Assign a fresh set of random debug colors to active debug materials"

    def execute(self, context):
        if not materials.is_debug_active():
            self.report({'INFO'}, "Enable Material Debug View first")
            return {'CANCELLED'}
        props = context.scene.tame_static_mesh
        meshes = materials.get_target_meshes(
            context, props.debug_material_scope, props.debug_material_collection
        )
        count = materials.shuffle_debug_colors(context, meshes)
        self.report({'INFO'}, "Shuffled colors for {} material(s)".format(count))
        return {'FINISHED'}


_classes = (
    TAME_OT_new_material,
    TAME_OT_assign_material,
    TAME_OT_remove_material,
    TAME_OT_remove_active_slot,
    TAME_OT_clear_materials,
    TAME_OT_clean_unused_materials,
    TAME_OT_rename_material,
    TAME_OT_prefix_all_materials,
    TAME_OT_toggle_material_debug,
    TAME_OT_shuffle_material_debug,
    TAME_OT_generate_collision,
    TAME_OT_convert_to_collision,
    TAME_OT_select_collisions,
    TAME_OT_toggle_collisions_visibility,
    TAME_OT_delete_collisions,
    TAME_OT_generate_sockets,
    TAME_OT_toggle_sockets_visibility,
    TAME_OT_delete_sockets,
)


def register():
    for cls in _classes:
        bpy.utils.register_class(cls)


def unregister():
    for cls in reversed(_classes):
        bpy.utils.unregister_class(cls)
