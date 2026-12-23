"""Unreal-compatible primitive collision generators (UBX_, USP_, UCP_, UCX_)."""

import math

import bmesh
import bpy
from mathutils import Matrix, Vector

from . import utils

_MIN_EXTENT = 1e-4


def is_collision_object(obj):
    return obj is not None and obj.type == 'MESH' and utils.is_collision_name(obj.name)


def get_object_collisions(target):
    if target is None:
        return []
    return [child for child in target.children_recursive if is_collision_object(child)]


def _link_to_target_collections(obj, target):
    collections = list(target.users_collection)
    if not collections:
        collections = [bpy.context.scene.collection]
    for col in collections:
        if obj.name not in col.objects:
            col.objects.link(obj)


def setup_collision_object(obj, target):
    """Link obj alongside target, parent preserving world transform, and set wireframe display."""
    world_mat = obj.matrix_world.copy()
    _link_to_target_collections(obj, target)
    obj.parent = target
    obj.matrix_parent_inverse = target.matrix_world.inverted()
    obj.matrix_world = world_mat
    obj.display_type = 'WIRE'
    obj.hide_render = True
    if hasattr(obj, "visible_shadow"):
        obj.visible_shadow = False


def extract_world_vertices(obj, depsgraph):
    eval_obj = obj.evaluated_get(depsgraph)
    mesh = eval_obj.to_mesh()
    try:
        mat = eval_obj.matrix_world
        return [mat @ v.co for v in mesh.vertices]
    finally:
        eval_obj.to_mesh_clear()


def extract_edit_selected_local_vertices(obj):
    bm = bmesh.from_edit_mesh(obj.data)
    verts = [v.co.copy() for v in bm.verts if v.select]
    return verts


def _to_target_local(world_points, target):
    inv = target.matrix_world.inverted()
    return [inv @ pt for pt in world_points]


def _finalize_bmesh(bm, name):
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    mesh.update()
    return mesh


def build_box_mesh(name, local_points, margin=0.0):
    min_v, max_v, center, extents = utils.compute_bounds(local_points)
    sx = max(extents[0], _MIN_EXTENT) + 2.0 * margin
    sy = max(extents[1], _MIN_EXTENT) + 2.0 * margin
    sz = max(extents[2], _MIN_EXTENT) + 2.0 * margin
    sx = max(sx, _MIN_EXTENT)
    sy = max(sy, _MIN_EXTENT)
    sz = max(sz, _MIN_EXTENT)

    bm = bmesh.new()
    try:
        mat = Matrix.Translation(Vector(center)) @ Matrix.Diagonal((sx, sy, sz, 1.0))
        bmesh.ops.create_cube(bm, size=1.0, matrix=mat)
        return _finalize_bmesh(bm, name)
    finally:
        bm.free()


def build_sphere_mesh(name, local_points, margin=0.0, segments=16, rings=12):
    center, radius = utils.compute_bounding_sphere(local_points)
    radius = max(radius + margin, _MIN_EXTENT)

    bm = bmesh.new()
    try:
        mat = Matrix.Translation(Vector(center))
        bmesh.ops.create_uvsphere(
            bm, u_segments=segments, v_segments=rings, radius=radius, matrix=mat
        )
        return _finalize_bmesh(bm, name)
    finally:
        bm.free()


def build_capsule_mesh(name, local_points, margin=0.0, segments=16, rings=6):
    center, axis_index, radius, cyl_height = utils.compute_capsule_params(local_points)
    radius = max(radius + margin, _MIN_EXTENT)
    half_h = max(0.0, cyl_height * 0.5)

    if axis_index == 0:
        rot = Matrix.Rotation(math.pi * 0.5, 4, 'Y')
    elif axis_index == 1:
        rot = Matrix.Rotation(-math.pi * 0.5, 4, 'X')
    else:
        rot = Matrix.Identity(4)

    bm = bmesh.new()
    try:
        # Build capsule along local Z: bottom pole, bottom hemisphere rings,
        # top hemisphere rings, top pole.
        rings = max(2, int(rings))
        segments = max(6, int(segments))

        bottom_pole = bm.verts.new((0.0, 0.0, -(half_h + radius)))
        top_pole = bm.verts.new((0.0, 0.0, half_h + radius))

        ring_loops = []
        # Bottom hemisphere (from just above bottom pole up to equator at -half_h)
        for i in range(1, rings + 1):
            theta = (math.pi * 0.5) * (i / float(rings))  # 0 at pole, pi/2 at equator
            r = radius * math.sin(theta)
            z = -half_h - radius * math.cos(theta)
            ring_loops.append(
                [
                    bm.verts.new(
                        (
                            r * math.cos(2.0 * math.pi * j / segments),
                            r * math.sin(2.0 * math.pi * j / segments),
                            z,
                        )
                    )
                    for j in range(segments)
                ]
            )
        # Top hemisphere (from equator at +half_h up to just below top pole)
        for i in range(0, rings):
            theta = (math.pi * 0.5) * (i / float(rings))  # 0 at equator, pi/2 at pole
            r = radius * math.cos(theta)
            z = half_h + radius * math.sin(theta)
            ring_loops.append(
                [
                    bm.verts.new(
                        (
                            r * math.cos(2.0 * math.pi * j / segments),
                            r * math.sin(2.0 * math.pi * j / segments),
                            z,
                        )
                    )
                    for j in range(segments)
                ]
            )

        # Bottom cap triangles
        first_ring = ring_loops[0]
        for j in range(segments):
            jn = (j + 1) % segments
            bm.faces.new((bottom_pole, first_ring[jn], first_ring[j]))

        # Quads between consecutive rings (covers lower cap, cylinder body, upper cap)
        for r_idx in range(len(ring_loops) - 1):
            lower = ring_loops[r_idx]
            upper = ring_loops[r_idx + 1]
            for j in range(segments):
                jn = (j + 1) % segments
                bm.faces.new((lower[j], lower[jn], upper[jn], upper[j]))

        # Top cap triangles
        last_ring = ring_loops[-1]
        for j in range(segments):
            jn = (j + 1) % segments
            bm.faces.new((last_ring[j], last_ring[jn], top_pole))

        xform = Matrix.Translation(Vector(center)) @ rot
        bmesh.ops.transform(bm, matrix=xform, verts=bm.verts)
        return _finalize_bmesh(bm, name)
    finally:
        bm.free()


def build_convex_hull_mesh(name, local_points, margin=0.0):
    pts = [Vector(p) for p in local_points]
    if len(pts) < 4:
        return build_box_mesh(name, local_points, margin=margin)

    bm = bmesh.new()
    try:
        for pt in pts:
            bm.verts.new(pt)
        bm.verts.ensure_lookup_table()
        bmesh.ops.convex_hull(bm, input=bm.verts, use_existing_faces=False)
        unused = [v for v in bm.verts if not v.link_faces]
        if unused:
            bmesh.ops.delete(bm, geom=unused, context='VERTS')
        if not bm.faces:
            bm.free()
            return build_box_mesh(name, local_points, margin=margin)

        if abs(margin) > 1e-6:
            centroid = sum((v.co for v in bm.verts), Vector((0.0, 0.0, 0.0))) / float(len(bm.verts))
            for v in bm.verts:
                direction = v.co - centroid
                if direction.length > 1e-6:
                    v.co = v.co + direction.normalized() * margin

        return _finalize_bmesh(bm, name)
    finally:
        bm.free()


_BUILDERS = {
    "UBX_": build_box_mesh,
    "USP_": build_sphere_mesh,
    "UCP_": build_capsule_mesh,
    "UCX_": build_convex_hull_mesh,
}


def _create_collision_from_local_points(target, local_points, prefix, margin=0.0):
    builder = _BUILDERS.get(prefix)
    if builder is None:
        raise ValueError("Unsupported collision prefix: {!r}".format(prefix))
    col_name = utils.next_collision_name(prefix, target.name, bpy.data.objects.keys())
    mesh = builder(col_name, local_points, margin=margin)
    col_obj = bpy.data.objects.new(col_name, mesh)
    col_obj.matrix_world = target.matrix_world.copy()
    setup_collision_object(col_obj, target)
    return col_obj


def generate_collision_for_object(context, target, prefix, margin=0.0, world_align=False):
    depsgraph = context.evaluated_depsgraph_get()
    world_points = extract_world_vertices(target, depsgraph)
    if not world_points:
        raise ValueError("Mesh '{}' has no vertices".format(target.name))
    if world_align:
        # Compute bounds in world space then create object with identity rotation relative to world.
        col_name = utils.next_collision_name(prefix, target.name, bpy.data.objects.keys())
        builder = _BUILDERS[prefix]
        mesh = builder(col_name, world_points, margin=margin)
        col_obj = bpy.data.objects.new(col_name, mesh)
        col_obj.matrix_world = Matrix.Identity(4)
        setup_collision_object(col_obj, target)
        return col_obj
    local_points = _to_target_local(world_points, target)
    return _create_collision_from_local_points(target, local_points, prefix, margin=margin)


def generate_combined_collision(context, targets, active_target, prefix, margin=0.0):
    depsgraph = context.evaluated_depsgraph_get()
    all_world = []
    for obj in targets:
        all_world.extend(extract_world_vertices(obj, depsgraph))
    if not all_world:
        raise ValueError("Selected meshes have no vertices")
    local_points = _to_target_local(all_world, active_target)
    return _create_collision_from_local_points(active_target, local_points, prefix, margin=margin)


def generate_collision_from_edit_selection(context, target, prefix, margin=0.0):
    local_points = extract_edit_selected_local_vertices(target)
    if not local_points:
        raise ValueError("Select at least one vertex, edge, or face in Edit Mode")
    return _create_collision_from_local_points(target, local_points, prefix, margin=margin)


def convert_meshes_to_collision(context, target, meshes_to_convert, prefix):
    converted = []
    for mesh_obj in meshes_to_convert:
        new_name = utils.next_collision_name(prefix, target.name, bpy.data.objects.keys())
        mesh_obj.name = new_name
        if mesh_obj.data is not None:
            mesh_obj.data.name = new_name
        setup_collision_object(mesh_obj, target)
        converted.append(mesh_obj)
    return converted
