"""Static Mesh Toolkit subpackage — modularized for standalone extraction if needed."""

if "operators" in locals():
    import importlib

    importlib.reload(utils)
    importlib.reload(collision)
    importlib.reload(socket)
    importlib.reload(properties)
    importlib.reload(operators)
    importlib.reload(ui)
else:
    from . import collision, operators, properties, socket, ui, utils

_modules = (properties, operators, ui)


def register():
    for module in _modules:
        module.register()


def unregister():
    for module in reversed(_modules):
        module.unregister()
