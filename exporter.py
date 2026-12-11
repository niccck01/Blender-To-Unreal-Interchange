import os

import bpy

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
    if options.get("zero_location", True):
        obj.location = (0.0, 0.0, 0.0)


def _write_fbx(filepath, collection, options):
    directory = os.path.dirname(filepath)
    if directory:
        os.makedirs(directory, exist_ok=True)

    result = bpy.ops.export_scene.fbx(
        filepath=filepath,
        check_existing=False,
        collection=collection.name,
        batch_mode='OFF',
        use_selection=False,
        use_visible=False,
        use_active_collection=False,
        object_types={'MESH'},
        use_mesh_modifiers=True,
        global_scale=options["export_scale"],
        apply_unit_scale=True,
        apply_scale_options='FBX_SCALE_ALL',
        axis_forward=options["axis_forward"],
        axis_up=options["axis_up"],
        use_space_transform=True,
        bake_space_transform=False,
        mesh_smooth_type=options["smoothing"],
        use_triangles=options["triangulate"],
        use_tspace=options["generate_tangents"],
        use_custom_props=False,
        bake_anim=False,
        path_mode='STRIP',
        embed_textures=False,
    )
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


def _export_combined(meshes, temp, created, options):
    for source in meshes:
        _duplicate(source, temp, created)
    bpy.context.view_layer.update()
    _apply_modifiers(created)
    target = _join(created)
    name = options["asset_name"]
    target.name = name
    target.data.name = name
    _apply_transforms(target, options)

    filepath = os.path.join(options["source_dir"], name + ".fbx")
    _write_fbx(filepath, temp, options)
    return {"asset_name": name, "filepath": filepath}


def export_collection(collection, options):
    """Export a collection and return [{"asset_name", "filepath"}, ...].

    Combined mode joins every mesh into one FBX; batch mode writes one FBX per mesh.
    All work happens on duplicates, so the scene is left untouched.
    """
    if collection is None:
        raise ValueError("No collection selected")

    meshes = [obj for obj in collection.all_objects if obj.type == 'MESH']
    if not meshes:
        raise ValueError("Collection '{}' contains no mesh objects".format(collection.name))

    ensure_fbx()
    bpy.context.view_layer.update()

    scene = bpy.context.scene
    before_meshes = set(bpy.data.meshes)
    temp = bpy.data.collections.new("__ue_interchange_tmp__")
    scene.collection.children.link(temp)
    created = []
    exported = []
    undo_enabled = bpy.context.preferences.edit.use_global_undo
    try:
        bpy.context.preferences.edit.use_global_undo = False

        if options.get("combine", True):
            exported.append(_export_combined(meshes, temp, created, options))
        else:
            used = set()
            for source in meshes:
                name = utils.unique_asset_name(
                    utils.asset_name(
                        source.name, options["asset_type"], options["add_prefix"]
                    ),
                    used,
                )
                duplicate = _duplicate(source, temp, created)
                try:
                    _apply_modifiers([duplicate])
                    _apply_transforms(duplicate, options)
                    filepath = os.path.join(options["source_dir"], name + ".fbx")
                    _write_fbx(filepath, temp, options)
                    exported.append({"asset_name": name, "filepath": filepath})
                except Exception as exc:
                    raise RuntimeError(
                        "Failed to export '{}': {}".format(source.name, exc)
                    )
                finally:
                    _discard(duplicate, created)

        if not exported:
            raise RuntimeError("Nothing was exported")
        return exported
    finally:
        bpy.context.preferences.edit.use_global_undo = undo_enabled
        _cleanup(created, temp, before_meshes)
