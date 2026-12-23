import hashlib
import json
import os
import pathlib
import sys
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import build_extension  # noqa: E402


class TestRepoBuild(unittest.TestCase):
    def test_build_repo_generates_valid_index_and_html(self):
        manifest = build_extension._load_manifest()
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = pathlib.Path(tmp)
            fake_zip = tmp_path / "tame_toolkit-1.0.0.zip"
            payload = b"fake-extension-zip-bytes"
            fake_zip.write_bytes(payload)

            repo_dir = tmp_path / "site"
            build_extension.build_repo(fake_zip, manifest, repo_dir)

            index_path = repo_dir / "index.json"
            html_path = repo_dir / "index.html"
            copied_zip = repo_dir / fake_zip.name
            self.assertTrue(index_path.is_file())
            self.assertTrue(html_path.is_file())
            self.assertTrue(copied_zip.is_file())

            data = json.loads(index_path.read_text(encoding="utf-8"))
            self.assertEqual(data["version"], "v1")
            self.assertEqual(data["blocklist"], [])
            self.assertEqual(data["assetlib_auth_method"], "PER_LIBRARY")
            self.assertEqual(len(data["data"]), 1)

            entry = data["data"][0]
            self.assertEqual(entry["id"], "tame_toolkit")
            self.assertEqual(entry["version"], manifest["version"])
            self.assertEqual(entry["archive_url"], "./tame_toolkit-1.0.0.zip")
            self.assertEqual(entry["archive_size"], len(payload))
            expected_hash = "sha256:" + hashlib.sha256(payload).hexdigest()
            self.assertEqual(entry["archive_hash"], expected_hash)
            self.assertLessEqual(len(entry["tagline"]), 64)

            html_text = html_path.read_text(encoding="utf-8")
            self.assertIn("Tame Toolkit", html_text)
            self.assertIn("./index.json", html_text)


if __name__ == "__main__":
    unittest.main()
