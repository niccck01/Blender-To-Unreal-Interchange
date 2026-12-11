import os
import queue
import threading

import bpy

from . import exporter, properties, remote, utils
from .prefs import get_prefs

_QUEUE = queue.Queue()
_CANCEL = threading.Event()
_TIMER_ACTIVE = False


def _redraw():
    try:
        for window in bpy.context.window_manager.windows:
            for area in window.screen.areas:
                if area.type in {'VIEW_3D', 'PROPERTIES'}:
                    area.tag_redraw()
    except Exception:
        pass


def _drain():
    global _TIMER_ACTIVE

    try:
        props = bpy.context.scene.ue_interchange
    except Exception:
        _TIMER_ACTIVE = False
        return None

    try:
        while True:
            kind, payload = _QUEUE.get_nowait()
            if kind == "status":
                props.status = str(payload)
            elif kind == "nodes":
                properties.set_nodes(payload)
                known = [node.get("id") for node in payload]
                if props.target_node not in known:
                    props.target_node = "__auto__"
                selected = next(
                    (node for node in payload if node.get("id") == props.target_node),
                    None,
                )
                if selected is None:
                    selected = next(
                        (node for node in payload if node.get("project_root")), None
                    )
                if selected and selected.get("project_root"):
                    properties.set_content_dir(
                        os.path.join(str(selected["project_root"]), "Content")
                    )
                    properties.apply_engine_folder_hint(props)
                props.running = False
                props.status = "Found {} Unreal Editor{}".format(
                    len(payload), "" if len(payload) == 1 else "s"
                )
            elif kind == "content_dir":
                if payload:
                    properties.set_content_dir(os.path.join(str(payload), "Content"))
                    properties.apply_engine_folder_hint(props)
            elif kind == "done":
                props.running = False
                assets = payload.get("assets") or []
                errors = payload.get("errors") or []
                log_lines = payload.get("log") or []
                props.status = "Done ({} asset(s))".format(len(assets))
                text = ", ".join(str(asset) for asset in assets[:6])
                if len(assets) > 6:
                    text += ", ..."
                if errors:
                    text = "{} | errors: {}".format(
                        text, "; ".join(str(error) for error in errors[:3])
                    )
                if log_lines:
                    text = "{} | {}".format(
                        text, "; ".join(str(line) for line in log_lines[:3])
                    )
                props.last_result = text.strip(" |")
            elif kind == "error":
                props.running = False
                props.status = "Error"
                props.last_result = str(payload)
    except queue.Empty:
        pass

    _redraw()

    if props.running:
        return 0.15
    _TIMER_ACTIVE = False
    return None


def _start_timer():
    global _TIMER_ACTIVE
    if not _TIMER_ACTIVE:
        _TIMER_ACTIVE = True
        bpy.app.timers.register(_drain, first_interval=0.1)


def _discover_worker(prefs):
    try:
        nodes = remote.discover(
            group=prefs.multicast_group,
            port=prefs.multicast_port,
            bind_ip=prefs.multicast_bind_ip,
            timeout=prefs.discover_timeout,
        )
        _QUEUE.put(("nodes", [node.as_dict() for node in nodes]))
    except Exception as exc:
        _QUEUE.put(("error", str(exc)))


def _export_worker(job):
    try:
        remote.run_job(job, _QUEUE, _CANCEL)
    except remote.Cancelled:
        _QUEUE.put(("error", "Cancelled - Unreal may still finish the current import"))
    except Exception as exc:
        _QUEUE.put(("error", str(exc)))


class UE_OT_find_engines(bpy.types.Operator):
    bl_idname = "ue_interchange.find_engines"
    bl_label = "Find Engines"
    bl_description = "Search this PC for running Unreal editors with Remote Execution enabled"

    def execute(self, context):
        props = context.scene.ue_interchange
        prefs = get_prefs(context)
        if props.running:
            self.report({'WARNING'}, "Another operation is already running")
            return {'CANCELLED'}

        props.running = True
        props.status = "Searching for Unreal editors..."
        _start_timer()
        threading.Thread(target=_discover_worker, args=(prefs,), daemon=True).start()
        return {'FINISHED'}


class UE_OT_export_selected(bpy.types.Operator):
    bl_idname = "ue_interchange.export_selected"
    bl_label = "Export to Unreal"
    bl_description = "Export the selected collection and import it into Unreal"

    @classmethod
    def poll(cls, context):
        return context.mode == 'OBJECT'

    def execute(self, context):
        props = context.scene.ue_interchange
        prefs = get_prefs(context)
        if props.running:
            self.report({'WARNING'}, "Another operation is already running")
            return {'CANCELLED'}
        if not getattr(bpy.app, "online_access", True):
            self.report({'ERROR'}, "Online access is disabled in Blender's preferences")
            return {'CANCELLED'}
        if props.collection is None:
            self.report({'ERROR'}, "Select a collection to export")
            return {'CANCELLED'}

        try:
            dest_path = utils.normalize_engine_path(props.engine_path)
        except ValueError as exc:
            self.report({'ERROR'}, str(exc))
            return {'CANCELLED'}

        name = ""
        if props.combine:
            name = utils.asset_name(
                props.collection.name,
                props.asset_type,
                props.add_prefix,
                props.asset_name if props.override_name else "",
            )

        export_options = {
            "source_dir": utils.resolve_source_dir(props.source_dir),
            "combine": props.combine,
            "asset_name": name,
            "asset_type": props.asset_type,
            "add_prefix": props.add_prefix,
            "zero_location": props.zero_location,
            "apply_location": props.apply_location,
            "apply_rotation": props.apply_rotation,
            "apply_scale": props.apply_scale,
            "export_scale": prefs.export_scale,
            "axis_forward": prefs.axis_forward,
            "axis_up": prefs.axis_up,
            "smoothing": prefs.smoothing,
            "triangulate": prefs.triangulate,
            "generate_tangents": prefs.generate_tangents,
        }

        props.status = "Exporting FBX..."
        try:
            exported = exporter.export_collection(props.collection, export_options)
        except Exception as exc:
            props.status = "Error"
            props.last_result = str(exc)
            self.report({'ERROR'}, "FBX export failed: {}".format(exc))
            return {'CANCELLED'}

        _QUEUE.queue.clear()
        _CANCEL.clear()
        props.running = True
        props.status = "Sending {} asset(s) to Unreal...".format(len(exported))
        _start_timer()

        job = {
            "items": exported,
            "dest_path": dest_path,
            "node_id": props.target_node,
            "options": {
                "group": prefs.multicast_group,
                "port": prefs.multicast_port,
                "bind_ip": prefs.multicast_bind_ip,
                "command_ip": prefs.command_ip,
                "discover_timeout": prefs.discover_timeout,
                "command_timeout": prefs.command_timeout,
                "import_timeout": prefs.import_timeout,
                "poll_interval": prefs.poll_interval,
                "save_asset": prefs.save_asset,
            },
        }
        threading.Thread(target=_export_worker, args=(job,), daemon=True).start()
        return {'FINISHED'}


class UE_OT_cancel_export(bpy.types.Operator):
    bl_idname = "ue_interchange.cancel_export"
    bl_label = "Cancel"
    bl_description = "Stop waiting for Unreal"

    def execute(self, context):
        _CANCEL.set()
        context.scene.ue_interchange.status = "Cancelling..."
        return {'FINISHED'}


_classes = (UE_OT_find_engines, UE_OT_export_selected, UE_OT_cancel_export)


def register():
    for cls in _classes:
        bpy.utils.register_class(cls)


def unregister():
    global _TIMER_ACTIVE

    try:
        if bpy.app.timers.is_registered(_drain):
            bpy.app.timers.unregister(_drain)
    except Exception:
        pass
    _TIMER_ACTIVE = False
    _CANCEL.set()

    for cls in reversed(_classes):
        bpy.utils.unregister_class(cls)
