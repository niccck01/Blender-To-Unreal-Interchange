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


if __name__ == "__main__":
    unittest.main()
