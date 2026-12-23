bl_info = {
    "name": "Tame Toolkit",
    "author": "Tame Toolkit contributors",
    "version": (1, 1, 0),
    "blender": (5, 0, 0),
    "location": "View3D > Sidebar > Tame Toolkit",
    "description": "Modular Unreal Engine static mesh tools and one-click Interchange export",
    "category": "Import-Export",
}

if "toolkit_ui" in locals():
    import importlib

    importlib.reload(prefs)
    importlib.reload(toolkit_ui)
    importlib.reload(interchange)
    importlib.reload(static_mesh_toolkit)
else:
    from . import interchange, prefs, static_mesh_toolkit, toolkit_ui

SUBADDONS = (
    ("INTERCHANGE", "enable_interchange", interchange),
    ("STATIC_MESH", "enable_static_mesh_toolkit", static_mesh_toolkit),
)

_base_modules = (prefs, toolkit_ui)
_enabled_subaddons = set()


def enabled_toolkit_ids(context=None):
    addon_prefs = prefs.get_prefs(context)
    return [
        toolkit_id
        for toolkit_id, pref_attr, _module in SUBADDONS
        if bool(getattr(addon_prefs, pref_attr, True))
    ]


def sync_subaddons(context=None):
    addon_prefs = prefs.get_prefs(context)
    enabled_ids = []
    for toolkit_id, pref_attr, module in SUBADDONS:
        should_enable = bool(getattr(addon_prefs, pref_attr, True))
        if should_enable:
            enabled_ids.append(toolkit_id)
            if toolkit_id not in _enabled_subaddons:
                module.register()
                _enabled_subaddons.add(toolkit_id)
        else:
            if toolkit_id in _enabled_subaddons:
                module.unregister()
                _enabled_subaddons.discard(toolkit_id)
    toolkit_ui.sync_active_toolkit(enabled_ids)


def register():
    registered = []
    try:
        for module in _base_modules:
            module.register()
            registered.append(module)
        sync_subaddons()
    except Exception:
        for toolkit_id, _pref_attr, module in reversed(SUBADDONS):
            if toolkit_id in _enabled_subaddons:
                try:
                    module.unregister()
                except Exception:
                    pass
                _enabled_subaddons.discard(toolkit_id)
        for module in reversed(registered):
            try:
                module.unregister()
            except Exception:
                pass
        raise


def unregister():
    for toolkit_id, _pref_attr, module in reversed(SUBADDONS):
        if toolkit_id in _enabled_subaddons:
            module.unregister()
            _enabled_subaddons.discard(toolkit_id)
    for module in reversed(_base_modules):
        module.unregister()


if __name__ == "__main__":
    register()
