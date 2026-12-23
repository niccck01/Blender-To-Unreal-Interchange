"""Build an installable Blender extension zip for Tame Toolkit."""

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


def _manifest_version():
    with open(ROOT / "blender_manifest.toml", "rb") as handle:
        data = tomllib.load(handle)
    return data["version"]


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


def build():
    version = _manifest_version()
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


if __name__ == "__main__":
    build()
