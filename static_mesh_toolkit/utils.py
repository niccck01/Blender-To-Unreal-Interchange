"""Pure-Python naming and geometry helpers for Static Mesh Toolkit (no bpy required)."""

import math
import re

COLLISION_PREFIXES = ("UBX_", "USP_", "UCP_", "UCX_")
SOCKET_PREFIX = "SOCKET_"

_INVALID = re.compile(r"[^A-Za-z0-9_]+")
_REPEATED = re.compile(r"_{2,}")
_BLENDER_SUFFIX = re.compile(r"\.\d{3,}$")
_SM_PREFIX = re.compile(r"^SM_", re.IGNORECASE)


def strip_blender_suffix(name):
    return _BLENDER_SUFFIX.sub("", name or "")


def sanitize_name(name, fallback="Unnamed"):
    cleaned = _INVALID.sub("_", name or "")
    cleaned = _REPEATED.sub("_", cleaned).strip("_")
    if not cleaned:
        cleaned = fallback
    if cleaned[0].isdigit():
        cleaned = "_" + cleaned
    return cleaned


def collision_prefix(name):
    upper = (name or "").upper()
    for prefix in COLLISION_PREFIXES:
        if upper.startswith(prefix):
            return prefix
    return ""


def is_collision_name(name):
    return bool(collision_prefix(name))


def is_socket_name(name):
    return (name or "").upper().startswith(SOCKET_PREFIX)


def next_collision_name(prefix, target_name, existing_names):
    """Return <prefix><target_name>_<NN> using the lowest unused 2-digit index."""
    norm_prefix = (prefix or "UCX_").upper()
    if norm_prefix not in COLLISION_PREFIXES:
        raise ValueError("Unsupported collision prefix: {!r}".format(prefix))
    base = sanitize_name(strip_blender_suffix(target_name), fallback="Mesh")
    taken = {str(name).lower() for name in (existing_names or ())}
    index = 1
    while True:
        candidate = "{}{}_{:02d}".format(norm_prefix, base, index)
        if candidate.lower() not in taken:
            return candidate
        index += 1


def socket_name_from_object(loose_name, existing_names):
    """Return SOCKET_<LooseName> (stripping leading SM_), unique against existing_names."""
    raw = strip_blender_suffix(loose_name)
    raw = _SM_PREFIX.sub("", raw)
    base = sanitize_name(raw, fallback="Socket")
    if base.upper().startswith(SOCKET_PREFIX):
        base = base[len(SOCKET_PREFIX):] or "Socket"
    candidate = SOCKET_PREFIX + base
    taken = {str(name).lower() for name in (existing_names or ())}
    if candidate.lower() not in taken:
        return candidate
    index = 2
    while True:
        numbered = "{}_{:02d}".format(candidate, index)
        if numbered.lower() not in taken:
            return numbered
        index += 1


def _to_xyz(points):
    pts = [(float(p[0]), float(p[1]), float(p[2])) for p in points]
    if not pts:
        raise ValueError("No vertices provided")
    return pts


def compute_bounds(points):
    """Return (min_vec, max_vec, center, extents) as 3-tuples of floats."""
    pts = _to_xyz(points)
    xs = [p[0] for p in pts]
    ys = [p[1] for p in pts]
    zs = [p[2] for p in pts]
    min_vec = (min(xs), min(ys), min(zs))
    max_vec = (max(xs), max(ys), max(zs))
    center = (
        (min_vec[0] + max_vec[0]) * 0.5,
        (min_vec[1] + max_vec[1]) * 0.5,
        (min_vec[2] + max_vec[2]) * 0.5,
    )
    extents = (
        max_vec[0] - min_vec[0],
        max_vec[1] - min_vec[1],
        max_vec[2] - min_vec[2],
    )
    return min_vec, max_vec, center, extents


def compute_bounding_sphere(points):
    """Return (center, radius) enclosing all given points."""
    pts = _to_xyz(points)
    _min_v, _max_v, center, _extents = compute_bounds(pts)
    cx, cy, cz = center
    radius = max(
        math.sqrt((p[0] - cx) ** 2 + (p[1] - cy) ** 2 + (p[2] - cz) ** 2)
        for p in pts
    )
    return center, radius


def compute_capsule_params(points):
    """Return (center, axis_index, radius, cylinder_height) along the longest bounding axis."""
    pts = _to_xyz(points)
    _min_v, _max_v, center, extents = compute_bounds(pts)
    axis_index = max((0, 1, 2), key=lambda i: extents[i])
    u, v = [i for i in (0, 1, 2) if i != axis_index]
    cu, cv = center[u], center[v]
    radius = max(math.hypot(p[u] - cu, p[v] - cv) for p in pts)
    total_length = extents[axis_index]
    cylinder_height = max(0.0, total_length - 2.0 * radius)
    return center, axis_index, radius, cylinder_height
