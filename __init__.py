bl_info = {
    "name": "Interchange - Blender to Unreal",
    "author": "Interchange contributors",
    "version": (1, 0, 0),
    "blender": (5, 0, 0),
    "location": "View3D > Sidebar > Unreal Interchange",
    "description": "Export the selected collection as a static mesh into a running Unreal Engine editor",
    "category": "Import-Export",
}

import bpy

from . import operators, prefs, properties, ui

_modules = (prefs, properties, operators, ui)


def register():
    for module in _modules:
        module.register()


def unregister():
    for module in reversed(_modules):
        module.unregister()


if __name__ == "__main__":
    register()
