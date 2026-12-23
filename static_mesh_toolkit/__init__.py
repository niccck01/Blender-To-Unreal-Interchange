"""Static Mesh Toolkit subpackage — modularized for standalone extraction if needed."""

if "operators" in locals():
    import importlib

    importlib.reload(utils)
    importlib.reload(collision)
    importlib.reload(socket)
    importlib.reload(materials)
    importlib.reload(properties)
    importlib.reload(operators)
    importlib.reload(ui)
else:
    from . import collision, materials, operators, properties, socket, ui, utils

_modules = (properties, operators, ui)


def register():
    for module in _modules:
        module.register()


def unregister():
    try:
        materials.disable_debug_view()
    except Exception:
        pass
    for module in reversed(_modules):
        module.unregister()
