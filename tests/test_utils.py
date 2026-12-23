import importlib
import os
import sys
import tempfile
import types
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _ensure_package():
    if "tame_toolkit" not in sys.modules:
        pkg = types.ModuleType("tame_toolkit")
        pkg.__path__ = [ROOT]
        sys.modules["tame_toolkit"] = pkg
    if "tame_toolkit.interchange" not in sys.modules:
        sub = types.ModuleType("tame_toolkit.interchange")
        sub.__path__ = [os.path.join(ROOT, "interchange")]
        sys.modules["tame_toolkit.interchange"] = sub


_ensure_package()
utils = importlib.import_module("tame_toolkit.interchange.utils")


class TestUtils(unittest.TestCase):
    def test_sanitize_asset_name(self):
        self.assertEqual(utils.sanitize_asset_name("Tree-01 (High)"), "Tree_01_High")
        self.assertEqual(utils.sanitize_asset_name("123Mesh"), "_123Mesh")
        self.assertEqual(utils.sanitize_asset_name("___"), "Unnamed")
        self.assertEqual(utils.sanitize_asset_name(""), "Unnamed")

    def test_asset_name_prefix_dedup(self):
        self.assertEqual(utils.asset_name("Chair", "STATIC_MESH", True), "SM_Chair")
        self.assertEqual(utils.asset_name("SM_Chair", "STATIC_MESH", True), "SM_Chair")
        self.assertEqual(utils.asset_name("Chair", "STATIC_MESH", False), "Chair")
        self.assertEqual(
            utils.asset_name("Chair", "STATIC_MESH", True, override="Custom"),
            "SM_Custom",
        )

    def test_unique_asset_name(self):
        used = set()
        self.assertEqual(utils.unique_asset_name("SM_Box", used), "SM_Box")
        self.assertEqual(utils.unique_asset_name("SM_Box", used), "SM_Box_2")
        self.assertEqual(utils.unique_asset_name("sm_box", used), "sm_box_3")

    def test_normalize_engine_path(self):
        self.assertEqual(utils.normalize_engine_path("/Game/Props"), "/Game/Props")
        self.assertEqual(utils.normalize_engine_path("game\\Props\\"), "/Game/Props")
        self.assertEqual(utils.normalize_engine_path("/Content/Props"), "/Game/Props")
        self.assertEqual(utils.normalize_engine_path("/Content"), "/Game")
        self.assertEqual(utils.normalize_engine_path("/MyPlugin/Props"), "/MyPlugin/Props")
        self.assertEqual(utils.normalize_engine_path("MyPlugin/Sub/"), "/MyPlugin/Sub")

        for bad in ("", "   ", "/", "/Game/../Secret", "/Game/Bad:Name"):
            with self.assertRaises(ValueError):
                utils.normalize_engine_path(bad)

    def test_engine_path_from_folder_project_and_plugins(self):
        with tempfile.TemporaryDirectory() as tmp:
            content_props = os.path.join(tmp, "Content", "Props", "Trees")
            plugin_props = os.path.join(tmp, "Plugins", "MyPlugin", "Content", "Meshes")
            nested_plugin = os.path.join(
                tmp, "Plugins", "Group", "SubPlugin", "Content", "Env"
            )
            outside = os.path.join(tmp, "Source", "Raw")
            for path in (content_props, plugin_props, nested_plugin, outside):
                os.makedirs(path, exist_ok=True)

            self.assertEqual(
                utils.engine_path_from_folder(content_props, project_root=tmp),
                "/Game/Props/Trees",
            )
            self.assertEqual(
                utils.engine_path_from_folder(
                    os.path.join(tmp, "Content"), project_root=tmp
                ),
                "/Game",
            )
            self.assertEqual(
                utils.engine_path_from_folder(plugin_props, project_root=tmp),
                "/MyPlugin/Meshes",
            )
            self.assertEqual(
                utils.engine_path_from_folder(nested_plugin, project_root=tmp),
                "/SubPlugin/Env",
            )
            self.assertEqual(
                utils.engine_path_from_folder(plugin_props),
                "/MyPlugin/Meshes",
            )
            self.assertEqual(
                utils.engine_path_from_folder(content_props),
                "/Game/Props/Trees",
            )
            with self.assertRaises(ValueError):
                utils.engine_path_from_folder(outside, project_root=tmp)

    def test_engine_folder_hint(self):
        with tempfile.TemporaryDirectory() as tmp:
            content_props = os.path.join(tmp, "Content", "Props")
            plugin_content = os.path.join(tmp, "Plugins", "MyPlugin", "Content")
            plugin_meshes = os.path.join(plugin_content, "Meshes")
            os.makedirs(content_props, exist_ok=True)
            os.makedirs(plugin_meshes, exist_ok=True)

            self.assertEqual(
                utils.engine_folder_hint("/Game/Props", project_root=tmp),
                content_props,
            )
            self.assertEqual(
                utils.engine_folder_hint("/Game/Missing", project_root=tmp),
                os.path.join(tmp, "Content"),
            )
            self.assertEqual(
                utils.engine_folder_hint("/MyPlugin/Meshes", project_root=tmp),
                plugin_meshes,
            )
            self.assertEqual(
                utils.engine_folder_hint("/MyPlugin/Missing", project_root=tmp),
                plugin_content,
            )

    def test_is_within(self):
        with tempfile.TemporaryDirectory() as tmp:
            content = os.path.join(tmp, "Content")
            sub = os.path.join(content, "Props")
            sibling = os.path.join(tmp, "ContentExtra")
            os.makedirs(sub, exist_ok=True)
            os.makedirs(sibling, exist_ok=True)

            self.assertTrue(utils.is_within(content, content))
            self.assertTrue(utils.is_within(sub, content))
            self.assertFalse(utils.is_within(sibling, content))
            self.assertFalse(utils.is_within(tmp, content))

    def test_discover_fbx_presets(self):
        with tempfile.TemporaryDirectory() as tmp:
            dir_a = os.path.join(tmp, "a")
            dir_b = os.path.join(tmp, "b")
            os.makedirs(dir_a)
            os.makedirs(dir_b)
            z_file = os.path.join(dir_a, "Z_Unreal.py")
            a_file = os.path.join(dir_b, "A_Custom_Preset.py")
            skip_init = os.path.join(dir_a, "__init__.py")
            skip_dot = os.path.join(dir_a, ".hidden.py")
            skip_txt = os.path.join(dir_a, "notes.txt")
            for path in (z_file, a_file, skip_init, skip_dot, skip_txt):
                with open(path, "w", encoding="utf-8") as handle:
                    handle.write("")

            found = utils.discover_fbx_presets([dir_a, dir_b, dir_a])
            self.assertEqual(
                found,
                [
                    (a_file, "A Custom Preset"),
                    (z_file, "Z Unreal"),
                ],
            )

    def test_load_fbx_preset(self):
        with tempfile.TemporaryDirectory() as tmp:
            preset_path = os.path.join(tmp, "my_preset.py")
            with open(preset_path, "w", encoding="utf-8") as handle:
                handle.write(
                    "\n".join(
                        [
                            "import bpy",
                            "op = bpy.context.active_operator",
                            "op.global_scale = 2.5",
                            "op.axis_forward = '-Y'",
                            "op.use_triangles = True",
                            "op.use_selection = True",
                            "op.object_types = {'MESH', 'ARMATURE'}",
                            "op.empty_set = set()",
                            "op.ignored_expr = bpy.context.scene.name",
                            "bpy.context.active_operator.mesh_smooth_type = 'FACE'",
                        ]
                    )
                )

            values = utils.load_fbx_preset(preset_path)
            self.assertEqual(
                values,
                {
                    "global_scale": 2.5,
                    "axis_forward": "-Y",
                    "use_triangles": True,
                    "use_selection": True,
                    "object_types": {"MESH", "ARMATURE"},
                    "empty_set": set(),
                    "mesh_smooth_type": "FACE",
                },
            )

    def test_build_fbx_export_kwargs(self):
        base_options = {
            "export_scale": 1.0,
            "axis_forward": "-Z",
            "axis_up": "Y",
            "smoothing": "OFF",
            "triangulate": False,
            "generate_tangents": False,
        }

        default_kwargs = utils.build_fbx_export_kwargs(
            "out.fbx",
            "MyCol",
            dict(base_options, fbx_preset=utils.FBX_PRESET_DEFAULT),
        )
        self.assertEqual(default_kwargs["global_scale"], 1.0)
        self.assertEqual(default_kwargs["mesh_smooth_type"], "OFF")
        self.assertEqual(default_kwargs["collection"], "MyCol")
        self.assertEqual(default_kwargs["object_types"], {"MESH", "EMPTY"})
        self.assertEqual(default_kwargs["batch_mode"], "OFF")
        self.assertFalse(default_kwargs["use_selection"])

        with tempfile.TemporaryDirectory() as tmp:
            preset_path = os.path.join(tmp, "custom.py")
            with open(preset_path, "w", encoding="utf-8") as handle:
                handle.write(
                    "\n".join(
                        [
                            "import bpy",
                            "op = bpy.context.active_operator",
                            "op.global_scale = 0.01",
                            "op.axis_forward = 'X'",
                            "op.mesh_smooth_type = 'FACE'",
                            "op.use_triangles = True",
                            "op.unknown_future_key = 42",
                            "op.filepath = 'bad.fbx'",
                            "op.collection = 'OtherCol'",
                            "op.batch_mode = 'COLLECTION'",
                            "op.use_selection = True",
                            "op.use_visible = True",
                            "op.use_active_collection = True",
                            "op.object_types = {'CAMERA'}",
                            "op.check_existing = True",
                        ]
                    )
                )

            valid = {
                "filepath",
                "check_existing",
                "collection",
                "batch_mode",
                "use_selection",
                "use_visible",
                "use_active_collection",
                "object_types",
                "global_scale",
                "axis_forward",
                "axis_up",
                "mesh_smooth_type",
                "use_triangles",
                "use_tspace",
            }
            kwargs = utils.build_fbx_export_kwargs(
                "target.fbx",
                "TargetCol",
                dict(base_options, fbx_preset=preset_path),
                valid_keys=valid,
            )
            self.assertEqual(kwargs["global_scale"], 0.01)
            self.assertEqual(kwargs["axis_forward"], "X")
            self.assertEqual(kwargs["mesh_smooth_type"], "FACE")
            self.assertTrue(kwargs["use_triangles"])
            self.assertNotIn("unknown_future_key", kwargs)
            self.assertEqual(kwargs["filepath"], "target.fbx")
            self.assertEqual(kwargs["collection"], "TargetCol")
            self.assertEqual(kwargs["batch_mode"], "OFF")
            self.assertFalse(kwargs["use_selection"])
            self.assertFalse(kwargs["use_visible"])
            self.assertFalse(kwargs["use_active_collection"])
            self.assertEqual(kwargs["object_types"], {"MESH", "EMPTY"})
            self.assertFalse(kwargs["check_existing"])

            with self.assertRaises(RuntimeError):
                utils.build_fbx_export_kwargs(
                    "target.fbx",
                    "TargetCol",
                    dict(base_options, fbx_preset=os.path.join(tmp, "missing.py")),
                )

    def test_short_summary(self):
        self.assertEqual(utils.short_summary("/Game/Props"), "/Game/Props")
        self.assertEqual(
            utils.short_summary("/Game/Booze/Environment/Architectures/Meshes"),
            ".../Meshes",
        )
        self.assertEqual(
            utils.short_summary("/Game/Booze/Environment/Architectures/Meshes", max_chars=30),
            ".../Architectures/Meshes",
        )
        self.assertEqual(
            utils.short_summary("/Game/AVeryLongFolderNameThatDoesNotFit"),
            "...rNameThatDoesNotFit",
        )
        self.assertEqual(utils.short_summary("SM_AVeryVeryLongAssetName_01"), "SM_AVeryVeryLongAss...")

    def test_per_mesh_asset_names(self):
        self.assertEqual(
            utils.per_mesh_asset_names(["Chair", "Table", "SM_Lamp"], "STATIC_MESH", True),
            ["SM_Chair", "SM_Table", "SM_Lamp"],
        )
        self.assertEqual(
            utils.per_mesh_asset_names(["a b", "a-b"], "STATIC_MESH", False),
            ["a_b", "a_b_2"],
        )
        self.assertEqual(
            utils.per_mesh_asset_names(["Chair", "Table"], "STATIC_MESH", True, custom="Prop"),
            ["SM_Prop_01", "SM_Prop_02"],
        )
        self.assertEqual(
            utils.per_mesh_asset_names(["Chair"], "STATIC_MESH", True, custom="Hero Chair"),
            ["SM_Hero_Chair"],
        )
        self.assertEqual(
            utils.per_mesh_asset_names(["Chair"], "STATIC_MESH", False, custom="  "),
            ["Chair"],
        )

    def test_engine_label(self):
        self.assertEqual(utils.short_engine_version("5.9.0-41234+++UE5+Release-5.9"), "5.9")
        self.assertEqual(utils.short_engine_version("5.4"), "5.4")
        self.assertEqual(utils.short_engine_version(""), "")
        self.assertEqual(
            utils.engine_label("MyGame", "5.9.0-41234+++UE5+Release-5.9"), "MyGame - UE 5.9"
        )
        self.assertEqual(utils.engine_label("MyGame", ""), "MyGame")
        self.assertEqual(utils.engine_label("", "5.9.1"), "Unreal Project - UE 5.9")

    def test_collection_meshes(self):
        class _FakeObj:
            def __init__(self, name, obj_type):
                self.name = name
                self.type = obj_type

        mesh_a = _FakeObj("A", "MESH")
        mesh_b = _FakeObj("B", "MESH")
        mesh_outside = _FakeObj("Outside", "MESH")
        lamp = _FakeObj("Light", "LIGHT")
        col = types.SimpleNamespace(all_objects=[mesh_a, lamp, mesh_b])

        self.assertEqual(utils.collection_meshes(None), [])
        self.assertEqual(utils.collection_meshes(None, selected_only=True), [])
        self.assertEqual(
            utils.collection_meshes(col, selected_only=False),
            [mesh_a, mesh_b],
        )
        self.assertEqual(
            utils.collection_meshes(
                col, selected_only=True, selected_objects=[mesh_b, mesh_outside, lamp]
            ),
            [mesh_b],
        )
        self.assertEqual(
            utils.collection_meshes(
                col, selected_only=True, selected_objects=[mesh_outside]
            ),
            [],
        )

    def test_collision_and_socket_helpers(self):
        class _FakeObj:
            def __init__(self, name, obj_type):
                self.name = name
                self.type = obj_type

        mesh_a = _FakeObj("SM_Chair", "MESH")
        col_box = _FakeObj("UBX_SM_Chair_01", "MESH")
        col_hull = _FakeObj("UCX_SM_Chair_01", "MESH")
        col_cap = _FakeObj("ucp_chair_02", "MESH")
        sock = _FakeObj("SOCKET_Seat", "EMPTY")
        empty = _FakeObj("Helper", "EMPTY")

        self.assertTrue(utils.is_collision_object(col_box))
        self.assertTrue(utils.is_collision_object(col_hull))
        self.assertTrue(utils.is_collision_object(col_cap))
        self.assertFalse(utils.is_collision_object(mesh_a))
        self.assertFalse(utils.is_collision_object(sock))

        self.assertTrue(utils.is_socket_object(sock))
        self.assertFalse(utils.is_socket_object(empty))
        self.assertFalse(utils.is_socket_object(mesh_a))

        self.assertTrue(utils.matches_collision_target("UBX_Chair_01", "Chair"))
        self.assertTrue(utils.matches_collision_target("UCX_Chair", "Chair"))
        self.assertTrue(utils.matches_collision_target("USP_Chair_02.001", "Chair"))
        self.assertFalse(utils.matches_collision_target("UBX_Table_01", "Chair"))

        col = types.SimpleNamespace(all_objects=[mesh_a, col_box, col_hull, sock])
        self.assertEqual(utils.collection_meshes(col), [mesh_a])
        self.assertEqual(
            utils.collection_meshes(col, selected_only=True, selected_objects=[mesh_a, col_box]),
            [mesh_a],
        )

    def test_selected_empty_parent_export(self):
        class _FakeObj:
            def __init__(self, name, obj_type, parent=None):
                self.name = name
                self.type = obj_type
                self.parent = parent
                self.children_recursive = []
                if parent is not None:
                    p = parent
                    while p is not None:
                        p.children_recursive.append(self)
                        p = p.parent

        root_empty = _FakeObj("CrateGroup", "EMPTY")
        child_a = _FakeObj("Lid", "MESH", parent=root_empty)
        child_b = _FakeObj("Body", "MESH", parent=root_empty)
        col_box = _FakeObj("UBX_CrateGroup_01", "MESH", parent=root_empty)
        sock_empty = _FakeObj("SOCKET_Handle", "EMPTY", parent=child_a)
        standalone = _FakeObj("Barrel", "MESH")
        col = types.SimpleNamespace(
            all_objects=[root_empty, child_a, child_b, col_box, sock_empty, standalone]
        )

        # Selecting only the Empty expands to its child visual meshes (ignoring collider & socket)
        self.assertEqual(
            utils.collection_meshes(col, selected_only=True, selected_objects=[root_empty]),
            [child_a, child_b],
        )
        # Selecting a SOCKET_ empty does NOT pull in visual meshes
        self.assertEqual(
            utils.collection_meshes(col, selected_only=True, selected_objects=[sock_empty]),
            [],
        )
        # Batch items treat the selected Empty as a single export item even if child is also selected
        self.assertEqual(
            utils.collection_batch_items(
                col, selected_only=True, selected_objects=[root_empty, child_a, standalone]
            ),
            [root_empty, standalone],
        )
        # With selected_only=False, returns visual meshes normally
        self.assertEqual(
            utils.collection_batch_items(col, selected_only=False),
            [child_a, child_b, standalone],
        )


if __name__ == "__main__":
    unittest.main()
