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
    duplicate.data = source.data.copy()
    duplicate.parent = None
    duplicate.matrix_world = source.matrix_world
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
    if not any(obj.modifiers for obj in objects):
        return
    with bpy.context.temp_override(
        active_object=objects[0],
        object=objects[0],
        selected_objects=objects,
        selected_editable_objects=objects,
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
    if options.get("zero_location", True):
        obj.location = (0.0, 0.0, 0.0)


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
    for source in meshes:
        _duplicate(source, temp, created)
    bpy.context.view_layer.update()
    _apply_modifiers(created)

    for dup in list(created):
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

    target = _join(created)
    if (
        not options.get("zero_location", True)
        and not options.get("apply_location", False)
        and pivot.length > 0.0
    ):
        target.location = pivot

    name = options["asset_name"]
    target.name = name
    target.data.name = name

    filepath = os.path.join(options["source_dir"], name + ".fbx")
    _write_fbx(filepath, temp, options)
    return {"asset_name": name, "filepath": filepath}


class BatchExportSession:
    """Exports a collection one mesh per step() call so Blender's UI stays responsive."""

    def __init__(self, collection, options):
        if collection is None:
            raise ValueError("No collection selected")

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

        self.options = dict(options)
        names = utils.per_mesh_asset_names(
            [source.name for source in meshes],
            options["asset_type"],
            options["add_prefix"],
            options.get("custom_name", ""),
        )
        self.plan = list(zip(meshes, names))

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
        try:
            bpy.context.preferences.edit.use_global_undo = False
            duplicate = _duplicate(source, self._temp, self._created)
            _apply_modifiers([duplicate])
            _apply_transforms(duplicate, self.options)
            duplicate.name = name
            duplicate.data.name = name
            filepath = os.path.join(self.options["source_dir"], name + ".fbx")
            _write_fbx(filepath, self._temp, self.options)
            self.exported.append({"asset_name": name, "filepath": filepath})
        except Exception as exc:
            raise RuntimeError("Failed to export '{}': {}".format(source.name, exc))
        finally:
            if duplicate is not None:
                _discard(duplicate, self._created)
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

    Combined mode joins every mesh into one FBX; batch mode writes one FBX per mesh.
    All work happens on duplicates, so the scene is left untouched.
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
