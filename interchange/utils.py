import ast
import os
import re

try:
    import bpy
except ImportError:
    bpy = None

PREFIXES = {
    "STATIC_MESH": "SM_",
}

COLLISION_PREFIXES = ("UBX_", "USP_", "UCP_", "UCX_")
SOCKET_PREFIX = "SOCKET_"

FBX_PRESET_SUBDIR = "operator/export_scene.fbx"
FBX_PRESET_DEFAULT = "__default__"
LOCKED_FBX_KEYS = frozenset(
    {
        "filepath",
        "check_existing",
        "collection",
        "batch_mode",
        "use_selection",
        "use_visible",
        "use_active_collection",
        "object_types",
        "filter_glob",
    }
)

_INVALID = re.compile(r"[^A-Za-z0-9_]+")
_REPEATED = re.compile(r"_{2,}")
_BLENDER_SUFFIX = re.compile(r"\.\d{3,}$")
_INVALID_PATH_CHARS = set(':*?"<>|')


def strip_blender_suffix(name):
    return _BLENDER_SUFFIX.sub("", name or "")


def collision_prefix(name):
    upper = (name or "").upper()
    for prefix in COLLISION_PREFIXES:
        if upper.startswith(prefix):
            return prefix
    return ""


def is_collision_name(name):
    return bool(collision_prefix(name))


def is_socket_name(name):
    return (name or "").upper().startswith(SOCKET_PREFIX)


def is_collision_object(obj):
    return obj is not None and getattr(obj, "type", None) == "MESH" and is_collision_name(
        getattr(obj, "name", "")
    )


def is_socket_object(obj):
    return obj is not None and getattr(obj, "type", None) == "EMPTY" and is_socket_name(
        getattr(obj, "name", "")
    )


def matches_collision_target(collision_name, target_name):
    """Return True if collision_name follows <PREFIX><target_name>[_<digits>]."""
    prefix = collision_prefix(collision_name)
    if not prefix or not target_name:
        return False
    clean_col = strip_blender_suffix(collision_name)[len(prefix):]
    clean_target = strip_blender_suffix(target_name)
    if clean_col.lower() == clean_target.lower():
        return True
    pattern = re.compile(r"^" + re.escape(clean_target) + r"_\d+$", re.IGNORECASE)
    return bool(pattern.match(clean_col))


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
        raise ValueError("Choose an export folder inside Unreal Content")
    if any(ch in _INVALID_PATH_CHARS for ch in value):
        raise ValueError("Engine path contains invalid characters")
    if not value.startswith("/"):
        value = "/" + value
    parts = []
    for part in value.split("/"):
        if part in ("", "."):
            continue
        if part == "..":
            raise ValueError("Engine path cannot contain '..'")
        parts.append(part)
    if not parts:
        raise ValueError("Choose an export folder inside Unreal Content")
    if parts[0].lower() in ("game", "content"):
        parts[0] = "Game"
    return "/" + "/".join(parts)


def _fallback_export_folder():
    documents = os.path.join(os.path.expanduser("~"), "Documents")
    if os.path.isdir(documents):
        return documents
    return os.path.expanduser("~")


def _abspath(path):
    if bpy is not None:
        return bpy.path.abspath(path)
    if path.startswith("//"):
        return ""
    return os.path.abspath(path)


def resolve_source_dir(source_dir):
    raw = (source_dir or "//").strip()
    folder = os.path.expanduser(_abspath(raw))
    if not folder:
        folder = _fallback_export_folder()
    elif not os.path.isabs(folder):
        base = os.path.expanduser(_abspath("//")) or _fallback_export_folder()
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


_ENGINE_VERSION = re.compile(r"(\d+)\.(\d+)")


def short_engine_version(version):
    match = _ENGINE_VERSION.search(str(version or ""))
    if not match:
        return ""
    return "{}.{}".format(match.group(1), match.group(2))


def engine_label(project_name, engine_version):
    project = project_name or "Unreal Project"
    short = short_engine_version(engine_version)
    return "{} - UE {}".format(project, short) if short else project


def short_summary(text, max_chars=22):
    """Shorten panel-header summaries; paths keep their trailing folders."""
    text = str(text or "")
    if len(text) <= max_chars:
        return text
    if "/" in text:
        parts = [part for part in text.split("/") if part]
        tail = ""
        for part in reversed(parts):
            candidate = part if not tail else part + "/" + tail
            if len(candidate) + 4 > max_chars:
                break
            tail = candidate
        if tail:
            return ".../" + tail
        return "..." + parts[-1][-(max_chars - 3):]
    return text[: max_chars - 3] + "..."


def per_mesh_asset_names(object_names, asset_type, add_prefix, custom=""):
    """Asset names for per-mesh export, in the same order as object_names.

    With a custom base name, assets are numbered (<Base>_01, <Base>_02, ...); a single mesh
    just uses the base name. Collisions after sanitising get _2, _3, ...
    """
    custom = (custom or "").strip()
    names = list(object_names)
    used = set()
    result = []
    for index, object_name in enumerate(names, start=1):
        if custom:
            base = custom if len(names) == 1 else "{}_{:02d}".format(custom, index)
            name = asset_name("", asset_type, add_prefix, override=base)
        else:
            name = asset_name(object_name, asset_type, add_prefix)
        result.append(unique_asset_name(name, used))
    return result


def _selected_object_set(selected_objects):
    if selected_objects is None:
        if bpy is not None and getattr(bpy, "context", None) is not None:
            selected_objects = getattr(bpy.context, "selected_objects", ()) or ()
        else:
            selected_objects = ()
    return set(selected_objects)


def empty_descendant_meshes(empty_obj, allowed=None):
    """Return non-collision mesh descendants of an Empty object (optionally filtered to allowed)."""
    if empty_obj is None:
        return []
    result = []
    for child in getattr(empty_obj, "children_recursive", ()) or ():
        if getattr(child, "type", None) == 'MESH' and not is_collision_object(child):
            if allowed is None or child in allowed:
                result.append(child)
    return result


def _has_selected_empty_ancestor(obj, selected_empties):
    if not selected_empties:
        return False
    parent = getattr(obj, "parent", None)
    visited = set()
    while parent is not None and parent not in visited:
        visited.add(parent)
        if parent in selected_empties:
            return True
        parent = getattr(parent, "parent", None)
    return False


def collection_meshes(collection, selected_only=False, selected_objects=None):
    if collection is None:
        return []
    meshes = [
        obj
        for obj in collection.all_objects
        if obj.type == 'MESH' and not is_collision_object(obj)
    ]
    if not selected_only:
        return meshes
    selected_set = _selected_object_set(selected_objects)
    selected_empties = {
        obj
        for obj in selected_set
        if getattr(obj, "type", None) == 'EMPTY' and not is_socket_object(obj)
    }
    return [
        obj
        for obj in meshes
        if obj in selected_set or _has_selected_empty_ancestor(obj, selected_empties)
    ]


def collection_batch_items(collection, selected_only=False, selected_objects=None):
    """Return export items for batch (per-asset) mode.

    When selected_only is enabled, a selected non-socket Empty parent with visual mesh
    descendants counts as a single export item covering all of its child meshes.
    """
    if collection is None:
        return []
    if not selected_only:
        return collection_meshes(collection, selected_only=False)

    all_objects = list(collection.all_objects)
    all_meshes_set = {
        obj
        for obj in all_objects
        if obj.type == 'MESH' and not is_collision_object(obj)
    }
    selected_set = _selected_object_set(selected_objects)
    selected_empties = {
        obj
        for obj in selected_set
        if getattr(obj, "type", None) == 'EMPTY' and not is_socket_object(obj)
    }

    top_empties = []
    covered_meshes = set()
    for obj in all_objects:
        if obj in selected_empties and not _has_selected_empty_ancestor(obj, selected_empties):
            descendants = empty_descendant_meshes(obj, allowed=all_meshes_set)
            if descendants:
                top_empties.append(obj)
                covered_meshes.update(descendants)

    top_empty_set = set(top_empties)
    items = []
    for obj in all_objects:
        if obj in top_empty_set:
            items.append(obj)
        elif obj in all_meshes_set and obj in selected_set and obj not in covered_meshes:
            items.append(obj)
    return items


def is_within(path, parent):
    try:
        base = os.path.abspath(parent).lower()
        return os.path.commonpath([os.path.abspath(path).lower(), base]) == base
    except ValueError:
        return False


def _find_plugin_content_dir(plugins_dir, plugin_name):
    direct = os.path.join(plugins_dir, plugin_name, "Content")
    if os.path.isdir(direct):
        return direct
    target_lower = plugin_name.lower()
    base_depth = plugins_dir.rstrip(os.sep).count(os.sep)
    for root, dirs, _ in os.walk(plugins_dir):
        depth = root.rstrip(os.sep).count(os.sep) - base_depth
        if depth >= 3:
            dirs[:] = []
            continue
        for d in dirs:
            if d.lower() == target_lower:
                candidate = os.path.join(root, d, "Content")
                if os.path.isdir(candidate):
                    return candidate
    return ""


def engine_path_from_folder(folder, content_dir="", project_root=""):
    folder = os.path.normpath(os.path.expanduser(folder or ""))
    effective_content = content_dir or (
        os.path.join(project_root, "Content") if project_root else ""
    )
    if effective_content and is_within(folder, effective_content):
        relative = os.path.relpath(folder, effective_content)
        return "/Game" + ("" if relative == "." else "/" + relative.replace("\\", "/"))

    if project_root:
        plugins_dir = os.path.join(os.path.normpath(project_root), "Plugins")
        if is_within(folder, plugins_dir):
            relative = os.path.relpath(folder, plugins_dir)
            if relative != ".":
                rel_parts = [p for p in relative.replace("\\", "/").split("/") if p]
                for index in range(len(rel_parts) - 1, 0, -1):
                    if rel_parts[index].lower() == "content":
                        plugin_name = rel_parts[index - 1]
                        rest = rel_parts[index + 1:]
                        return "/" + plugin_name + ("/" + "/".join(rest) if rest else "")

    parts = [part for part in folder.replace("\\", "/").split("/") if part]
    for index in range(len(parts) - 1, -1, -1):
        if parts[index].lower() == "content":
            rest = parts[index + 1:]
            has_plugins = any(p.lower() == "plugins" for p in parts[:index])
            if has_plugins and index >= 1:
                plugin_name = parts[index - 1]
                return "/" + plugin_name + ("/" + "/".join(rest) if rest else "")
            return "/Game" + ("/" + "/".join(rest) if rest else "")
    raise ValueError(
        "Select a folder inside your Unreal project's Content or Plugins Content folder"
    )


def engine_folder_hint(engine_path, content_dir="", project_root=""):
    raw = (engine_path or "").strip().replace("\\", "/")
    if not raw:
        return ""
    parts = [part for part in raw.split("/") if part]
    if not parts:
        return ""
    mount = parts[0]
    rest = parts[1:]

    if mount.lower() == "game":
        base_dir = content_dir or (
            os.path.join(project_root, "Content") if project_root else ""
        )
        if not base_dir:
            return ""
        candidate = os.path.join(base_dir, *rest) if rest else base_dir
        if os.path.isdir(candidate):
            return candidate
        return base_dir if os.path.isdir(base_dir) else ""

    if project_root:
        plugins_dir = os.path.join(os.path.normpath(project_root), "Plugins")
        if os.path.isdir(plugins_dir):
            plugin_content = _find_plugin_content_dir(plugins_dir, mount)
            if plugin_content:
                candidate = os.path.join(plugin_content, *rest) if rest else plugin_content
                if os.path.isdir(candidate):
                    return candidate
                return plugin_content
    return ""


def preset_display_name(filepath):
    if bpy is not None and hasattr(bpy, "path"):
        return bpy.path.display_name_from_filepath(filepath)
    stem = os.path.splitext(os.path.basename(filepath))[0]
    return stem.replace("_", " ").strip() or stem


def discover_fbx_presets(search_dirs=None):
    if search_dirs is None:
        if bpy is not None and hasattr(bpy, "utils") and hasattr(bpy.utils, "preset_paths"):
            search_dirs = bpy.utils.preset_paths(FBX_PRESET_SUBDIR)
        else:
            search_dirs = []

    seen = set()
    presets = []
    for directory in search_dirs:
        if not directory or not os.path.isdir(directory):
            continue
        try:
            entries = os.listdir(directory)
        except OSError:
            continue
        for entry in entries:
            if entry.startswith(".") or entry == "__init__.py":
                continue
            if not entry.lower().endswith(".py"):
                continue
            filepath = os.path.join(directory, entry)
            if not os.path.isfile(filepath):
                continue
            key = os.path.normcase(os.path.abspath(filepath))
            if key in seen:
                continue
            seen.add(key)
            presets.append((filepath, preset_display_name(filepath)))

    presets.sort(key=lambda item: (item[1].lower(), item[0].lower()))
    return presets


def _is_active_operator_expr(node):
    return (
        isinstance(node, ast.Attribute)
        and node.attr == "active_operator"
        and isinstance(node.value, ast.Attribute)
        and node.value.attr == "context"
        and isinstance(node.value.value, ast.Name)
        and node.value.value.id == "bpy"
    )


def _safe_eval_preset_value(node):
    if (
        isinstance(node, ast.Call)
        and isinstance(node.func, ast.Name)
        and node.func.id == "set"
        and not node.args
        and not node.keywords
    ):
        return set()
    return ast.literal_eval(node)


def load_fbx_preset(filepath):
    with open(filepath, "r", encoding="utf-8") as handle:
        tree = ast.parse(handle.read(), filename=filepath)

    op_vars = {"op"}
    values = {}
    for stmt in tree.body:
        if not isinstance(stmt, ast.Assign):
            continue
        if _is_active_operator_expr(stmt.value):
            for target in stmt.targets:
                if isinstance(target, ast.Name):
                    op_vars.add(target.id)
            continue
        for target in stmt.targets:
            if not isinstance(target, ast.Attribute):
                continue
            is_op_target = (
                isinstance(target.value, ast.Name) and target.value.id in op_vars
            ) or _is_active_operator_expr(target.value)
            if not is_op_target:
                continue
            try:
                values[target.attr] = _safe_eval_preset_value(stmt.value)
            except (ValueError, SyntaxError, TypeError):
                continue
    return values


def build_fbx_export_kwargs(filepath, collection_name, options, valid_keys=None):
    kwargs = {
        "use_mesh_modifiers": True,
        "global_scale": options["export_scale"],
        "apply_unit_scale": True,
        "apply_scale_options": "FBX_SCALE_ALL",
        "axis_forward": options["axis_forward"],
        "axis_up": options["axis_up"],
        "use_space_transform": True,
        "bake_space_transform": False,
        "mesh_smooth_type": options["smoothing"],
        "use_triangles": options["triangulate"],
        "use_tspace": options["generate_tangents"],
        "use_custom_props": False,
        "bake_anim": False,
        "path_mode": "STRIP",
        "embed_textures": False,
    }

    preset_path = (options.get("fbx_preset") or "").strip()
    if preset_path and preset_path != FBX_PRESET_DEFAULT:
        if not os.path.isfile(preset_path):
            raise RuntimeError("FBX export preset not found: '{}'".format(preset_path))
        preset_values = load_fbx_preset(preset_path)
        for key, value in preset_values.items():
            if key in LOCKED_FBX_KEYS:
                continue
            if valid_keys is not None and key not in valid_keys:
                continue
            kwargs[key] = value

    kwargs.update(
        {
            "filepath": filepath,
            "check_existing": False,
            "collection": collection_name,
            "batch_mode": "OFF",
            "use_selection": False,
            "use_visible": False,
            "use_active_collection": False,
            "object_types": {"MESH", "EMPTY"},
        }
    )

    if valid_keys is not None:
        kwargs = {k: v for k, v in kwargs.items() if k in valid_keys}
    return kwargs
