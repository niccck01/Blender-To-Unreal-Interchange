"""Static Mesh Toolkit subpackage — modularized for standalone extraction if needed."""

from . import operators, properties, ui

_modules = (properties, operators, ui)


def register():
    for module in _modules:
        module.register()


def unregister():
    for module in reversed(_modules):
        module.unregister()
