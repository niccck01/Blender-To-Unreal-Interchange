import os

import bpy
from mathutils import Vector

from . import utils


def fbx_available():
    try:
        return "fbx" in dir(bpy.ops.export_scene)
    except Exception:
        return False


def ensure_fbx():
    if fbx_available():
        return
    try:
        bpy.ops.preferences.addon_enable(module="io_scene_fbx")
    except Exception:
        pass
    if not fbx_available():
        raise RuntimeError("The bundled FBX exporter (io_scene_fbx) is not enabled")


def _duplicate(source, temp, created):
    duplicate = source.copy()
    if source.data is not None:
        duplicate.data = source.data.copy()
    duplicate.parent = None
    duplicate.matrix_world = source.matrix_world.copy()
    duplicate.hide_set(False)
    duplicate.hide_viewport = False
    duplicate.hide_render = False
    duplicate.hide_select = False
    duplicate.name = "__ue_tmp_" + source.name
    temp.objects.link(duplicate)
    created.append(duplicate)
    return duplicate


def _duplicate_empty(source, temp, created):
    duplicate = source.copy()
    duplicate.parent = None
    duplicate.matrix_world = source.matrix_world.copy()
    duplicate.hide_set(False)
    duplicate.hide_viewport = False
    duplicate.hide_render = False
    duplicate.hide_select = False
    duplicate.name = "__ue_tmp_" + source.name
    temp.objects.link(duplicate)
    created.append(duplicate)
    return duplicate


def _discard(obj, created):
    try:
        bpy.data.objects.remove(obj, do_unlink=True)
    except Exception:
        pass
    try:
        created.remove(obj)
    except ValueError:
        pass


def _apply_modifiers(objects):
    mesh_objs = [obj for obj in objects if obj.type == 'MESH']
    if not mesh_objs or not any(obj.modifiers for obj in mesh_objs):
        return
    with bpy.context.temp_override(
        active_object=mesh_objs[0],
        object=mesh_objs[0],
        selected_objects=mesh_objs,
        selected_editable_objects=mesh_objs,
    ):
        bpy.ops.object.convert(target='MESH')


def _join(objects):
    if len(objects) > 1:
        with bpy.context.temp_override(
            active_object=objects[0],
            object=objects[0],
            selected_objects=objects,
            selected_editable_objects=objects,
        ):
            bpy.ops.object.join()
    survivor = objects[0]
    del objects[1:]
    return survivor


def _apply_transforms(obj, options):
    apply_location = bool(options.get("apply_location", False))
    apply_rotation = bool(options.get("apply_rotation", True))
    apply_scale = bool(options.get("apply_scale", True))
    had_negative_scale = apply_scale and (obj.matrix_world.determinant() < 0)
    if apply_location or apply_rotation or apply_scale:
        with bpy.context.temp_override(
            active_object=obj,
            object=obj,
            selected_objects=[obj],
            selected_editable_objects=[obj],
        ):
            bpy.ops.object.transform_apply(
                location=apply_location,
                rotation=apply_rotation,
                scale=apply_scale,
            )
    if had_negative_scale and getattr(obj.data, "flip_normals", None):
        obj.data.flip_normals()
    pre_zero_loc = obj.location.copy()
    if options.get("zero_location", True):
        obj.location = (0.0, 0.0, 0.0)
        return -pre_zero_loc
    return Vector((0.0, 0.0, 0.0))


def _gather_mesh_extras(source, collection=None):
    """Return (colliders, sockets) associated with a single visual mesh."""
    colliders = []
    sockets = []
    seen_col = set()
    seen_sock = set()

    for child in source.children_recursive:
        if utils.is_collision_object(child) and child not in seen_col:
            seen_col.add(child)
            colliders.append(child)
        elif utils.is_socket_object(child) and child not in seen_sock:
            seen_sock.add(child)
            sockets.append(child)

    if collection is not None:
        for obj in collection.all_objects:
            if (
                obj.parent is None
                and utils.is_collision_object(obj)
                and obj not in seen_col
                and utils.matches_collision_target(obj.name, source.name)
            ):
                seen_col.add(obj)
                colliders.append(obj)

    return colliders, sockets


def _gather_empty_extras(empty_obj, child_meshes, collection=None):
    """Return deduplicated (colliders, sockets) for a selected Empty parent export group."""
    colliders = []
    sockets = []
    seen_col = set()
    seen_sock = set()

    def _add(obj):
        if utils.is_collision_object(obj) and obj not in seen_col:
            seen_col.add(obj)
            colliders.append(obj)
        elif utils.is_socket_object(obj) and obj not in seen_sock:
            seen_sock.add(obj)
            sockets.append(obj)

    for child in getattr(empty_obj, "children_recursive", ()) or ():
        _add(child)

    if collection is not None:
        target_names = [empty_obj.name] + [m.name for m in child_meshes]
        for obj in collection.all_objects:
            if (
                obj.parent is None
                and utils.is_collision_object(obj)
                and obj not in seen_col
                and any(utils.matches_collision_target(obj.name, tname) for tname in target_names)
            ):
                seen_col.add(obj)
                colliders.append(obj)

    return colliders, sockets


def _gather_collection_extras(collection, meshes):
    """Return deduplicated (colliders, sockets) for a combined collection export."""
    colliders = []
    sockets = []
    seen_col = set()
    seen_sock = set()

    def _add(obj):
        if utils.is_collision_object(obj) and obj not in seen_col:
            seen_col.add(obj)
            colliders.append(obj)
        elif utils.is_socket_object(obj) and obj not in seen_sock:
            seen_sock.add(obj)
            sockets.append(obj)

    if collection is not None:
        for obj in collection.all_objects:
            _add(obj)
    for mesh in meshes:
        for child in mesh.children_recursive:
            _add(child)
    return colliders, sockets


def _assign_unique_export_names(temp_pairs):
    """Assign exact object names to temp export objects, temporarily renaming scene conflicts.

    Returns a list of (original_obj, original_name) tuples that must be restored after
    the temp objects are discarded.
    """
    swapped = []
    counter = 0
    temp_objs = {obj for obj, _ in temp_pairs}
    for temp_obj, desired_name in temp_pairs:
        existing = bpy.data.objects.get(desired_name)
        if existing is not None and existing is not temp_obj and existing not in temp_objs:
            orig_name = existing.name
            placeholder = "__ue_orig_{}_{}".format(counter, orig_name)
            while placeholder in bpy.data.objects:
                counter += 1
                placeholder = "__ue_orig_{}_{}".format(counter, orig_name)
            existing.name = placeholder
            swapped.append((existing, orig_name))
            counter += 1
        elif existing in temp_objs and existing is not temp_obj:
            existing.name = "__ue_tmp_swap_{}".format(counter)
            counter += 1

    for temp_obj, desired_name in temp_pairs:
        temp_obj.name = desired_name
    return swapped


def _restore_swapped_names(swapped):
    for obj, orig_name in reversed(swapped):
        try:
            obj.name = orig_name
        except Exception:
            pass


def _build_collider_export_pairs(collider_dups, final_asset_name):
    counters = {}
    pairs = []
    for dup, src in collider_dups:
        prefix = utils.collision_prefix(src.name) or "UCX_"
        idx = counters.get(prefix, 0) + 1
        counters[prefix] = idx
        pairs.append((dup, "{}{}_{:02d}".format(prefix, final_asset_name, idx)))
    return pairs


def _build_socket_export_pairs(socket_dups):
    used = set()
    pairs = []
    for dup, src in socket_dups:
        base = utils.strip_blender_suffix(src.name)
        name = base
        idx = 2
        while name.lower() in used:
            name = "{}_{:02d}".format(base, idx)
            idx += 1
        used.add(name.lower())
        pairs.append((dup, name))
    return pairs


def _fbx_operator_keys():
    try:
        return set(bpy.ops.export_scene.fbx.get_rna_type().properties.keys())
    except Exception:
        return None


def _write_fbx(filepath, collection, options):
    directory = os.path.dirname(filepath)
    if directory:
        os.makedirs(directory, exist_ok=True)

    kwargs = utils.build_fbx_export_kwargs(
        filepath, collection.name, options, valid_keys=_fbx_operator_keys()
    )
    result = bpy.ops.export_scene.fbx(**kwargs)
    if 'FINISHED' not in result:
        raise RuntimeError("FBX export failed")
    if not os.path.exists(filepath):
        raise RuntimeError("FBX exporter did not write '{}'".format(filepath))


def _cleanup(objects, temp_collection, before_meshes):
    for obj in list(objects):
        try:
            bpy.data.objects.remove(obj, do_unlink=True)
        except Exception:
            pass
    try:
        bpy.data.collections.remove(temp_collection)
    except Exception:
        pass
    for mesh in list(bpy.data.meshes):
        if mesh not in before_meshes and mesh.users == 0:
            try:
                bpy.data.meshes.remove(mesh)
            except Exception:
                pass


def _export_combined(collection, meshes, temp, created, options):
    pivot = Vector(getattr(collection, "instance_offset", (0.0, 0.0, 0.0)))
    colliders, sockets = _gather_collection_extras(collection, meshes)

    visual_dups = [_duplicate(source, temp, created) for source in meshes]
    collider_dups = [(_duplicate(src, temp, created), src) for src in colliders]
    socket_dups = [(_duplicate_empty(src, temp, created), src) for src in sockets]
    bpy.context.view_layer.update()

    _apply_modifiers(visual_dups)
    if collider_dups:
        _apply_modifiers([dup for dup, _ in collider_dups])

    for dup in visual_dups:
        if pivot.length > 0.0:
            dup.matrix_world.translation = dup.matrix_world.translation - pivot
        had_negative_scale = dup.matrix_world.determinant() < 0
        with bpy.context.temp_override(
            active_object=dup,
            object=dup,
            selected_objects=[dup],
            selected_editable_objects=[dup],
        ):
            bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
        if had_negative_scale and getattr(dup.data, "flip_normals", None):
            dup.data.flip_normals()

    restore_pivot = (
        not options.get("zero_location", True)
        and not options.get("apply_location", False)
        and pivot.length > 0.0
    )

    for dup, _src in collider_dups:
        if pivot.length > 0.0:
            dup.matrix_world.translation = dup.matrix_world.translation - pivot
        had_negative_scale = dup.matrix_world.determinant() < 0
        with bpy.context.temp_override(
            active_object=dup,
            object=dup,
            selected_objects=[dup],
            selected_editable_objects=[dup],
        ):
            bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
        if had_negative_scale and getattr(dup.data, "flip_normals", None):
            dup.data.flip_normals()
        if restore_pivot:
            dup.location = dup.location + pivot

    target = _join(visual_dups)
    if restore_pivot:
        target.location = pivot

    name = options["asset_name"]
    if target.data is not None:
        target.data.name = name

    name_pairs = [(target, name)]
    name_pairs.extend(_build_collider_export_pairs(collider_dups, name))
    name_pairs.extend(_build_socket_export_pairs(socket_dups))

    swapped = []
    try:
        swapped = _assign_unique_export_names(name_pairs)
        filepath = os.path.join(options["source_dir"], name + ".fbx")
        _write_fbx(filepath, temp, options)
        return {"asset_name": name, "filepath": filepath}
    finally:
        for obj, _ in name_pairs:
            _discard(obj, created)
        _restore_swapped_names(swapped)


class BatchExportSession:
    """Exports a collection one mesh per step() call so Blender's UI stays responsive."""

    def __init__(self, collection, options):
        if collection is None:
            raise ValueError("No collection selected")

        selected_only = bool(options.get("selected_only", False))
        self._collection_mesh_set = set(utils.collection_meshes(collection, selected_only=False))
        items = utils.collection_batch_items(
            collection,
            selected_only=selected_only,
            selected_objects=options.get("selected_objects"),
        )
        if not items:
            if selected_only:
                raise ValueError(
                    "Collection '{}' contains no selected mesh objects".format(
                        collection.name
                    )
                )
            raise ValueError(
                "Collection '{}' contains no mesh objects".format(collection.name)
            )

        ensure_fbx()
        bpy.context.view_layer.update()

        self.collection = collection
        self.options = dict(options)
        names = utils.per_mesh_asset_names(
            [source.name for source in items],
            options["asset_type"],
            options["add_prefix"],
            options.get("custom_name", ""),
        )
        self.plan = list(zip(items, names))

        self.total = len(self.plan)
        self.index = 0
        self.exported = []
        self._before_meshes = set(bpy.data.meshes)
        self._temp = bpy.data.collections.new("__ue_interchange_tmp__")
        bpy.context.scene.collection.children.link(self._temp)
        self._created = []
        self._closed = False

    def step(self):
        if self._closed or self.index >= self.total:
            return False

        source, name = self.plan[self.index]
        undo_enabled = bpy.context.preferences.edit.use_global_undo
        duplicate = None
        step_dups = []
        swapped = []
        try:
            bpy.context.preferences.edit.use_global_undo = False
            if source.type == 'EMPTY':
                child_meshes = utils.empty_descendant_meshes(
                    source, allowed=self._collection_mesh_set
                )
                if not child_meshes:
                    raise RuntimeError("Empty '{}' has no visual mesh children".format(source.name))
                colliders, sockets = _gather_empty_extras(source, child_meshes, self.collection)
                pivot = (
                    source.matrix_world.translation.copy()
                    if self.options.get("zero_location", True)
                    else Vector((0.0, 0.0, 0.0))
                )

                visual_dups = [_duplicate(m, self._temp, self._created) for m in child_meshes]
                step_dups.extend(visual_dups)
                collider_dups = [(_duplicate(src, self._temp, self._created), src) for src in colliders]
                step_dups.extend(dup for dup, _ in collider_dups)
                socket_dups = [(_duplicate_empty(src, self._temp, self._created), src) for src in sockets]
                step_dups.extend(dup for dup, _ in socket_dups)

                _apply_modifiers(visual_dups)
                if collider_dups:
                    _apply_modifiers([dup for dup, _ in collider_dups])

                for dup in visual_dups:
                    if pivot.length > 0.0:
                        dup.matrix_world.translation = dup.matrix_world.translation - pivot
                    had_negative_scale = dup.matrix_world.determinant() < 0
                    with bpy.context.temp_override(
                        active_object=dup,
                        object=dup,
                        selected_objects=[dup],
                        selected_editable_objects=[dup],
                    ):
                        bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
                    if had_negative_scale and getattr(dup.data, "flip_normals", None):
                        dup.data.flip_normals()

                for dup, _src in collider_dups:
                    if pivot.length > 0.0:
                        dup.matrix_world.translation = dup.matrix_world.translation - pivot
                    had_negative_scale = dup.matrix_world.determinant() < 0
                    with bpy.context.temp_override(
                        active_object=dup,
                        object=dup,
                        selected_objects=[dup],
                        selected_editable_objects=[dup],
                    ):
                        bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
                    if had_negative_scale and getattr(dup.data, "flip_normals", None):
                        dup.data.flip_normals()

                for dup, _src in socket_dups:
                    if pivot.length > 0.0:
                        dup.matrix_world.translation = dup.matrix_world.translation - pivot

                duplicate = _join(visual_dups)
                if duplicate.data is not None:
                    duplicate.data.name = name

                name_pairs = [(duplicate, name)]
                name_pairs.extend(_build_collider_export_pairs(collider_dups, name))
                name_pairs.extend(_build_socket_export_pairs(socket_dups))
                swapped = _assign_unique_export_names(name_pairs)

                filepath = os.path.join(self.options["source_dir"], name + ".fbx")
                _write_fbx(filepath, self._temp, self.options)
                self.exported.append({"asset_name": name, "filepath": filepath})
            else:
                colliders, sockets = _gather_mesh_extras(source, self.collection)

                duplicate = _duplicate(source, self._temp, self._created)
                step_dups.append(duplicate)
                collider_dups = [(_duplicate(src, self._temp, self._created), src) for src in colliders]
                step_dups.extend(dup for dup, _ in collider_dups)
                socket_dups = [(_duplicate_empty(src, self._temp, self._created), src) for src in sockets]
                step_dups.extend(dup for dup, _ in socket_dups)

                _apply_modifiers([duplicate])
                if collider_dups:
                    _apply_modifiers([dup for dup, _ in collider_dups])

                world_shift = _apply_transforms(duplicate, self.options)
                col_options = dict(self.options, zero_location=False)
                for dup, _src in collider_dups:
                    _apply_transforms(dup, col_options)
                    if world_shift.length > 0.0:
                        dup.matrix_world.translation = dup.matrix_world.translation + world_shift
                for dup, _src in socket_dups:
                    if world_shift.length > 0.0:
                        dup.matrix_world.translation = dup.matrix_world.translation + world_shift

                if duplicate.data is not None:
                    duplicate.data.name = name

                name_pairs = [(duplicate, name)]
                name_pairs.extend(_build_collider_export_pairs(collider_dups, name))
                name_pairs.extend(_build_socket_export_pairs(socket_dups))
                swapped = _assign_unique_export_names(name_pairs)

                filepath = os.path.join(self.options["source_dir"], name + ".fbx")
                _write_fbx(filepath, self._temp, self.options)
                self.exported.append({"asset_name": name, "filepath": filepath})
        except Exception as exc:
            raise RuntimeError("Failed to export '{}': {}".format(source.name, exc))
        finally:
            for dup in step_dups:
                _discard(dup, self._created)
            _restore_swapped_names(swapped)
            bpy.context.preferences.edit.use_global_undo = undo_enabled

        self.index += 1
        return self.index < self.total

    def close(self):
        if self._closed:
            return
        self._closed = True
        _cleanup(self._created, self._temp, self._before_meshes)


def export_collection(collection, options):
    """Export a collection and return [{"asset_name", "filepath"}, ...].

    Combined mode joins every visual mesh into one FBX; batch mode writes one FBX per mesh.
    Associated collision primitives (UBX_/USP_/UCP_/UCX_) and SOCKET_ empties are bundled
    automatically. All work happens on duplicates, so the scene is left untouched.
    """
    if collection is None:
        raise ValueError("No collection selected")

    if not options.get("combine", True):
        session = BatchExportSession(collection, options)
        try:
            while session.step():
                pass
            if not session.exported:
                raise RuntimeError("Nothing was exported")
            return list(session.exported)
        finally:
            session.close()

    selected_only = bool(options.get("selected_only", False))
    meshes = utils.collection_meshes(
        collection,
        selected_only=selected_only,
        selected_objects=options.get("selected_objects"),
    )
    if not meshes:
        if selected_only:
            raise ValueError(
                "Collection '{}' contains no selected mesh objects".format(
                    collection.name
                )
            )
        raise ValueError(
            "Collection '{}' contains no mesh objects".format(collection.name)
        )

    ensure_fbx()
    bpy.context.view_layer.update()

    scene = bpy.context.scene
    before_meshes = set(bpy.data.meshes)
    temp = bpy.data.collections.new("__ue_interchange_tmp__")
    scene.collection.children.link(temp)
    created = []
    undo_enabled = bpy.context.preferences.edit.use_global_undo
    try:
        bpy.context.preferences.edit.use_global_undo = False
        return [_export_combined(collection, meshes, temp, created, options)]
    finally:
        bpy.context.preferences.edit.use_global_undo = undo_enabled
        _cleanup(created, temp, before_meshes)
