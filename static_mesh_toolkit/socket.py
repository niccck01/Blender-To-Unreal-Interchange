"""Unreal-compatible SOCKET_ Empty generator."""

import bpy
from mathutils import Matrix

from . import utils


def is_socket_object(obj):
    return obj is not None and obj.type == 'EMPTY' and utils.is_socket_name(obj.name)


def get_object_sockets(target):
    if target is None:
        return []
    return [child for child in target.children_recursive if is_socket_object(child)]


def _link_to_target_collections(obj, target):
    collections = list(target.users_collection)
    if not collections:
        collections = [bpy.context.scene.collection]
    for col in collections:
        if obj.name not in col.objects:
            col.objects.link(obj)


def generate_sockets_from_selection(context, parent_mesh, loose_meshes, display_size=0.25):
    """Create SOCKET_<LooseName> Empties parented to parent_mesh at each loose mesh's origin/rotation."""
    created = []
    parent_inv = parent_mesh.matrix_world.inverted()
    for loose in loose_meshes:
        sock_name = utils.socket_name_from_object(loose.name, bpy.data.objects.keys())
        sock = bpy.data.objects.new(sock_name, None)
        sock.empty_display_type = 'ARROWS'
        sock.empty_display_size = float(display_size)
        _link_to_target_collections(sock, parent_mesh)

        loc, rot, _scale = loose.matrix_world.decompose()
        sock_world = Matrix.Translation(loc) @ rot.to_matrix().to_4x4()

        sock.parent = parent_mesh
        sock.matrix_parent_inverse = parent_inv
        sock.matrix_world = sock_world
        created.append(sock)
    return created
