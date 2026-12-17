"""Reversible status-bar warning for Standard Precision Modeling scene units."""
import json
import math
import bpy

COLOR = (122 / 255, 4 / 255, 6 / 255, 1.0)
_saved = None
_handler_registered = False


def matches(scene):
    units = scene.unit_settings
    return (units.system == 'METRIC' and
            math.isclose(units.scale_length, 0.001, rel_tol=1e-6, abs_tol=1e-10) and
            units.length_unit == 'MILLIMETERS')


def preferences():
    addon = bpy.context.preferences.addons.get(__package__)
    return addon.preferences if addon else None


def enabled():
    prefs = preferences()
    return getattr(prefs, 'precision_status_warning', True)


def _redraw():
    if not bpy.app.background:
        for window in bpy.context.window_manager.windows:
            with bpy.context.temp_override(window=window):
                bpy.ops.wm.redraw_timer(type='DRAW_WIN_SWAP', iterations=1)


def _restore():
    global _saved
    if _saved is None:
        return
    space = bpy.context.preferences.themes[0].statusbar.space
    # Preserve a theme color the user changed while the warning was visible.
    for prop, original in _saved.items():
        if all(abs(a-b) < 1 / 255 for a,b in zip(getattr(space, prop), COLOR)):
            setattr(space, prop, original)
    _saved = None
    _redraw()
    prefs = preferences()
    if prefs:
        prefs.precision_status_original = ""


def _tick():
    global _saved
    if bpy.app.background:
        return 0.5
    prefs = preferences()
    space = bpy.context.preferences.themes[0].statusbar.space
    if _saved is None and prefs and prefs.precision_status_original:
        # A preferences save during a warning stores its baseline alongside it.
        try:
            previous = json.loads(prefs.precision_status_original)
            if isinstance(previous, dict) and set(previous) == {"header", "back"}:
                _saved = previous
                _restore()
        except (ValueError, TypeError):
            prefs.precision_status_original = ""
    # Blender themes are shared across windows in the same process. Warn if
    # any visible window has a nonstandard scene, rather than falsely reassure.
    warn = enabled() and any(not matches(w.scene) for w in bpy.context.window_manager.windows)
    _set_warning(warn)
    return 0.5


def _set_warning(warn):
    global _saved
    prefs = preferences()
    space = bpy.context.preferences.themes[0].statusbar.space
    if warn:
        current = {prop: tuple(getattr(space, prop)) for prop in ("header", "back")}
        if _saved is None:
            _saved = current
        else:
            for prop, value in current.items():
                if any(abs(a-b)>1 / 255 for a,b in zip(value, COLOR)):
                    _saved[prop] = value
        if prefs:
            encoded = json.dumps(_saved)
            if prefs.precision_status_original != encoded:
                prefs.precision_status_original = encoded
        changed = False
        for prop, value in current.items():
            if any(abs(a-b)>1 / 255 for a,b in zip(value, COLOR)):
                setattr(space, prop, COLOR[:len(value)])
                changed = True
        if changed:
            _redraw()
    else:
        _restore()
    return 0.5


def _draw_status(self, context):
    if enabled() and not matches(context.scene):
        row = self.layout.row()
        row.alert = True
        row.label(text="Units: not Standard Precision Modeling", icon='ERROR')


class NO3D_AD_OT_toggle_precision_status(bpy.types.Operator):
    bl_idname = "wm.no3d_toggle_precision_status"
    bl_label = "Precision Units Warning"
    bl_description = "Warn in red unless scene units are Metric, scale 0.001, and Millimeters"

    def execute(self, context):
        prefs = preferences()
        if not prefs:
            return {'CANCELLED'}
        prefs.precision_status_warning = not enabled()
        context.preferences.is_dirty = True
        _tick()
        return {'FINISHED'}


class NO3D_AD_PT_precision_status(bpy.types.Panel):
    bl_label = "Standard Precision Modeling"
    bl_idname = "NO3D_AD_PT_precision_status"
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = "NO3D Dev"

    def draw(self, context):
        layout = self.layout
        layout.operator("wm.no3d_toggle_precision_status",
                        text="Precision Units Warning",
                        icon='CHECKBOX_HLT' if enabled() else 'CHECKBOX_DEHLT',
                        depress=enabled())
        layout.label(text="Metric · 0.001 · Millimeters")
        layout.label(text="Scene settings match" if matches(context.scene) else "Scene settings do not match",
                     icon='CHECKMARK' if matches(context.scene) else 'ERROR')


_CLASSES = (NO3D_AD_OT_toggle_precision_status, NO3D_AD_PT_precision_status)


def register():
    global _handler_registered
    for cls in _CLASSES:
        bpy.utils.register_class(cls)
    bpy.types.STATUSBAR_HT_header.append(_draw_status)
    _handler_registered = True
    bpy.app.timers.register(_tick, first_interval=0.1, persistent=True)


def unregister():
    global _handler_registered
    if bpy.app.timers.is_registered(_tick):
        bpy.app.timers.unregister(_tick)
    _restore()
    if _handler_registered:
        bpy.types.STATUSBAR_HT_header.remove(_draw_status)
        _handler_registered = False
    for cls in reversed(_CLASSES):
        bpy.utils.unregister_class(cls)
