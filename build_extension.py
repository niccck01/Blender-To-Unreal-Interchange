"""Build an installable Blender extension zip from this folder."""

import pathlib
import shutil
import tomllib
import zipfile

ROOT = pathlib.Path(__file__).resolve().parent
PACKAGE = "unreal_interchange"
BUILD = ROOT / "build"
DIST = ROOT / "dist"

FILES = [
    "__init__.py",
    "blender_manifest.toml",
    "bridge_source.py",
    "exporter.py",
    "operators.py",
    "prefs.py",
    "properties.py",
    "remote.py",
    "ui.py",
    "utils.py",
    "README.md",
]


def _manifest_version():
    with open(ROOT / "blender_manifest.toml", "rb") as handle:
        data = tomllib.load(handle)
    return data["version"]


def build():
    version = _manifest_version()
    package_dir = BUILD / PACKAGE
    if package_dir.exists():
        shutil.rmtree(package_dir)
    package_dir.mkdir(parents=True)

    for name in FILES:
        source = ROOT / name
        if not source.exists():
            raise SystemExit("Missing file: {}".format(source))
        shutil.copy2(source, package_dir / name)

    DIST.mkdir(exist_ok=True)
    archive = DIST / "{}-{}.zip".format(PACKAGE, version)
    with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED) as bundle:
        for path in sorted(package_dir.rglob("*")):
            if path.is_file():
                bundle.write(path, path.relative_to(BUILD))
    print("Built {}".format(archive))


if __name__ == "__main__":
    build()
