import importlib
import math
import os
import sys
import types
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if "tame_toolkit" not in sys.modules:
    pkg = types.ModuleType("tame_toolkit")
    pkg.__path__ = [ROOT]
    sys.modules["tame_toolkit"] = pkg
if "tame_toolkit.static_mesh_toolkit" not in sys.modules:
    sub = types.ModuleType("tame_toolkit.static_mesh_toolkit")
    sub.__path__ = [os.path.join(ROOT, "static_mesh_toolkit")]
    sys.modules["tame_toolkit.static_mesh_toolkit"] = sub

sm_utils = importlib.import_module("tame_toolkit.static_mesh_toolkit.utils")


class TestStaticMeshToolkitUtils(unittest.TestCase):
    def test_next_collision_name(self):
        self.assertEqual(sm_utils.next_collision_name("UBX_", "Crate", []), "UBX_Crate_01")
        self.assertEqual(
            sm_utils.next_collision_name("ubx_", "Crate", ["UBX_Crate_01"]),
            "UBX_Crate_02",
        )
        # Reuses lowest gap
        self.assertEqual(
            sm_utils.next_collision_name("UCX_", "Crate.001", ["ucx_crate_01", "UCX_Crate_03"]),
            "UCX_Crate_02",
        )
        with self.assertRaises(ValueError):
            sm_utils.next_collision_name("BAD_", "Crate", [])

    def test_socket_name_from_object(self):
        self.assertEqual(sm_utils.socket_name_from_object("SM_DoorHandle", []), "SOCKET_DoorHandle")
        self.assertEqual(sm_utils.socket_name_from_object("sm_wheel.001", []), "SOCKET_wheel")
        self.assertEqual(sm_utils.socket_name_from_object("Lamp-Shade", []), "SOCKET_Lamp_Shade")
        self.assertEqual(
            sm_utils.socket_name_from_object("SM_DoorHandle", ["SOCKET_DoorHandle"]),
            "SOCKET_DoorHandle_02",
        )
        self.assertEqual(
            sm_utils.socket_name_from_object(
                "SM_DoorHandle", ["socket_doorhandle", "SOCKET_DoorHandle_02"]
            ),
            "SOCKET_DoorHandle_03",
        )
        self.assertEqual(sm_utils.socket_name_from_object("SOCKET_Custom", []), "SOCKET_Custom")

    def test_compute_bounds(self):
        pts = [(-1.0, 2.0, -3.0), (3.0, 6.0, 1.0)]
        min_v, max_v, center, extents = sm_utils.compute_bounds(pts)
        self.assertEqual(min_v, (-1.0, 2.0, -3.0))
        self.assertEqual(max_v, (3.0, 6.0, 1.0))
        self.assertEqual(center, (1.0, 4.0, -1.0))
        self.assertEqual(extents, (4.0, 4.0, 4.0))
        with self.assertRaises(ValueError):
            sm_utils.compute_bounds([])

    def test_compute_bounding_sphere(self):
        pts = [(-2.0, 0.0, 0.0), (2.0, 0.0, 0.0), (0.0, 1.0, 0.0), (0.0, -1.0, 0.0)]
        center, radius = sm_utils.compute_bounding_sphere(pts)
        self.assertEqual(center, (0.0, 0.0, 0.0))
        self.assertAlmostEqual(radius, 2.0)

    def test_compute_capsule_params(self):
        pts = [
            (-1.0, -1.0, -5.0),
            (1.0, 1.0, -5.0),
            (-1.0, 1.0, 5.0),
            (1.0, -1.0, 5.0),
        ]
        center, axis, radius, cyl_h = sm_utils.compute_capsule_params(pts)
        self.assertEqual(center, (0.0, 0.0, 0.0))
        self.assertEqual(axis, 2)  # Z is longest
        self.assertAlmostEqual(radius, math.sqrt(2.0))
        self.assertAlmostEqual(cyl_h, 10.0 - 2.0 * math.sqrt(2.0))

        # Horizontal along X
        pts_x = [(-4.0, -0.5, 0.0), (4.0, 0.5, 0.0)]
        _c, axis_x, rad_x, _h = sm_utils.compute_capsule_params(pts_x)
        self.assertEqual(axis_x, 0)
        self.assertAlmostEqual(rad_x, 0.5)

    def test_format_material_name(self):
        self.assertEqual(sm_utils.format_material_name("Wood", True), "MI_Wood")
        self.assertEqual(sm_utils.format_material_name("mi_wood.001", True), "MI_wood")
        self.assertEqual(sm_utils.format_material_name("Wood Plank", True), "MI_Wood_Plank")
        self.assertEqual(sm_utils.format_material_name("Wood", False), "Wood")
        self.assertEqual(
            sm_utils.format_material_name("Wood", True, existing_names=["MI_Wood"]),
            "MI_Wood_02",
        )
        self.assertEqual(
            sm_utils.format_material_name(
                "MI_Wood", True, existing_names=["mi_wood", "MI_Wood_02"]
            ),
            "MI_Wood_03",
        )
        self.assertEqual(sm_utils.format_material_name("   ", True), "MI_Material")

    def test_generate_distinct_colors(self):
        self.assertEqual(sm_utils.generate_distinct_colors(0), [])
        colors = sm_utils.generate_distinct_colors(5, seed=42)
        self.assertEqual(len(colors), 5)
        for r, g, b, a in colors:
            self.assertTrue(0.0 <= r <= 1.0)
            self.assertTrue(0.0 <= g <= 1.0)
            self.assertTrue(0.0 <= b <= 1.0)
            self.assertEqual(a, 1.0)
        # All colors are distinct
        self.assertEqual(len({(round(c[0], 4), round(c[1], 4), round(c[2], 4)) for c in colors}), 5)
        # Different seed produces different colors
        other = sm_utils.generate_distinct_colors(5, seed=99)
        self.assertNotEqual(colors[0], other[0])

    def test_compute_mesh_aligned_basis(self):
        # Rectangular plank (4 x 1 x 0.5) rotated 35 deg around Z in raw vertex coords
        angle = math.radians(35.0)
        ca, sa = math.cos(angle), math.sin(angle)
        local_corners = [
            (sx * 2.0, sy * 0.5, sz * 0.25)
            for sx in (-1.0, 1.0)
            for sy in (-1.0, 1.0)
            for sz in (-1.0, 1.0)
        ]
        rotated_corners = [(x * ca - y * sa, x * sa + y * ca, z) for x, y, z in local_corners]
        normals = [
            ((ca, sa, 0.0), 0.5),
            ((-sa, ca, 0.0), 2.0),
            ((0.0, 0.0, 1.0), 4.0),
        ]

        basis = sm_utils.compute_mesh_aligned_basis(rotated_corners, normals)
        obb_vol = sm_utils._basis_bbox_volume(rotated_corners, basis)
        world_vol = sm_utils._basis_bbox_volume(
            rotated_corners, ((1.0, 0.0, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0))
        )
        self.assertAlmostEqual(obb_vol, 2.0, places=5)
        self.assertLess(obb_vol, world_vol * 0.7)

        # Axis-aligned cube keeps exact volume 8.0 and orthonormal right-handed basis
        cube = [
            (sx, sy, sz)
            for sx in (-1.0, 1.0)
            for sy in (-1.0, 1.0)
            for sz in (-1.0, 1.0)
        ]
        c_basis = sm_utils.compute_mesh_aligned_basis(cube)
        self.assertAlmostEqual(sm_utils._basis_bbox_volume(cube, c_basis), 8.0, places=5)
        ax, ay, az = c_basis
        self.assertAlmostEqual(sm_utils._vdot(ax, ay), 0.0, places=6)
        self.assertAlmostEqual(sm_utils._vdot(sm_utils._vcross(ax, ay), az), 1.0, places=6)

    def test_compute_mesh_aligned_basis_constrained_axes(self):
        # Plank (4 x 1 x 0.5) tilted 25 deg around X and yawed 35 deg around Z
        rx = math.radians(25.0)
        rz = math.radians(35.0)
        cx, sx = math.cos(rx), math.sin(rx)
        cz, sz = math.cos(rz), math.sin(rz)

        def rot(p):
            # Rx then Rz
            x1, y1, z1 = p[0], p[1] * cx - p[2] * sx, p[1] * sx + p[2] * cx
            return (x1 * cz - y1 * sz, x1 * sz + y1 * cz, z1)

        corners = [
            rot((a * 2.0, b * 0.5, c * 0.25))
            for a in (-1.0, 1.0)
            for b in (-1.0, 1.0)
            for c in (-1.0, 1.0)
        ]
        normals = [(rot((1.0, 0.0, 0.0)), 0.5), (rot((0.0, 1.0, 0.0)), 2.0), (rot((0.0, 0.0, 1.0)), 4.0)]

        # Z only (yaw): local Z stays exact World +Z, volume smaller than World AABB
        b_z = sm_utils.compute_mesh_aligned_basis(corners, normals, align_axes=(False, False, True))
        self.assertEqual(b_z[2], (0.0, 0.0, 1.0))
        vol_z = sm_utils._basis_bbox_volume(corners, b_z)
        world_basis = ((1.0, 0.0, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0))
        vol_w = sm_utils._basis_bbox_volume(corners, world_basis)
        self.assertLess(vol_z, vol_w * 0.75)

        # No axes selected -> exact World basis
        self.assertEqual(
            sm_utils.compute_mesh_aligned_basis(corners, normals, align_axes=(False, False, False)),
            world_basis,
        )

        # All 3 axes -> exact 3D plank volume 2.0
        b_all = sm_utils.compute_mesh_aligned_basis(corners, normals, align_axes=(True, True, True))
        self.assertAlmostEqual(sm_utils._basis_bbox_volume(corners, b_all), 2.0, places=5)

        # 2 axes (X, Z) keeps Y Euler angle at 0 and stays right-handed
        b_xz = sm_utils.compute_mesh_aligned_basis(corners, normals, align_axes=(True, False, True))
        self.assertAlmostEqual(sm_utils._vdot(sm_utils._vcross(b_xz[0], b_xz[1]), b_xz[2]), 1.0, places=6)
        self.assertLess(sm_utils._basis_bbox_volume(corners, b_xz), vol_w)


if __name__ == "__main__":
    unittest.main()
