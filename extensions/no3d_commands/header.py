"""A local adapter around Blender's own 3D header drawing function."""

from types import FunctionType

import bpy

ANCHOR = "VIEW3D_PT_object_type_visibility"
ICON = "KEY_COMMAND"
_hook = None


def _draw_lists(draw):
    callbacks = getattr(draw, "_draw_funcs", ())
    yield callbacks
    # A header override may delegate to an earlier Blender draw list.
    # Only look at functions directly referenced by the override.
    for callback in callbacks:
        if isinstance(callback, FunctionType):
            for name in callback.__code__.co_names:
                delegated = callback.__globals__.get(name)
                if isinstance(delegated, FunctionType) and hasattr(delegated, "_draw_funcs"):
                    yield delegated._draw_funcs


def _native_callbacks(draw):
    for callbacks in _draw_lists(draw):
        for native in callbacks:
            if (
                isinstance(native, FunctionType)
                and native.__module__ == "bl_ui.space_view3d"
                and native.__qualname__ == "VIEW3D_HT_header.draw"
                and ANCHOR in native.__code__.co_consts
            ):
                return callbacks, native
    return None


class _Proxy:
    def __init__(self, original):
        self._original = original

    def __getattr__(self, name):
        return getattr(self._original, name)


class _Layout(_Proxy):
    inserted = False

    def button(self, operator):
        row = self._original.row(align=True)
        row.operator_context = "INVOKE_REGION_WIN"
        row.operator(operator, text="", icon=ICON)
        self.inserted = True

    def popover(self, *args, **kwargs):
        if not self.inserted and kwargs.get("panel") == ANCHOR:
            self.button(self.operator_id)
        return self._original.popover(*args, **kwargs)


def register(operator):
    global _hook
    header = bpy.types.VIEW3D_HT_header

    def append_button(self, context):
        _Layout(self.layout).button(operator)

    # Blender exposes prepend/append but no public insertion slot at this location.
    header.append(append_button)
    found = _native_callbacks(header.draw)
    if not found:
        _hook = (None, append_button, None)
        return
    header.remove(append_button)
    callbacks, original = found

    def draw(self, context):
        proxy = _Proxy(self)
        proxy.layout = _Layout(self.layout)
        proxy.layout.operator_id = operator
        original(proxy, context)
        if not proxy.layout.inserted:
            proxy.layout.button(operator)

    callbacks[callbacks.index(original)] = draw
    _hook = (callbacks, draw, original)


def unregister():
    global _hook
    callbacks, draw, original = _hook
    if callbacks is None:
        bpy.types.VIEW3D_HT_header.remove(draw)
    elif draw in callbacks:
        callbacks[callbacks.index(draw)] = original
    _hook = None
