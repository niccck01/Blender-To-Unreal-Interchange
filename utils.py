import os
import re

import bpy

PREFIXES = {
    "STATIC_MESH": "SM_",
}

_INVALID = re.compile(r"[^A-Za-z0-9_]+")
_REPEATED = re.compile(r"_{2,}")


def sanitize_asset_name(name, fallback="Unnamed"):
    cleaned = _INVALID.sub("_", name or "")
    cleaned = _REPEATED.sub("_", cleaned).strip("_")
    if not cleaned:
        cleaned = fallback
    if cleaned[0].isdigit():
        cleaned = "_" + cleaned
    return cleaned


def asset_name_parts(collection_name, asset_type, add_prefix, override=""):
    base = sanitize_asset_name(override) if override else sanitize_asset_name(collection_name)
    prefix = PREFIXES.get(asset_type, "") if add_prefix else ""
    if prefix and base.startswith(prefix):
        prefix = ""
    return prefix, base


def asset_name(collection_name, asset_type, add_prefix, override=""):
    prefix, base = asset_name_parts(collection_name, asset_type, add_prefix, override)
    return prefix + base


def normalize_engine_path(path):
    value = (path or "").strip().replace("\\", "/")
    if not value:
        value = "/Game/Interchange"
    if value.startswith("/Content/"):
        value = "/Game/" + value[len("/Content/"):]
    if not value.startswith("/"):
        value = "/" + value
    parts = []
    for part in value.split("/"):
        if part in ("", "."):
            continue
        if part == "..":
            raise ValueError("Engine path cannot contain '..'")
        parts.append(part)
    if not parts or parts[0].lower() != "game":
        raise ValueError("Engine path must start with /Game")
    return "/" + "/".join(parts)


def _fallback_export_folder():
    documents = os.path.join(os.path.expanduser("~"), "Documents")
    if os.path.isdir(documents):
        return documents
    return os.path.expanduser("~")


def resolve_source_dir(source_dir):
    folder = os.path.expanduser(bpy.path.abspath((source_dir or "//").strip()))
    if not folder:
        folder = _fallback_export_folder()
    elif not os.path.isabs(folder):
        base = os.path.expanduser(bpy.path.abspath("//")) or _fallback_export_folder()
        folder = os.path.join(base, folder)
    return folder


def unique_asset_name(name, used):
    candidate = name
    index = 2
    while candidate.lower() in used:
        candidate = "{}_{}".format(name, index)
        index += 1
    used.add(candidate.lower())
    return candidate


def engine_path_from_folder(folder, content_dir=""):
    folder = os.path.normpath(os.path.expanduser(folder or ""))
    if content_dir:
        content = os.path.normpath(content_dir)
        try:
            base = os.path.abspath(content).lower()
            if os.path.commonpath([os.path.abspath(folder).lower(), base]) == base:
                relative = os.path.relpath(folder, content)
                return "/Game" + ("" if relative == "." else "/" + relative.replace("\\", "/"))
        except ValueError:
            pass
    parts = folder.replace("\\", "/").split("/")
    for index in range(len(parts) - 1, -1, -1):
        if parts[index].lower() == "content":
            rest = [part for part in parts[index + 1:] if part]
            return "/Game" + ("/" + "/".join(rest) if rest else "")
    raise ValueError("Select a folder inside your Unreal project's Content folder")


def engine_folder_hint(engine_path, content_dir):
    if not content_dir:
        return ""
    relative = (engine_path or "").strip()
    if relative.lower().startswith("/game"):
        relative = relative[5:]
    relative = relative.strip("/")
    candidate = os.path.join(content_dir, *relative.split("/")) if relative else content_dir
    if os.path.isdir(candidate):
        return candidate
    return content_dir if os.path.isdir(content_dir) else ""
