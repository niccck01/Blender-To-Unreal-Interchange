"""Unreal Interchange subpackage — modularized for standalone extraction if needed."""

import types


def root_package():
    """Return the enclosing add-on package name (or this package when standalone)."""
    if __package__ and "." in __package__:
        return __package__.rsplit(".", 1)[0]
    return __package__


def get_prefs(context=None):
    """Fetch Interchange preferences from the host add-on, falling back to safe defaults."""
    try:
        from ..prefs import get_prefs as _host_get_prefs

        return _host_get_prefs(context)
    except Exception:
        return types.SimpleNamespace(
            export_scale=1.0,
            axis_forward="-Z",
            axis_up="Y",
            smoothing="OFF",
            triangulate=False,
            generate_tangents=False,
            save_asset=True,
            import_pipeline="",
            multicast_group="239.0.0.1",
            multicast_port=6766,
            multicast_bind_ip="127.0.0.1",
            command_ip="127.0.0.1",
            discover_timeout=1.5,
            command_timeout=30.0,
            import_timeout=180.0,
            poll_interval=0.25,
        )


if "operators" in locals():
    import importlib

    importlib.reload(utils)
    importlib.reload(bridge_source)
    importlib.reload(remote)
    importlib.reload(exporter)
    importlib.reload(properties)
    importlib.reload(operators)
    importlib.reload(ui)
else:
    from . import (  # noqa: E402
        bridge_source,
        exporter,
        operators,
        properties,
        remote,
        ui,
        utils,
    )

_modules = (properties, operators, ui)


def register():
    for module in _modules:
        module.register()


def unregister():
    for module in reversed(_modules):
        module.unregister()
