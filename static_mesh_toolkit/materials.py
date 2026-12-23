"""Material authoring helpers and non-destructive Material Debug View."""

from contextlib import contextmanager

import bmesh
import bpy

from . import collision, utils

_DEBUG_STATE = {
    "active": False,
    "saved_colors": [],
    "saved_shading": [],
    "materials": [],
}


def get_target_meshes(context, scope, collection=None):
    """Return non-collision mesh objects for the requested scope."""
    if scope == "COLLECTION":
        if collection is None:
            return []
        return [
            obj
            for obj in collection.all_objects
            if obj.type == 'MESH' and not collision.is_collision_object(obj)
        ]

    if context.mode == 'EDIT_MESH':
        active = context.active_object
        if active is not None and active.type == 'MESH' and not collision.is_collision_object(active):
            return [active]
        return []

    return [
        obj
        for obj in context.selected_objects
        if obj.type == 'MESH' and not collision.is_collision_object(obj)
    ]


def get_scope_materials(meshes):
    """Return ordered list of unique non-None materials referenced across all material slots."""
    found = []
    seen = set()
    for obj in meshes:
        slots = getattr(obj, "material_slots", None)
        if slots is not None:
            for slot in slots:
                mat = slot.material
                if mat is not None and mat.name not in seen:
                    seen.add(mat.name)
                    found.append(mat)
            continue
        data = getattr(obj, "data", None)
        if data is None:
            continue
        for mat in data.materials:
            if mat is not None and mat.name not in seen:
                seen.add(mat.name)
                found.append(mat)
    return found


@contextmanager
def _object_mode_temporarily(context):
    """Temporarily switch from Edit Mode to Object Mode so material slots can be modified safely."""
    was_edit = getattr(context, "mode", None) == 'EDIT_MESH'
    if was_edit:
        bpy.ops.object.mode_set(mode='OBJECT')
    try:
        yield
    finally:
        if was_edit and getattr(context, "active_object", None) is not None:
            bpy.ops.object.mode_set(mode='EDIT')


def get_list_material(props):
    """Return the material currently highlighted in the project Material List."""
    mats = getattr(bpy.data, "materials", None)
    if props is None or mats is None:
        return None
    idx = int(getattr(props, "material_index", -1))
    if 0 <= idx < len(mats):
        return mats[idx]
    return None


def resolve_target_material(context, props):
    mat = get_list_material(props)
    if mat is not None:
        return mat
    active = getattr(context, "active_object", None)
    if active is not None and active.type == 'MESH' and active.active_material is not None:
        return active.active_material
    return None


def create_material(name, add_mi_prefix=True):
    formatted = utils.format_material_name(
        name,
        add_mi_prefix=add_mi_prefix,
        existing_names=bpy.data.materials.keys(),
    )
    mat = bpy.data.materials.new(name=formatted)
    mat.use_nodes = True
    return mat


def assign_material(context, meshes, material):
    if material is None:
        raise ValueError("Choose or create a material first")

    if context.mode == 'EDIT_MESH':
        active = context.active_object
        if active is None or active.type != 'MESH' or collision.is_collision_object(active):
            raise ValueError("Select a mesh object in Edit Mode")
        mats = active.data.materials
        slot_index = None
        for idx, slot_mat in enumerate(mats):
            if slot_mat == material:
                slot_index = idx
                break
        if slot_index is None:
            slot_index = len(mats)
            mats.append(material)

        bm = bmesh.from_edit_mesh(active.data)
        assigned_faces = 0
        for face in bm.faces:
            if face.select:
                face.material_index = slot_index
                assigned_faces += 1
        bmesh.update_edit_mesh(active.data)
        if assigned_faces == 0:
            raise ValueError("Select at least one face in Edit Mode")
        sync_debug_material(material)
        return assigned_faces

    if not meshes:
        raise ValueError("No target meshes in scope")
    for obj in meshes:
        obj.data.materials.clear()
        obj.data.materials.append(material)
    sync_debug_material(material)
    return len(meshes)


def remove_active_slot(context):
    """Remove the highlighted material slot on the active mesh in Object or Edit Mode."""
    active = getattr(context, "active_object", None)
    if active is None or active.type != 'MESH' or collision.is_collision_object(active):
        raise ValueError("Select a mesh object")
    slots = active.material_slots
    if not slots:
        raise ValueError("Active mesh has no material slots")
    idx = active.active_material_index
    if idx < 0 or idx >= len(slots):
        raise ValueError("No active material slot selected")
    removed_name = slots[idx].material.name if slots[idx].material is not None else "(Empty Slot)"
    with _object_mode_temporarily(context):
        active.data.materials.pop(index=idx)
        if active.active_material_index >= len(active.material_slots):
            active.active_material_index = max(0, len(active.material_slots) - 1)
    return removed_name


def remove_material(context, meshes, material):
    if material is None:
        raise ValueError("Choose a material or select an object with an active material")
    if not meshes:
        raise ValueError("No target meshes in scope")
    removed_slots = 0
    with _object_mode_temporarily(context):
        for obj in meshes:
            mats = obj.data.materials
            for idx in range(len(mats) - 1, -1, -1):
                if mats[idx] == material:
                    mats.pop(index=idx)
                    removed_slots += 1
    return removed_slots


def clear_materials(context, meshes):
    if not meshes:
        raise ValueError("No target meshes in scope")
    cleared = 0
    with _object_mode_temporarily(context):
        for obj in meshes:
            if len(obj.data.materials) > 0:
                obj.data.materials.clear()
                cleared += 1
    return cleared


def clean_unused_materials(context, meshes):
    if not meshes:
        raise ValueError("No target meshes in scope")
    removed = 0
    with _object_mode_temporarily(context):
        for obj in meshes:
            data = obj.data
            mats = data.materials
            if not mats:
                continue
            used_indices = {poly.material_index for poly in data.polygons}
            for idx in range(len(mats) - 1, -1, -1):
                if idx not in used_indices or mats[idx] is None:
                    mats.pop(index=idx)
                    removed += 1
    return removed


def rename_material(material, new_name, add_mi_prefix=True):
    if material is None:
        raise ValueError("Choose a material or select an object with an active material")
    if not (new_name or "").strip():
        raise ValueError("Enter a new material name")
    existing = [name for name in bpy.data.materials.keys() if name != material.name]
    formatted = utils.format_material_name(
        new_name, add_mi_prefix=add_mi_prefix, existing_names=existing
    )
    material.name = formatted
    return formatted


def prefix_all_materials(meshes):
    mats = get_scope_materials(meshes)
    renamed = 0
    for mat in mats:
        if not mat.name.startswith(utils.MATERIAL_PREFIX):
            existing = [name for name in bpy.data.materials.keys() if name != mat.name]
            mat.name = utils.format_material_name(
                mat.name, add_mi_prefix=True, existing_names=existing
            )
            renamed += 1
    return renamed


def is_debug_active():
    return bool(_DEBUG_STATE["active"])


def _iter_view3d_spaces(context):
    spaces = []
    seen = set()
    space_data = getattr(context, "space_data", None)
    if space_data is not None and getattr(space_data, "type", None) == 'VIEW_3D':
        spaces.append(space_data)
        seen.add(space_data.as_pointer())
    screen = getattr(context, "screen", None)
    if screen is not None:
        for area in screen.areas:
            if area.type == 'VIEW_3D':
                for space in area.spaces:
                    if space.type == 'VIEW_3D' and space.as_pointer() not in seen:
                        spaces.append(space)
                        seen.add(space.as_pointer())
    return spaces


def _redraw_viewports():
    try:
        wm = getattr(bpy.context, "window_manager", None)
        if wm is None:
            return
        for window in wm.windows:
            for area in window.screen.areas:
                if area.type == 'VIEW_3D':
                    area.tag_redraw()
    except Exception:
        pass


def enable_debug_view(context, meshes):
    if _DEBUG_STATE["active"]:
        disable_debug_view()

    mats = get_scope_materials(meshes)
    if not mats:
        raise ValueError("No materials found in scope to debug")

    colors = utils.generate_distinct_colors(len(mats))
    saved_colors = []
    for mat, color in zip(mats, colors):
        saved_colors.append((mat, tuple(mat.diffuse_color)))
        mat.diffuse_color = color

    saved_shading = []
    for space in _iter_view3d_spaces(context):
        shading = space.shading
        saved_shading.append((space, shading.type, shading.color_type))
        shading.type = 'SOLID'
        shading.color_type = 'MATERIAL'

    _DEBUG_STATE["active"] = True
    _DEBUG_STATE["saved_colors"] = saved_colors
    _DEBUG_STATE["saved_shading"] = saved_shading
    _DEBUG_STATE["materials"] = list(mats)
    _redraw_viewports()
    return len(mats)


def sync_debug_material(material):
    """If Debug View is active and material isn't tracked yet, save and color-code it."""
    if not _DEBUG_STATE["active"] or material is None:
        return False
    if any(m == material for m in _DEBUG_STATE["materials"]):
        return False
    _DEBUG_STATE["saved_colors"].append((material, tuple(material.diffuse_color)))
    _DEBUG_STATE["materials"].append(material)
    colors = utils.generate_distinct_colors(len(_DEBUG_STATE["materials"]))
    material.diffuse_color = colors[-1]
    _redraw_viewports()
    return True


def shuffle_debug_colors(context=None, meshes=None):
    if not _DEBUG_STATE["active"]:
        return 0
    if meshes:
        for mat in get_scope_materials(meshes):
            if not any(m == mat for m in _DEBUG_STATE["materials"]):
                _DEBUG_STATE["saved_colors"].append((mat, tuple(mat.diffuse_color)))
                _DEBUG_STATE["materials"].append(mat)
    alive = []
    for mat in _DEBUG_STATE["materials"]:
        try:
            _ = mat.name
            alive.append(mat)
        except ReferenceError:
            continue
    if not alive:
        return 0
    colors = utils.generate_distinct_colors(len(alive))
    for mat, color in zip(alive, colors):
        mat.diffuse_color = color
    _redraw_viewports()
    return len(alive)


def disable_debug_view():
    for mat, orig_color in _DEBUG_STATE["saved_colors"]:
        try:
            mat.diffuse_color = orig_color
        except ReferenceError:
            pass
    for space, orig_type, orig_color_type in _DEBUG_STATE["saved_shading"]:
        try:
            space.shading.type = orig_type
            space.shading.color_type = orig_color_type
        except ReferenceError:
            pass
    _DEBUG_STATE["active"] = False
    _DEBUG_STATE["saved_colors"] = []
    _DEBUG_STATE["saved_shading"] = []
    _DEBUG_STATE["materials"] = []
    _redraw_viewports()
