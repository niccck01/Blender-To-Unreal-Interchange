import importlib
import os
import sys
import types
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if "tame_toolkit" not in sys.modules:
    pkg = types.ModuleType("tame_toolkit")
    pkg.__path__ = [ROOT]
    sys.modules["tame_toolkit"] = pkg
if "tame_toolkit.interchange" not in sys.modules:
    sub = types.ModuleType("tame_toolkit.interchange")
    sub.__path__ = [os.path.join(ROOT, "interchange")]
    sys.modules["tame_toolkit.interchange"] = sub

bridge_source = importlib.import_module("tame_toolkit.interchange.bridge_source")


class _FakeStaticMesh:
    def __init__(self, name, path):
        self._name = name
        self._path = path

    def get_name(self):
        return self._name

    def get_path_name(self):
        return "{}.{}".format(self._path, self._name)


class _FakeTask:
    def __init__(self, objects, complete=True):
        self._objects = objects
        self._complete = complete

    def is_async_import_complete(self):
        return self._complete

    def get_objects(self):
        return list(self._objects)


class TestBridgeSource(unittest.TestCase):
    def setUp(self):
        self._prev_unreal = sys.modules.get("unreal")
        self.registered = []
        self.unregistered = []
        self.deleted = []
        self.renamed = []
        self.saved = []
        self.synced = []
        self.existing_assets = set()
        self._next_handle = 1

        fake = types.ModuleType("unreal")
        fake.StaticMesh = _FakeStaticMesh
        fake.log = lambda msg: None

        def register_cb(fn):
            handle = "handle_{}".format(self._next_handle)
            self._next_handle += 1
            self.registered.append((handle, fn))
            return handle

        def unregister_cb(handle):
            self.unregistered.append(handle)

        fake.register_slate_post_tick_callback = register_cb
        fake.unregister_slate_post_tick_callback = unregister_cb

        class _EditorAssetLibrary:
            @staticmethod
            def does_asset_exist(path):
                return path in self.existing_assets

            @staticmethod
            def delete_asset(path):
                self.deleted.append(path)
                self.existing_assets.discard(path)

            @staticmethod
            def rename_asset(src, dst):
                self.renamed.append((src, dst))
                self.existing_assets.discard(src)
                self.existing_assets.add(dst)

            @staticmethod
            def save_asset(path, only_if_is_dirty=False):
                self.saved.append(path)

            @staticmethod
            def sync_browser_to_objects(paths):
                self.synced.append(list(paths))

        fake.EditorAssetLibrary = _EditorAssetLibrary
        sys.modules["unreal"] = fake
        self.ns = {}
        exec(compile(bridge_source.SOURCE, "<bridge>", "exec"), self.ns)

    def tearDown(self):
        if self._prev_unreal is None:
            sys.modules.pop("unreal", None)
        else:
            sys.modules["unreal"] = self._prev_unreal

    def test_tick_unregisters_exact_handle_when_done(self):
        self.existing_assets.add("/Game/Props/SM_Tree")
        task = _FakeTask([_FakeStaticMesh("SM_Tree", "/Game/Props/SM_Tree")], complete=True)
        self.ns["_jobs"]["j1"] = {
            "state": "importing",
            "entries": [
                {
                    "task": task,
                    "dest_path": "/Game/Props",
                    "dest_name": "SM_Tree",
                    "state": "importing",
                    "asset_path": "",
                    "error": "",
                }
            ],
            "assets": [],
            "errors": [],
            "log": [],
            "started": 1e18,
            "replace": True,
            "save": True,
        }
        self.ns["_ensure_ticker"]()
        self.assertEqual(len(self.registered), 1)
        handle = self.registered[0][0]

        # First tick finalizes entry and completes job
        self.assertTrue(self.ns["_tick"](0.016))
        self.assertEqual(self.ns["_jobs"]["j1"]["state"], "done")
        # Second tick sees no pending jobs and unregisters the handle
        self.assertFalse(self.ns["_tick"](0.016))
        self.assertEqual(self.unregistered, [handle])
        self.assertIsNone(self.ns["_tick_handle"])

    def test_reload_unregisters_old_handle_and_preserves_jobs(self):
        self.ns["_jobs"]["j_pending"] = {
            "state": "importing",
            "entries": [],
            "assets": [],
            "errors": [],
            "log": [],
            "started": 1e18,
        }
        self.ns["_ensure_ticker"]()
        first_handle = self.registered[0][0]

        exec(compile(bridge_source.SOURCE, "<bridge>", "exec"), self.ns)
        self.assertIn(first_handle, self.unregistered)
        self.assertIn("j_pending", self.ns["_jobs"])
        self.assertEqual(len(self.registered), 2)

    def test_finalize_does_not_delete_existing_target_on_name_mismatch(self):
        self.existing_assets.add("/Game/Props/SM_Tree")
        self.existing_assets.add("/Game/Props/SM_Tree_Alt")
        job = {"log": [], "save": True, "replace": True}
        entry = {
            "task": _FakeTask([_FakeStaticMesh("SM_Tree_Alt", "/Game/Props/SM_Tree_Alt")]),
            "dest_path": "/Game/Props",
            "dest_name": "SM_Tree",
            "state": "importing",
            "asset_path": "",
            "error": "",
        }
        self.ns["_finalize_entry"](job, entry)
        self.assertEqual(self.deleted, [])
        self.assertEqual(self.renamed, [])
        self.assertEqual(entry["asset_path"], "/Game/Props/SM_Tree_Alt")
        self.assertTrue(any("already exists" in msg for msg in job["log"]))

    def test_finalize_renames_when_target_does_not_exist(self):
        self.existing_assets.add("/Game/Props/SM_Raw")
        job = {"log": [], "save": True, "replace": True}
        entry = {
            "task": _FakeTask([_FakeStaticMesh("SM_Raw", "/Game/Props/SM_Raw")]),
            "dest_path": "/Game/Props",
            "dest_name": "SM_Final",
            "state": "importing",
            "asset_path": "",
            "error": "",
        }
        self.ns["_finalize_entry"](job, entry)
        self.assertEqual(self.renamed, [("/Game/Props/SM_Raw", "/Game/Props/SM_Final")])
        self.assertEqual(entry["asset_path"], "/Game/Props/SM_Final")

    def test_complete_job_syncs_browser_once_with_all_assets(self):
        job = {
            "state": "importing",
            "entries": [
                {"state": "done", "asset_path": "/Game/Props/SM_A", "error": ""},
                {"state": "done", "asset_path": "/Game/Props/SM_B", "error": ""},
            ],
            "assets": [],
            "errors": [],
            "log": [],
        }
        self.ns["_complete_job"](job)
        self.assertEqual(self.synced, [["/Game/Props/SM_A", "/Game/Props/SM_B"]])


if __name__ == "__main__":
    unittest.main()
