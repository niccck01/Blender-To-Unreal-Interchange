bl_info = {
    "name": "Tame Toolkit",
    "author": "Tame Toolkit contributors",
    "version": (1, 0, 0),
    "blender": (5, 0, 0),
    "location": "View3D > Sidebar > Tame Toolkit",
    "description": "Modular Unreal Engine static mesh tools and one-click Interchange export",
    "category": "Import-Export",
}

from . import interchange, prefs, static_mesh_toolkit, toolkit_ui

_modules = (prefs, toolkit_ui, interchange, static_mesh_toolkit)


def register():
    registered = []
    try:
        for module in _modules:
            module.register()
            registered.append(module)
    except Exception:
        for module in reversed(registered):
            try:
                module.unregister()
            except Exception:
                pass
        raise


def unregister():
    for module in reversed(_modules):
        module.unregister()


if __name__ == "__main__":
    register()
