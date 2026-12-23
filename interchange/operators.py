import os
import queue
import threading

import bpy

from . import exporter, get_prefs, properties, remote, utils

_TIMER_ACTIVE = False
_ACTIVE_RUN = None
_AUTO_DISCOVER_DONE = False


class _ActiveRun:
    def __init__(self, batch=None, remote_job_template=None):
        self.queue = queue.Queue()
        self.cancel = threading.Event()
        self.batch = batch
        self.remote_job_template = remote_job_template


def _remote_options(prefs):
    return {
        "group": prefs.multicast_group,
        "port": prefs.multicast_port,
        "bind_ip": prefs.multicast_bind_ip,
        "command_ip": prefs.command_ip,
        "discover_timeout": prefs.discover_timeout,
        "command_timeout": prefs.command_timeout,
        "import_timeout": prefs.import_timeout,
        "poll_interval": prefs.poll_interval,
        "save_asset": prefs.save_asset,
        "pipeline": prefs.import_pipeline,
    }


def _redraw():
    try:
        for window in bpy.context.window_manager.windows:
            for area in window.screen.areas:
                if area.type in {'VIEW_3D', 'PROPERTIES'}:
                    area.tag_redraw()
    except Exception:
        pass


def _drain():
    global _TIMER_ACTIVE, _ACTIVE_RUN

    try:
        props = bpy.context.scene.ue_interchange
    except Exception:
        _TIMER_ACTIVE = False
        return None

    run = _ACTIVE_RUN
    if run is None:
        props.running = False
        _TIMER_ACTIVE = False
        return None

    if run.batch is not None:
        if run.cancel.is_set():
            run.batch.close()
            _ACTIVE_RUN = None
            props.running = False
            props.status = "Cancelled"
            props.last_result = "Export cancelled"
            _redraw()
            _TIMER_ACTIVE = False
            return None

        try:
            more = run.batch.step()
        except Exception as exc:
            run.batch.close()
            _ACTIVE_RUN = None
            props.running = False
            props.status = "Error"
            props.last_result = str(exc)
            _redraw()
            _TIMER_ACTIVE = False
            return None

        props.status = "Exporting FBX {}/{}...".format(run.batch.index, run.batch.total)
        props.progress = float(run.batch.index) / float(max(1, run.batch.total))
        if more:
            _redraw()
            return 0.02

        exported = list(run.batch.exported)
        run.batch.close()
        run.batch = None
        if not exported:
            _ACTIVE_RUN = None
            props.running = False
            props.status = "Error"
            props.last_result = "Nothing was exported"
            _redraw()
            _TIMER_ACTIVE = False
            return None

        job = dict(run.remote_job_template)
        job["items"] = exported
        props.progress = 0.0
        props.status = "Sending {} asset(s) to Unreal...".format(len(exported))
        threading.Thread(
            target=_export_worker, args=(job, run.queue, run.cancel), daemon=True
        ).start()
        _redraw()
        return 0.1

    finished = False
    try:
        while True:
            kind, payload = run.queue.get_nowait()
            if kind == "status":
                props.status = str(payload)
            elif kind == "progress":
                props.progress = max(0.0, min(1.0, float(payload)))
            elif kind == "nodes":
                properties.set_nodes(payload)
                known = [node.get("id") for node in payload]
                if props.target_node not in known:
                    props.target_node = "__auto__"
                properties.sync_selected_node(props)
                props.running = False
                props.status = "Found {} Unreal Editor{}".format(
                    len(payload), "" if len(payload) == 1 else "s"
                )
                finished = True
            elif kind == "project_root":
                if payload:
                    properties.set_project_root(str(payload))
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
                finished = True
            elif kind == "error":
                props.running = False
                props.status = "Error"
                props.last_result = str(payload)
                finished = True
    except queue.Empty:
        pass

    _redraw()

    if not finished and props.running:
        return 0.15
    _ACTIVE_RUN = None
    _TIMER_ACTIVE = False
    return None


def _start_timer():
    global _TIMER_ACTIVE
    if not _TIMER_ACTIVE:
        _TIMER_ACTIVE = True
        bpy.app.timers.register(_drain, first_interval=0.05)


def _discover_worker(discover_options, out_queue):
    try:
        nodes = remote.discover(
            group=discover_options["group"],
            port=discover_options["port"],
            bind_ip=discover_options["bind_ip"],
            timeout=discover_options["discover_timeout"],
        )
        out_queue.put(("nodes", [node.as_dict() for node in nodes]))
    except Exception as exc:
        out_queue.put(("error", str(exc)))


def _export_worker(job, out_queue, cancel):
    try:
        remote.run_job(job, out_queue, cancel)
    except remote.Cancelled:
        out_queue.put(("error", "Cancelled - Unreal may still finish the current import"))
    except Exception as exc:
        out_queue.put(("error", str(exc)))


def start_find_engines(context=None):
    """Kick off background Unreal editor discovery. Returns True if started."""
    global _ACTIVE_RUN
    if not getattr(bpy.app, "online_access", True):
        return False
    ctx = context or bpy.context
    try:
        props = ctx.scene.ue_interchange
    except Exception:
        return False
    if props.running or _ACTIVE_RUN is not None:
        return False

    prefs = get_prefs(ctx)
    discover_options = {
        "group": prefs.multicast_group,
        "port": prefs.multicast_port,
        "bind_ip": prefs.multicast_bind_ip,
        "discover_timeout": prefs.discover_timeout,
    }
    run = _ActiveRun()
    _ACTIVE_RUN = run
    props.running = True
    props.status = "Searching for Unreal editors..."
    _start_timer()
    threading.Thread(
        target=_discover_worker, args=(discover_options, run.queue), daemon=True
    ).start()
    return True


def _auto_discover_once():
    if not properties.NODES:
        start_find_engines()
    return None


def schedule_auto_discover():
    """Schedule a one-shot background engine search if none has run yet this session."""
    global _AUTO_DISCOVER_DONE
    if (
        _AUTO_DISCOVER_DONE
        or properties.NODES
        or _ACTIVE_RUN is not None
        or not getattr(bpy.app, "online_access", True)
    ):
        return
    _AUTO_DISCOVER_DONE = True
    if not bpy.app.timers.is_registered(_auto_discover_once):
        bpy.app.timers.register(_auto_discover_once, first_interval=0.05)


class UE_OT_find_engines(bpy.types.Operator):
    bl_idname = "ue_interchange.find_engines"
    bl_label = "Find Engines"
    bl_description = "Search this PC for running Unreal editors with Remote Execution enabled"

    def execute(self, context):
        global _AUTO_DISCOVER_DONE
        _AUTO_DISCOVER_DONE = True
        if not start_find_engines(context):
            if not getattr(bpy.app, "online_access", True):
                self.report({'ERROR'}, "Online access is disabled in Blender's preferences")
            else:
                self.report({'WARNING'}, "Another operation is already running")
            return {'CANCELLED'}
        return {'FINISHED'}


class UE_OT_export_selected(bpy.types.Operator):
    bl_idname = "ue_interchange.export_selected"
    bl_label = "Export to Unreal"
    bl_description = "Export the selected collection and import it into Unreal"

    @classmethod
    def poll(cls, context):
        return context.mode == 'OBJECT'

    def execute(self, context):
        global _ACTIVE_RUN
        props = context.scene.ue_interchange
        prefs = get_prefs(context)
        if props.running or _ACTIVE_RUN is not None:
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
            props.status = "Error"
            props.last_result = str(exc)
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
            "selected_only": props.selected_only,
            "selected_objects": list(context.selected_objects),
            "asset_name": name,
            "custom_name": props.asset_name if props.override_name else "",
            "asset_type": props.asset_type,
            "add_prefix": props.add_prefix,
            "zero_location": props.zero_location,
            "apply_location": props.apply_location,
            "apply_rotation": props.apply_rotation,
            "apply_scale": props.apply_scale,
            "fbx_preset": props.fbx_preset,
            "export_scale": prefs.export_scale,
            "axis_forward": prefs.axis_forward,
            "axis_up": prefs.axis_up,
            "smoothing": prefs.smoothing,
            "triangulate": prefs.triangulate,
            "generate_tangents": prefs.generate_tangents,
        }
        remote_template = {
            "dest_path": dest_path,
            "node_id": props.target_node,
            "options": _remote_options(prefs),
        }

        props.progress = 0.0
        if props.combine:
            props.status = "Exporting FBX..."
            try:
                exported = exporter.export_collection(props.collection, export_options)
            except Exception as exc:
                props.status = "Error"
                props.last_result = str(exc)
                self.report({'ERROR'}, "FBX export failed: {}".format(exc))
                return {'CANCELLED'}

            run = _ActiveRun()
            _ACTIVE_RUN = run
            props.running = True
            props.status = "Sending {} asset(s) to Unreal...".format(len(exported))
            _start_timer()
            job = dict(remote_template)
            job["items"] = exported
            threading.Thread(
                target=_export_worker, args=(job, run.queue, run.cancel), daemon=True
            ).start()
            return {'FINISHED'}

        try:
            batch = exporter.BatchExportSession(props.collection, export_options)
        except Exception as exc:
            props.status = "Error"
            props.last_result = str(exc)
            self.report({'ERROR'}, "FBX export failed: {}".format(exc))
            return {'CANCELLED'}

        run = _ActiveRun(batch=batch, remote_job_template=remote_template)
        _ACTIVE_RUN = run
        props.running = True
        props.status = "Exporting FBX 0/{}...".format(batch.total)
        _start_timer()
        return {'FINISHED'}


class UE_OT_refresh_presets(bpy.types.Operator):
    bl_idname = "ue_interchange.refresh_presets"
    bl_label = "Refresh FBX Presets"
    bl_description = "Reload Blender FBX export presets from disk"

    def execute(self, context):
        properties.refresh_fbx_presets()
        _redraw()
        return {'FINISHED'}


class UE_OT_cancel_export(bpy.types.Operator):
    bl_idname = "ue_interchange.cancel_export"
    bl_label = "Cancel"
    bl_description = "Stop waiting for Unreal"

    def execute(self, context):
        if _ACTIVE_RUN is not None:
            _ACTIVE_RUN.cancel.set()
        context.scene.ue_interchange.status = "Cancelling..."
        return {'FINISHED'}


class UE_OT_browse_engine_folder(bpy.types.Operator):
    bl_idname = "ue_interchange.browse_engine_folder"
    bl_label = "Select Unreal Content Folder"
    bl_description = "Browse folders inside the connected Unreal project's Content directory"

    directory: bpy.props.StringProperty(subtype='DIR_PATH')
    filter_folder: bpy.props.BoolProperty(default=True, options={'HIDDEN'})
    filter_glob: bpy.props.StringProperty(default="*.uasset;*.umap", options={'HIDDEN'})

    def invoke(self, context, event):
        content_dir = properties.CONTENT_DIR
        if not content_dir or not os.path.isdir(content_dir):
            self.report({'WARNING'}, "Connect to an Unreal editor first")
            return {'CANCELLED'}
        props = context.scene.ue_interchange
        start = content_dir
        if (
            props.engine_folder
            and os.path.isdir(props.engine_folder)
            and utils.is_within(props.engine_folder, content_dir)
        ):
            start = props.engine_folder
        self.directory = start.rstrip("\\/") + os.sep
        context.window_manager.fileselect_add(self)
        return {'RUNNING_MODAL'}

    def execute(self, context):
        selected = os.path.normpath(self.directory)
        if not properties.CONTENT_DIR or not utils.is_within(selected, properties.CONTENT_DIR):
            self.report(
                {'ERROR'},
                "Select a folder inside the connected Unreal project's Content folder",
            )
            return {'CANCELLED'}
        context.scene.ue_interchange.engine_folder = selected
        return {'FINISHED'}


_classes = (
    UE_OT_find_engines,
    UE_OT_browse_engine_folder,
    UE_OT_refresh_presets,
    UE_OT_export_selected,
    UE_OT_cancel_export,
)


def register():
    for cls in _classes:
        bpy.utils.register_class(cls)


def unregister():
    global _TIMER_ACTIVE, _ACTIVE_RUN, _AUTO_DISCOVER_DONE

    for timer_fn in (_drain, _auto_discover_once):
        try:
            if bpy.app.timers.is_registered(timer_fn):
                bpy.app.timers.unregister(timer_fn)
        except Exception:
            pass
    _TIMER_ACTIVE = False
    _AUTO_DISCOVER_DONE = False
    if _ACTIVE_RUN is not None:
        _ACTIVE_RUN.cancel.set()
        if _ACTIVE_RUN.batch is not None:
            _ACTIVE_RUN.batch.close()
        _ACTIVE_RUN = None

    for cls in reversed(_classes):
        bpy.utils.unregister_class(cls)
