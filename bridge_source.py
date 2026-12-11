"""Unreal-side bridge module, written to <Project>/Saved/InterchangeBridge and loaded remotely."""

SOURCE = r'''
"""Unreal-side bridge for the Blender Interchange add-on (generated file)."""
import time
import traceback

import unreal

BRIDGE_VERSION = 3
_JOB_TIMEOUT_SECONDS = 900.0

_jobs = {}
_tick_handle = None


def _log(message):
    try:
        unreal.log("[Interchange] " + str(message))
    except Exception:
        pass


def _ensure_ticker():
    global _tick_handle
    if _tick_handle is None:
        try:
            _tick_handle = unreal.register_slate_post_tick_callback(_tick)
        except Exception:
            _tick_handle = None
            _log("Could not register the Slate tick callback: " + traceback.format_exc())


def _tick(delta_seconds):
    global _tick_handle
    try:
        pending = False
        for job in list(_jobs.values()):
            if job["state"] != "importing":
                continue
            pending = True
            try:
                for entry in job["entries"]:
                    if entry["state"] == "importing" and entry["task"].is_async_import_complete():
                        _finalize_entry(job, entry)

                still_importing = [e for e in job["entries"] if e["state"] == "importing"]
                if still_importing and time.time() - job["started"] > _JOB_TIMEOUT_SECONDS:
                    for entry in still_importing:
                        entry["state"] = "failed"
                        entry["error"] = "Timed out waiting for the import to finish"
                    still_importing = []

                if not still_importing:
                    _complete_job(job)
            except Exception as exc:
                job["state"] = "failed"
                job["errors"].append("{}: {}".format(type(exc).__name__, exc))
                _log(traceback.format_exc())
        if not pending:
            _tick_handle = None
            return False
    except Exception:
        _log(traceback.format_exc())
    return True


def _complete_job(job):
    job["assets"] = [e["asset_path"] for e in job["entries"] if e["state"] == "done"]
    for entry in job["entries"]:
        if entry["state"] == "failed" and entry["error"]:
            job["errors"].append(entry["error"])
    job["state"] = "done" if job["assets"] else "failed"
    _log("{} asset(s) imported, {} failure(s)".format(len(job["assets"]), len(job["errors"])))


def _finalize_entry(job, entry):
    task = entry["task"]
    objects = [obj for obj in task.get_objects() if obj is not None]

    primary = None
    for obj in objects:
        if isinstance(obj, unreal.StaticMesh):
            primary = obj
            break
    if primary is None and objects:
        primary = objects[0]
    if primary is None:
        entry["state"] = "failed"
        entry["error"] = "Import finished but produced no assets"
        return

    dest_path = entry["dest_path"].rstrip("/")
    dest_name = entry["dest_name"]
    target_path = dest_path + "/" + dest_name

    if primary.get_name() != dest_name:
        if job.get("replace") and unreal.EditorAssetLibrary.does_asset_exist(target_path):
            try:
                unreal.EditorAssetLibrary.delete_asset(target_path)
                job["log"].append("Removed the previous asset at " + target_path)
            except Exception as exc:
                job["log"].append("Could not remove the previous asset: " + str(exc))
        try:
            unreal.EditorAssetLibrary.rename_asset(
                primary.get_path_name().split(".")[0], target_path
            )
        except Exception as exc:
            job["log"].append("Rename failed: " + str(exc))

    if unreal.EditorAssetLibrary.does_asset_exist(target_path):
        asset_path = target_path
    else:
        asset_path = primary.get_path_name().split(".")[0]

    if job.get("save", True):
        try:
            unreal.EditorAssetLibrary.save_asset(asset_path, only_if_is_dirty=False)
        except Exception as exc:
            job["log"].append("Save failed: " + str(exc))
    try:
        unreal.EditorAssetLibrary.sync_browser_to_objects([asset_path])
    except Exception:
        pass

    entry["asset_path"] = asset_path
    entry["state"] = "done"


def _prune_jobs():
    if len(_jobs) > 20:
        finished = [key for key, value in _jobs.items() if value["state"] != "importing"]
        for key in finished[: len(finished) - 10]:
            _jobs.pop(key, None)


def start_import_batch(entries, replace=True, save=True):
    job_id = "job_{}".format(int(time.time() * 1000))
    job = {
        "state": "importing",
        "entries": [],
        "assets": [],
        "errors": [],
        "log": [],
        "started": time.time(),
        "replace": bool(replace),
        "save": bool(save),
    }
    _jobs[job_id] = job
    _prune_jobs()

    tasks = []
    try:
        for item in entries:
            fbx_path, dest_path, dest_name = item[0], item[1], item[2]
            if not unreal.EditorAssetLibrary.does_directory_exist(dest_path):
                unreal.EditorAssetLibrary.make_directory(dest_path)

            task = unreal.AssetImportTask()
            task.filename = fbx_path
            task.destination_path = dest_path
            task.destination_name = dest_name
            task.automated = True
            task.replace_existing = bool(replace)
            task.replace_existing_settings = True
            task.save = False
            try:
                task.async_ = True
            except Exception:
                job["log"].append("Async import is not exposed by this engine; importing on the game thread")

            job["entries"].append({
                "task": task,
                "dest_path": dest_path,
                "dest_name": dest_name,
                "state": "importing",
                "asset_path": "",
                "error": "",
            })
            tasks.append(task)

        unreal.AssetToolsHelpers.get_asset_tools().import_asset_tasks(tasks)
        _ensure_ticker()
    except Exception as exc:
        job["state"] = "failed"
        job["errors"].append("{}: {}".format(type(exc).__name__, exc))
        _log(traceback.format_exc())
    return job_id


def status(job_id):
    job = _jobs.get(job_id)
    if job is None:
        return {
            "state": "failed",
            "assets": [],
            "errors": ["Unknown job '{}'".format(job_id)],
            "log": [],
            "total": 0,
            "imported": 0,
        }
    return {
        "state": job["state"],
        "assets": list(job["assets"]),
        "errors": list(job["errors"]),
        "log": list(job["log"]),
        "total": len(job["entries"]),
        "imported": sum(1 for entry in job["entries"] if entry["state"] == "done"),
    }
'''
