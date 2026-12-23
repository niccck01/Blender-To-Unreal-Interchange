"""Build an installable Blender extension zip (and optional static remote repo) for Tame Toolkit."""

import argparse
import hashlib
import html
import json
import pathlib
import shutil
import tomllib
import zipfile

ROOT = pathlib.Path(__file__).resolve().parent
PACKAGE = "tame_toolkit"
BUILD = ROOT / "build"
DIST = ROOT / "dist"

ROOT_FILES = [
    "__init__.py",
    "blender_manifest.toml",
    "prefs.py",
    "toolkit_ui.py",
    "README.md",
]

SUBPACKAGES = [
    "interchange",
    "static_mesh_toolkit",
]

_MANIFEST_KEYS = (
    "schema_version",
    "id",
    "name",
    "tagline",
    "version",
    "type",
    "maintainer",
    "license",
    "blender_version_min",
    "blender_version_max",
    "website",
    "copyright",
    "tags",
    "platforms",
    "permissions",
)


def _load_manifest():
    with open(ROOT / "blender_manifest.toml", "rb") as handle:
        return tomllib.load(handle)


def _copy_subpackage(name, dest_root):
    src_dir = ROOT / name
    if not src_dir.is_dir():
        raise SystemExit("Missing subpackage directory: {}".format(src_dir))
    for path in sorted(src_dir.rglob("*")):
        if "__pycache__" in path.parts or path.suffix == ".pyc":
            continue
        if path.is_file():
            rel = path.relative_to(ROOT)
            target = dest_root / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(path, target)


def _sha256_file(path):
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


def build_repo_index(manifest, archive_path):
    entry = {key: manifest[key] for key in _MANIFEST_KEYS if key in manifest}
    entry["archive_url"] = "./{}".format(archive_path.name)
    entry["archive_size"] = archive_path.stat().st_size
    entry["archive_hash"] = "sha256:{}".format(_sha256_file(archive_path))
    return {
        "version": "v1",
        "blocklist": [],
        "assetlib_auth_method": "PER_LIBRARY",
        "data": [entry],
    }


def _render_repo_html(manifest, archive_name):
    name = html.escape(str(manifest.get("name", PACKAGE)))
    version = html.escape(str(manifest.get("version", "")))
    tagline = html.escape(str(manifest.get("tagline", "")))
    min_blender = html.escape(str(manifest.get("blender_version_min", "")))
    zip_name = html.escape(archive_name)
    return """<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <title>{name} — Blender Extension Repository</title>
  <style>
    body {{ font-family: system-ui, sans-serif; max-width: 680px; margin: 3rem auto; padding: 0 1.25rem; background: #1e1e1e; color: #e6e6e6; line-height: 1.5; }}
    .card {{ background: #2a2a2a; border: 1px solid #3c3c3c; border-radius: 8px; padding: 1.25rem 1.5rem; margin-top: 1.25rem; }}
    code {{ background: #161616; padding: 0.15rem 0.4rem; border-radius: 4px; }}
    a {{ color: #6ea8fe; }}
    h1 {{ margin-bottom: 0.25rem; }}
    .muted {{ color: #a8a8a8; margin-top: 0; }}
  </style>
</head>
<body>
  <h1>{name}</h1>
  <p class="muted">{tagline}</p>
  <div class="card">
    <p><strong>Latest Version:</strong> {version} (Blender {min_blender}+)</p>
    <p><strong>Direct Download:</strong> <a href="./{zip_name}">{zip_name}</a></p>
    <p><strong>Remote Repository URL:</strong></p>
    <p><code id="repo-url">./index.json</code></p>
    <p class="muted">In Blender: Preferences &rarr; Get Extensions &rarr; Repositories &rarr; + Add Remote Repository, then paste the URL above.</p>
  </div>
  <script>
    document.getElementById("repo-url").textContent = new URL("./index.json", window.location.href).href;
  </script>
</body>
</html>
""".format(
        name=name,
        version=version,
        tagline=tagline,
        min_blender=min_blender,
        zip_name=zip_name,
    )


def build_repo(archive_path, manifest, repo_dir):
    repo_path = pathlib.Path(repo_dir)
    if repo_path.exists():
        shutil.rmtree(repo_path)
    repo_path.mkdir(parents=True)

    target_zip = repo_path / archive_path.name
    shutil.copy2(archive_path, target_zip)

    index_data = build_repo_index(manifest, target_zip)
    (repo_path / "index.json").write_text(
        json.dumps(index_data, indent=2) + "\n", encoding="utf-8"
    )
    (repo_path / "index.html").write_text(
        _render_repo_html(manifest, target_zip.name), encoding="utf-8"
    )
    print("Generated remote repository in {}".format(repo_path))


def build(repo_dir=None):
    manifest = _load_manifest()
    version = manifest["version"]
    package_dir = BUILD / PACKAGE
    if package_dir.exists():
        shutil.rmtree(package_dir)
    package_dir.mkdir(parents=True)

    for name in ROOT_FILES:
        source = ROOT / name
        if not source.exists():
            raise SystemExit("Missing file: {}".format(source))
        shutil.copy2(source, package_dir / name)

    for pkg in SUBPACKAGES:
        _copy_subpackage(pkg, package_dir)

    DIST.mkdir(exist_ok=True)
    archive = DIST / "{}-{}.zip".format(PACKAGE, version)
    with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED) as bundle:
        for path in sorted(package_dir.rglob("*")):
            if path.is_file():
                bundle.write(path, path.relative_to(BUILD))
    print("Built {}".format(archive))

    if repo_dir:
        build_repo(archive, manifest, repo_dir)
    return archive


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--repo",
        metavar="DIR",
        default=None,
        help="Also generate a Blender static remote repository (zip + index.json + index.html) in DIR",
    )
    args = parser.parse_args()
    build(repo_dir=args.repo)


if __name__ == "__main__":
    main()
