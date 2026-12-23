import importlib
import json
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

remote = importlib.import_module("tame_toolkit.interchange.remote")


class TestRemote(unittest.TestCase):
    def test_message_structure(self):
        msg = remote._message("ping", "cid-1")
        self.assertEqual(msg["version"], remote.PROTOCOL_VERSION)
        self.assertEqual(msg["magic"], remote.PROTOCOL_MAGIC)
        self.assertEqual(msg["type"], "ping")
        self.assertEqual(msg["source"], "cid-1")
        self.assertNotIn("dest", msg)
        self.assertNotIn("data", msg)

        msg2 = remote._message("command", "cid-1", dest="node-2", data={"x": 1})
        self.assertEqual(msg2["dest"], "node-2")
        self.assertEqual(msg2["data"], {"x": 1})

    def test_pick_node(self):
        n1 = remote.Node("id1", {"project_name": ""})
        n2 = remote.Node("id2", {"project_name": "GameA"})
        n3 = remote.Node("id3", {"project_name": "GameB"})
        self.assertIs(remote.pick_node([n1, n2, n3], "__auto__"), n2)
        self.assertIs(remote.pick_node([n1, n2, n3], "id3"), n3)
        self.assertIs(remote.pick_node([n1], "__auto__"), n1)

    def test_command_session_decode_partial_and_concatenated(self):
        session = remote.CommandSession(remote.Node("id1", {}))
        first = json.dumps({"type": "command_result", "data": {"success": True, "result": "1"}})
        second = json.dumps({"type": "command_result", "data": {"success": True, "result": "2"}})

        session._buffer = "   " + first[:15]
        self.assertIsNone(session._decode())

        session._buffer += first[15:] + " \n " + second
        msg1 = session._decode()
        self.assertEqual(msg1["data"]["result"], "1")
        msg2 = session._decode()
        self.assertEqual(msg2["data"]["result"], "2")
        self.assertIsNone(session._decode())


if __name__ == "__main__":
    unittest.main()
