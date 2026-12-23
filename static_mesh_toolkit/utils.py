"""Pure-Python naming and geometry helpers for Static Mesh Toolkit (no bpy required)."""

import colorsys
import math
import random
import re

COLLISION_PREFIXES = ("UBX_", "USP_", "UCP_", "UCX_")
SOCKET_PREFIX = "SOCKET_"
MATERIAL_PREFIX = "MI_"

_INVALID = re.compile(r"[^A-Za-z0-9_]+")
_REPEATED = re.compile(r"_{2,}")
_BLENDER_SUFFIX = re.compile(r"\.\d{3,}$")
_SM_PREFIX = re.compile(r"^SM_", re.IGNORECASE)
_MI_PREFIX = re.compile(r"^MI_", re.IGNORECASE)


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


def format_material_name(name, add_mi_prefix=True, existing_names=None):
    """Sanitize a material name, optionally enforcing MI_ prefix and uniqueness."""
    raw = strip_blender_suffix(name)
    if add_mi_prefix:
        raw = _MI_PREFIX.sub("", raw)
        base = sanitize_name(raw, fallback="Material")
        candidate = MATERIAL_PREFIX + base
    else:
        candidate = sanitize_name(raw, fallback="Material")

    if existing_names is None:
        return candidate
    taken = {str(n).lower() for n in existing_names}
    if candidate.lower() not in taken:
        return candidate
    index = 2
    while True:
        numbered = "{}_{:02d}".format(candidate, index)
        if numbered.lower() not in taken:
            return numbered
        index += 1


def generate_distinct_colors(count, seed=None):
    """Generate `count` distinct high-contrast RGBA colors using golden-ratio HSV steps."""
    count = int(count)
    if count <= 0:
        return []
    rng = random.Random(seed)
    hue = rng.random()
    golden_ratio = 0.618033988749895
    colors = []
    for _ in range(count):
        r, g, b = colorsys.hsv_to_rgb(hue, 0.78, 0.90)
        colors.append((r, g, b, 1.0))
        hue = (hue + golden_ratio) % 1.0
    return colors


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


def _vdot(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def _vcross(a, b):
    return (
        a[1] * b[2] - a[2] * b[1],
        a[2] * b[0] - a[0] * b[2],
        a[0] * b[1] - a[1] * b[0],
    )


def _vnorm(v):
    length = math.sqrt(_vdot(v, v))
    if length < 1e-9:
        return None
    inv = 1.0 / length
    return (v[0] * inv, v[1] * inv, v[2] * inv)


def _make_right_handed_basis(primary, secondary):
    ax = _vnorm(primary)
    if ax is None:
        return None
    dot = _vdot(secondary, ax)
    perp = (secondary[0] - dot * ax[0], secondary[1] - dot * ax[1], secondary[2] - dot * ax[2])
    ay = _vnorm(perp)
    if ay is None:
        return None
    az = _vnorm(_vcross(ax, ay))
    if az is None:
        return None
    return (ax, ay, az)


def _jacobi_eigen_3x3(cov):
    """Symmetric 3x3 Jacobi eigendecomposition returning orthonormal eigenvectors by descending eigenvalue."""
    a = [[cov[r][c] for c in range(3)] for r in range(3)]
    v = [[1.0 if r == c else 0.0 for c in range(3)] for r in range(3)]

    for _ in range(32):
        # Find largest off-diagonal element
        p, q = 0, 1
        max_val = abs(a[0][1])
        for r, c in ((0, 2), (1, 2)):
            val = abs(a[r][c])
            if val > max_val:
                max_val = val
                p, q = r, c
        if max_val < 1e-12:
            break

        diff = a[q][q] - a[p][p]
        if abs(a[p][q]) < abs(diff) * 1e-36:
            t = a[p][q] / diff
        else:
            phi = diff / (2.0 * a[p][q])
            t = 1.0 / (abs(phi) + math.sqrt(phi * phi + 1.0))
            if phi < 0.0:
                t = -t
        c = 1.0 / math.sqrt(1.0 + t * t)
        s = t * c
        tau = s / (1.0 + c)
        apq = a[p][q]
        a[p][q] = 0.0
        a[q][p] = 0.0
        a[p][p] -= t * apq
        a[q][q] += t * apq

        for r in range(3):
            if r != p and r != q:
                arp = a[r][p]
                arq = a[r][q]
                a[r][p] = arp - s * (arq + tau * arp)
                a[p][r] = a[r][p]
                a[r][q] = arq + s * (arp - tau * arq)
                a[q][r] = a[r][q]

        for r in range(3):
            vrp = v[r][p]
            vrq = v[r][q]
            v[r][p] = vrp - s * (vrq + tau * vrp)
            v[r][q] = vrq + s * (vrp - tau * vrq)

    pairs = [
        (a[i][i], _vnorm((v[0][i], v[1][i], v[2][i])) or (1.0 if i == 0 else 0.0, 1.0 if i == 1 else 0.0, 1.0 if i == 2 else 0.0))
        for i in range(3)
    ]
    pairs.sort(key=lambda item: item[0], reverse=True)
    return _make_right_handed_basis(pairs[0][1], pairs[1][1])


def _pca_basis(pts):
    n = float(len(pts))
    mx = sum(p[0] for p in pts) / n
    my = sum(p[1] for p in pts) / n
    mz = sum(p[2] for p in pts) / n
    cov = [[0.0, 0.0, 0.0], [0.0, 0.0, 0.0], [0.0, 0.0, 0.0]]
    for px, py, pz in pts:
        dx = px - mx
        dy = py - my
        dz = pz - mz
        cov[0][0] += dx * dx
        cov[0][1] += dx * dy
        cov[0][2] += dx * dz
        cov[1][1] += dy * dy
        cov[1][2] += dy * dz
        cov[2][2] += dz * dz
    cov[1][0] = cov[0][1]
    cov[2][0] = cov[0][2]
    cov[2][1] = cov[1][2]
    return _jacobi_eigen_3x3(cov)


def _basis_bbox_volume(pts, basis):
    ax, ay, az = basis
    min_x = min_y = min_z = float("inf")
    max_x = max_y = max_z = float("-inf")
    for p in pts:
        x = _vdot(p, ax)
        y = _vdot(p, ay)
        z = _vdot(p, az)
        if x < min_x:
            min_x = x
        if x > max_x:
            max_x = x
        if y < min_y:
            min_y = y
        if y > max_y:
            max_y = y
        if z < min_z:
            min_z = z
        if z > max_z:
            max_z = z
    return max(0.0, max_x - min_x) * max(0.0, max_y - min_y) * max(0.0, max_z - min_z)


def _canonicalize_basis(basis):
    """Orient a right-handed basis so Z is closest to world +Z and X is closest to world +X."""
    axes = list(basis)
    z_idx = max(range(3), key=lambda i: abs(axes[i][2]))
    az = axes[z_idx]
    if az[2] < 0.0:
        az = (-az[0], -az[1], -az[2])
    rem = [axes[i] for i in range(3) if i != z_idx]
    x_idx = max(range(2), key=lambda i: abs(rem[i][0]))
    ax = rem[x_idx]
    if ax[0] < 0.0:
        ax = (-ax[0], -ax[1], -ax[2])
    ay = _vnorm(_vcross(az, ax))
    if ay is None:
        return basis
    return (ax, ay, az)


def _cross_2d(o, a, b):
    return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])


def _convex_hull_2d(pts_2d):
    pts = sorted(set((float(p[0]), float(p[1])) for p in pts_2d))
    if len(pts) <= 2:
        return pts
    lower = []
    for p in pts:
        while len(lower) >= 2 and _cross_2d(lower[-2], lower[-1], p) <= 0.0:
            lower.pop()
        lower.append(p)
    upper = []
    for p in reversed(pts):
        while len(upper) >= 2 and _cross_2d(upper[-2], upper[-1], p) <= 0.0:
            upper.pop()
        upper.append(p)
    return lower[:-1] + upper[:-1]


def _best_2d_angle(pts_2d, extra_angles=()):
    """Return angle (radians) minimizing the 2D oriented bounding-box area."""
    hull = _convex_hull_2d(pts_2d)
    candidates = [0.0]
    if len(hull) >= 2:
        for i in range(len(hull)):
            p1 = hull[i]
            p2 = hull[(i + 1) % len(hull)]
            dx = p2[0] - p1[0]
            dy = p2[1] - p1[1]
            if dx * dx + dy * dy > 1e-12:
                candidates.append(math.atan2(dy, dx))
    candidates.extend(extra_angles)

    best_angle = 0.0
    best_area = float("inf")
    eval_pts = hull if hull else pts_2d
    for idx, angle in enumerate(candidates):
        ca = math.cos(angle)
        sa = math.sin(angle)
        min_u = min_v = float("inf")
        max_u = max_v = float("-inf")
        for px, py in eval_pts:
            u = px * ca + py * sa
            v = -px * sa + py * ca
            if u < min_u:
                min_u = u
            if u > max_u:
                max_u = u
            if v < min_v:
                min_v = v
            if v > max_v:
                max_v = v
        area = max(0.0, max_u - min_u) * max(0.0, max_v - min_v)
        if idx == 0 or area < best_area * (1.0 - 1e-6):
            best_area = area
            best_angle = angle
    return best_angle


def _single_axis_basis(pts, axis_idx, face_normals=None):
    """Build a right-handed basis rotating only around axis_idx (0=X, 1=Y, 2=Z)."""
    extra_angles = []
    if axis_idx == 2:
        pts_2d = [(p[0], p[1]) for p in pts]
        if face_normals:
            for n, _area in face_normals:
                if math.hypot(n[0], n[1]) > 1e-3:
                    extra_angles.append(math.atan2(n[1], n[0]))
        theta = _best_2d_angle(pts_2d, extra_angles)
        c, s = math.cos(theta), math.sin(theta)
        return ((c, s, 0.0), (-s, c, 0.0), (0.0, 0.0, 1.0))

    if axis_idx == 0:
        pts_2d = [(p[1], p[2]) for p in pts]
        if face_normals:
            for n, _area in face_normals:
                if math.hypot(n[1], n[2]) > 1e-3:
                    extra_angles.append(math.atan2(n[2], n[1]))
        theta = _best_2d_angle(pts_2d, extra_angles)
        c, s = math.cos(theta), math.sin(theta)
        return ((1.0, 0.0, 0.0), (0.0, c, s), (0.0, -s, c))

    # axis_idx == 1 (Y pitch)
    pts_2d = [(p[2], p[0]) for p in pts]
    if face_normals:
        for n, _area in face_normals:
            if math.hypot(n[2], n[0]) > 1e-3:
                extra_angles.append(math.atan2(n[0], n[2]))
    theta = _best_2d_angle(pts_2d, extra_angles)
    c, s = math.cos(theta), math.sin(theta)
    return ((c, 0.0, -s), (0.0, 1.0, 0.0), (s, 0.0, c))


def _basis_to_euler_xyz(basis):
    """Convert right-handed column basis (ax, ay, az) to Euler XYZ (rx, ry, rz) radians."""
    ax, ay, az = basis
    sin_ry = max(-1.0, min(1.0, -ax[2]))
    ry = math.asin(sin_ry)
    if abs(math.cos(ry)) > 1e-6:
        rx = math.atan2(ay[2], az[2])
        rz = math.atan2(ax[1], ax[0])
    else:
        rz = 0.0
        rx = math.atan2(ay[0] if sin_ry > 0.0 else -ay[0], ay[1])
    return (rx, ry, rz)


def _euler_xyz_to_basis(rx, ry, rz):
    """Build right-handed column basis (ax, ay, az) from Euler XYZ (rx, ry, rz) radians."""
    cx, sx = math.cos(rx), math.sin(rx)
    cy, sy = math.cos(ry), math.sin(ry)
    cz, sz = math.cos(rz), math.sin(rz)
    ax = (cz * cy, sz * cy, -sy)
    ay = (cz * sy * sx - sz * cx, sz * sy * sx + cz * cx, cy * sx)
    az = (cz * sy * cx + sz * sx, sz * sy * cx - cz * sx, cy * cx)
    return (ax, ay, az)


def compute_mesh_aligned_basis(points, face_normals=None, align_axes=(True, True, True)):
    """Return a right-handed orthonormal basis (ax, ay, az) tightly aligned to the mesh geometry.

    align_axes is a (X, Y, Z) boolean tuple controlling which rotation axes may align to the
    geometry; unchecked axes remain locked to World (0 degrees).
    """
    pts = _to_xyz(points)
    world_basis = ((1.0, 0.0, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0))
    flags = (bool(align_axes[0]), bool(align_axes[1]), bool(align_axes[2]))
    active = [i for i, enabled in enumerate(flags) if enabled]

    if not active:
        return world_basis
    if len(active) == 1:
        return _single_axis_basis(pts, active[0], face_normals)

    candidates = [world_basis]
    pca = _pca_basis(pts) if len(pts) >= 3 else None

    if face_normals:
        clusters = []  # [unit_normal, total_area]
        for raw_n, area in face_normals:
            if area <= 0.0:
                continue
            unit_n = _vnorm(raw_n)
            if unit_n is None:
                continue
            matched = False
            for entry in clusters:
                if abs(_vdot(entry[0], unit_n)) > 0.995:
                    entry[1] += float(area)
                    matched = True
                    break
            if not matched:
                clusters.append([unit_n, float(area)])

        clusters.sort(key=lambda item: item[1], reverse=True)
        top_clusters = [c[0] for c in clusters[:6]]

        for i, n1 in enumerate(top_clusters[:4]):
            paired = False
            for n2 in top_clusters[i + 1:]:
                if abs(_vdot(n1, n2)) < 0.15:
                    basis = _make_right_handed_basis(n1, n2)
                    if basis is not None:
                        candidates.append(basis)
                        paired = True
            if not paired and pca is not None:
                for p_axis in pca:
                    basis = _make_right_handed_basis(n1, p_axis)
                    if basis is not None:
                        candidates.append(basis)
                        break

    if pca is not None:
        candidates.append(pca)

    best_basis = world_basis
    best_vol = _basis_bbox_volume(pts, world_basis)
    for basis in candidates[1:]:
        vol = _basis_bbox_volume(pts, basis)
        if vol < best_vol * (1.0 - 1e-6):
            best_vol = vol
            best_basis = basis
    full_basis = _canonicalize_basis(best_basis)

    if len(active) == 3:
        return full_basis

    # 2 axes enabled: mask out the unchecked Euler axis and compare against 1-axis OBBs & World.
    rx, ry, rz = _basis_to_euler_xyz(full_basis)
    masked = _euler_xyz_to_basis(
        rx if flags[0] else 0.0,
        ry if flags[1] else 0.0,
        rz if flags[2] else 0.0,
    )
    constrained = [
        world_basis,
        masked,
        _single_axis_basis(pts, active[0], face_normals),
        _single_axis_basis(pts, active[1], face_normals),
    ]
    best_c = world_basis
    best_c_vol = _basis_bbox_volume(pts, world_basis)
    for basis in constrained[1:]:
        vol = _basis_bbox_volume(pts, basis)
        if vol < best_c_vol * (1.0 - 1e-6):
            best_c_vol = vol
            best_c = basis
    return best_c
