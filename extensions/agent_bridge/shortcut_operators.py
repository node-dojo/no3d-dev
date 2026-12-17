# SPDX-License-Identifier: GPL-3.0-or-later
"""Native shortcut UI aliases; legacy operator IDs remain callable.

Blender guesses a new shortcut's keymap from the operator namespace. Custom
namespaces do not participate. Aliases reuse the actual implementation,
including RNA properties, poll, invoke and modal behavior. No keys are created.
This small utility is intentionally local to each independently installable addon.
"""
import sys

_aliases = {}
_classes = []


def register(package, prefixes, namespace="wm", overrides=None):
    import bpy
    overrides = overrides or {}
    originals = {}
    for name, module in tuple(sys.modules.items()):
        if name != package and not name.startswith(package + "."):
            continue
        for cls in tuple(vars(module).values()):
            if not isinstance(cls, type) or not issubclass(cls, bpy.types.Operator):
                continue
            if not cls.__module__.startswith(package + ".") and cls.__module__ != package:
                continue
            old_id = cls.__dict__.get("bl_idname", "")
            if old_id.partition(".")[0] in prefixes and cls.is_registered:
                originals[old_id] = cls
    try:
        for old_id, original in sorted(originals.items()):
            new_id = overrides.get(old_id, namespace + "." + old_id.replace(".", "_"))
            prefix, action = new_id.split(".")
            # Never subclass an already registered Operator: Blender can replace
            # its RNA Python-class pointer, breaking calls to the legacy ID.
            attrs = {key: value for key, value in vars(original).items()
                     if key not in {"__dict__", "__weakref__", "bl_rna"}}
            attrs.update(bl_idname=new_id, __module__=original.__module__)
            alias = type(prefix.upper() + "_OT_" + action, original.__bases__, attrs)
            bpy.utils.register_class(alias)
            _classes.append(alias)
            _aliases[old_id] = new_id
    except Exception:
        unregister()
        raise


def unregister():
    import bpy
    for cls in reversed(_classes):
        bpy.utils.unregister_class(cls)
    _classes.clear()
    _aliases.clear()


def operator_id(idname, context="INVOKE_DEFAULT"):
    """Resolve a stable button ID without inspecting live keymap RNA.

    Keymap property wrappers may be invalid after operator reload; dereferencing
    them during panel drawing can crash Blender below Python's exception layer.
    Legacy operators and bindings remain registered and callable. Keep context
    in the signature for existing callers, but always draw the assignable alias.
    """
    return _aliases.get(idname, idname)
