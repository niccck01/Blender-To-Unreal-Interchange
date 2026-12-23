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
    world_points, _normals = extract_world_geometry(obj, depsgraph)
    return world_points


def extract_world_geometry(obj, depsgraph):
    """Return (world_points, world_face_normals) from the evaluated mesh."""
    eval_obj = obj.evaluated_get(depsgraph)
    mesh = eval_obj.to_mesh()
    try:
        mat = eval_obj.matrix_world
        m3 = mat.to_3x3()
        try:
            normal_mat = m3.inverted().transposed()
        except ValueError:
            normal_mat = m3
        verts = mesh.vertices
        world_points = [mat @ v.co for v in verts]
        world_normals = []
        for poly in mesh.polygons:
            n = normal_mat @ poly.normal
            if n.length > 1e-9:
                v_idx = poly.vertices
                area = poly.area
                if len(v_idx) >= 3:
                    p0 = world_points[v_idx[0]]
                    p1 = world_points[v_idx[1]]
                    p2 = world_points[v_idx[2]]
                    edge_area = (p1 - p0).cross(p2 - p0).length * 0.5
                    if edge_area > 0.0:
                        area = edge_area
                world_normals.append((n.normalized(), area))
        return world_points, world_normals
    finally:
        eval_obj.to_mesh_clear()


def extract_edit_selected_local_vertices(obj):
    bm = bmesh.from_edit_mesh(obj.data)
    return [v.co.copy() for v in bm.verts if v.select]


def extract_edit_selected_world_geometry(obj):
    """Return (world_points, world_face_normals) for selected vertices/faces in Edit Mode."""
    bm = bmesh.from_edit_mesh(obj.data)
    mat = obj.matrix_world
    m3 = mat.to_3x3()
    try:
        normal_mat = m3.inverted().transposed()
    except ValueError:
        normal_mat = m3
    world_points = [mat @ v.co for v in bm.verts if v.select]
    world_normals = []
    for f in bm.faces:
        if f.select:
            n = normal_mat @ f.normal
            if n.length > 1e-9:
                f_verts = f.verts
                area = f.calc_area()
                if len(f_verts) >= 3:
                    p0 = mat @ f_verts[0].co
                    p1 = mat @ f_verts[1].co
                    p2 = mat @ f_verts[2].co
                    edge_area = (p1 - p0).cross(p2 - p0).length * 0.5
                    if edge_area > 0.0:
                        area = edge_area
                world_normals.append((n.normalized(), area))
    return world_points, world_normals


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


def _basis_to_matrix4(basis):
    if basis is None:
        return Matrix.Identity(4)
    ax, ay, az = basis
    return Matrix(
        (
            (ax[0], ay[0], az[0], 0.0),
            (ax[1], ay[1], az[1], 0.0),
            (ax[2], ay[2], az[2], 0.0),
            (0.0, 0.0, 0.0, 1.0),
        )
    )


def _create_oriented_collision(active_target, world_points, prefix, margin=0.0, basis=None):
    builder = _BUILDERS.get(prefix)
    if builder is None:
        raise ValueError("Unsupported collision prefix: {!r}".format(prefix))

    rot_mat = _basis_to_matrix4(basis)
    rot_inv = rot_mat.transposed()
    frame_pts = [rot_inv @ Vector(pt) for pt in world_points]
    _min_v, _max_v, local_center, _extents = utils.compute_bounds(frame_pts)
    center_vec = Vector(local_center)
    centered_pts = [pt - center_vec for pt in frame_pts]

    col_name = utils.next_collision_name(prefix, active_target.name, bpy.data.objects.keys())
    mesh = builder(col_name, centered_pts, margin=margin)
    col_obj = bpy.data.objects.new(col_name, mesh)
    world_center = rot_mat @ center_vec
    col_obj.matrix_world = Matrix.Translation(world_center) @ rot_mat
    setup_collision_object(col_obj, active_target)
    return col_obj


def generate_collision_for_object(
    context, target, prefix, margin=0.0, world_align=False, align_axes=(True, True, True)
):
    depsgraph = context.evaluated_depsgraph_get()
    world_points, world_normals = extract_world_geometry(target, depsgraph)
    if not world_points:
        raise ValueError("Mesh '{}' has no vertices".format(target.name))
    basis = (
        None
        if world_align
        else utils.compute_mesh_aligned_basis(world_points, world_normals, align_axes=align_axes)
    )
    return _create_oriented_collision(target, world_points, prefix, margin=margin, basis=basis)


def generate_combined_collision(
    context,
    targets,
    active_target,
    prefix,
    margin=0.0,
    world_align=False,
    align_axes=(True, True, True),
):
    depsgraph = context.evaluated_depsgraph_get()
    all_world = []
    all_normals = []
    for obj in targets:
        pts, norms = extract_world_geometry(obj, depsgraph)
        all_world.extend(pts)
        all_normals.extend(norms)
    if not all_world:
        raise ValueError("Selected meshes have no vertices")
    basis = (
        None
        if world_align
        else utils.compute_mesh_aligned_basis(all_world, all_normals, align_axes=align_axes)
    )
    return _create_oriented_collision(active_target, all_world, prefix, margin=margin, basis=basis)


def generate_combined_collision_from_edit_selection(
    context,
    edit_objects,
    active_target,
    prefix,
    margin=0.0,
    world_align=False,
    align_axes=(True, True, True),
):
    all_world = []
    all_normals = []
    for obj in edit_objects:
        pts, norms = extract_edit_selected_world_geometry(obj)
        all_world.extend(pts)
        all_normals.extend(norms)
    if not all_world:
        raise ValueError("Select at least one vertex, edge, or face in Edit Mode")
    basis = (
        None
        if world_align
        else utils.compute_mesh_aligned_basis(all_world, all_normals, align_axes=align_axes)
    )
    return _create_oriented_collision(active_target, all_world, prefix, margin=margin, basis=basis)


def generate_collision_from_edit_selection(
    context, target, prefix, margin=0.0, world_align=False, align_axes=(True, True, True)
):
    world_points, world_normals = extract_edit_selected_world_geometry(target)
    if not world_points:
        raise ValueError("Select at least one vertex, edge, or face in Edit Mode")
    basis = (
        None
        if world_align
        else utils.compute_mesh_aligned_basis(world_points, world_normals, align_axes=align_axes)
    )
    return _create_oriented_collision(target, world_points, prefix, margin=margin, basis=basis)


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
