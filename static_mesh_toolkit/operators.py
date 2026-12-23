import bpy
from bpy.props import EnumProperty

from . import collision, socket
from .properties import COLLISION_PREFIX_ITEMS


def _visual_meshes(objects):
    return [obj for obj in objects if obj.type == 'MESH' and not collision.is_collision_object(obj)]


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
            return bool(_visual_meshes(context.selected_objects))
        return False

    def execute(self, context):
        props = context.scene.tame_static_mesh
        margin = props.collision_margin
        try:
            if context.mode == 'EDIT_MESH':
                target = context.active_object
                col = collision.generate_collision_from_edit_selection(
                    context, target, self.prefix, margin=margin
                )
                self.report({'INFO'}, "Created {}".format(col.name))
                return {'FINISHED'}

            targets = _visual_meshes(context.selected_objects)
            if props.combine_selected_collision and len(targets) > 1:
                active = context.active_object if context.active_object in targets else targets[0]
                col = collision.generate_combined_collision(
                    context, targets, active, self.prefix, margin=margin
                )
                self.report({'INFO'}, "Created combined collision {}".format(col.name))
                return {'FINISHED'}

            created = []
            for target in targets:
                created.append(
                    collision.generate_collision_for_object(
                        context, target, self.prefix, margin=margin
                    )
                )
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


_classes = (
    TAME_OT_generate_collision,
    TAME_OT_convert_to_collision,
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
