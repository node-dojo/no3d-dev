"""Reversible Asset Browser and picker colors, including native list widgets."""
import json

import bpy
from bpy.props import EnumProperty, FloatVectorProperty


# Blender exposes these theme colors as COLOR_GAMMA.
def _color(hex_value):
    return tuple(byte / 255 for byte in bytes.fromhex(hex_value))


_PAPER_HEX = 'F1F0EB'
_PAPER = _color(_PAPER_HEX)
_INK = _color('111111')
_YELLOW = _color('F5FF00')
_CLEAR = (*_PAPER, 0.0)
_MODES = (
    ('THEME', "Theme", "Restore the original theme colors and keep the saved custom color"),
    ('SITE', "NO3D", "Light paper, dark labels and icons, and yellow selection. "
                     "Blender shares list colors with other editors while this browser is visible"),
    ('CUSTOM', "Custom", "Recall your custom color"),
)
_last_role = None
_last_theme = None


def _site_slots(theme):
    """Yield stable keys, RNA owners, properties and NO3D values."""
    browser = theme.file_browser
    yield 'back', browser.space, 'back', _PAPER
    yield 'text', browser.space, 'text', _INK
    yield 'text_hi', browser.space, 'text_hi', _INK
    yield 'alternate', browser, 'row_alternate', _CLEAR
    if hasattr(browser, 'selected_file'):
        # Blender 5.2 uses its own tile selection and text colors.
        yield 'selected_file', browser, 'selected_file', _YELLOW
        yield 'title', browser.space, 'title', _INK
    else:
        # 5.3 draws filenames, type badges and placeholder icons with List Item.
        # Blender adds opacity on hover, so use paper RGB even at zero alpha.
        widget = theme.user_interface.wcol_list_item
        for name, value in (
            ('text', _INK), ('text_sel', _INK),
            ('inner', _CLEAR), ('inner_sel', (*_YELLOW, 1.0)),
            ('outline', _CLEAR), ('outline_sel', (*_INK, 1.0)),
            ('show_shaded', False),
        ):
            yield 'list.' + name, widget, name, value


def mode_property(name):
    return EnumProperty(name=name, items=_MODES, default='THEME', update=_refresh)


def color_property(mode):
    def on_color(prefs, context):
        if getattr(prefs, mode) != 'CUSTOM':
            setattr(prefs, mode, 'CUSTOM')
        else:
            _refresh(prefs, context)

    return FloatVectorProperty(name="Custom Background", subtype='COLOR_GAMMA',
                               size=3, min=0, max=1, default=(0.5,) * 3, update=on_color)


def _role(wm):
    """A modal file picker wins. A persistent Files pane yields to an asset grid."""
    role = None
    for window in getattr(wm, 'windows', ()):
        for area in window.screen.areas:
            if area.type != 'FILE_BROWSER':
                continue
            space = area.spaces.active
            if space.browse_mode == 'ASSETS':
                role = 'library'
            elif space.active_operator is not None:
                return 'picker'
            elif role is None:
                role = 'picker'
    return role


def _same(a, b):
    if isinstance(a, bool):
        return a is b
    return len(a) == len(b) and all(abs(x - y) < 0.5 / 255 for x, y in zip(a, b))


def _saved_slots(prefs, theme):
    if prefs.browser_color_restore:
        try:
            saved = json.loads(prefs.browser_color_restore)
            if saved['theme'] == theme.filepath:
                # Migrate a saved background-only override from earlier builds.
                slots = saved.get('slots')
                return slots if isinstance(slots, dict) else {'back': saved}
        except (ValueError, TypeError, KeyError, AttributeError):
            pass
    return {}


def _baseline(current, saved):
    # A manual edit to one color must not discard the other original values.
    try:
        if saved and _same(current, saved['applied']):
            original = saved['original']
            if isinstance(current, bool):
                return original if isinstance(original, bool) else current
            if len(original) == len(current):
                return tuple(float(v) for v in original)
    except (ValueError, TypeError, KeyError):
        pass
    return current


def _original(prefs, theme):
    return _baseline(tuple(theme.file_browser.space.back), _saved_slots(prefs, theme).get('back'))


def _apply(prefs, context, role):
    global _last_role, _last_theme
    theme = context.preferences.themes[0]
    saved = _saved_slots(prefs, theme)
    mode = getattr(prefs, role + '_background_mode') if role else 'THEME'
    changed = False
    slots = {}
    for key, owner, prop, site in _site_slots(theme):
        read = bool if isinstance(site, bool) else tuple
        current = read(getattr(owner, prop))
        original = _baseline(current, saved.get(key))
        desired = original
        if mode == 'SITE':
            desired = site
        elif mode == 'CUSTOM' and key == 'back':
            desired = tuple(getattr(prefs, role + '_background_color'))
        if not _same(current, desired):
            setattr(owner, prop, desired)
            changed = True
        if not _same(original, desired):
            slots[key] = dict(original=original, applied=read(getattr(owner, prop)))

    if changed:
        wm = getattr(context, 'window_manager', None)
        for window in getattr(wm, 'windows', ()):
            for area in window.screen.areas:
                area.tag_redraw()
    # A preferences save while the override is visible must keep the real baseline.
    state = json.dumps(dict(theme=theme.filepath, slots=slots)) if slots else ''
    if prefs.browser_color_restore != state:
        prefs.browser_color_restore = state
    _last_role = role
    _last_theme = theme.filepath


def _refresh(prefs, context):
    _apply(prefs, context, _role(context.window_manager))
    register()


def _tick():
    context = bpy.context
    addon = context.preferences.addons.get(__package__)
    if not addon or not addon.preferences:
        return None
    prefs = addon.preferences
    if prefs.library_background_mode == prefs.picker_background_mode == 'THEME':
        if prefs.browser_color_restore:
            _apply(prefs, context, None)
        return None
    role = _role(context.window_manager)
    if (role != _last_role or context.preferences.themes[0].filepath != _last_theme
            or role is None and prefs.browser_color_restore):
        _apply(prefs, context, role)
    return 0.2


def register():
    if not bpy.app.timers.is_registered(_tick):
        bpy.app.timers.register(_tick, first_interval=0.15, persistent=True)


def unregister():
    global _last_role, _last_theme
    if bpy.app.timers.is_registered(_tick):
        bpy.app.timers.unregister(_tick)
    addon = bpy.context.preferences.addons.get(__package__)
    if addon and addon.preferences and addon.preferences.browser_color_restore:
        _apply(addon.preferences, bpy.context, None)
    _last_role = _last_theme = None


def _draw_choices(layout, prefs, role, original):
    prop = role + '_background_mode'
    row = layout.row(align=True)
    row.template_node_socket(color=(*original, 1.0))
    row.prop_enum(prefs, prop, 'THEME')
    row.template_node_socket(color=(*_PAPER, 1.0))
    row.prop_enum(prefs, prop, 'SITE')
    row = layout.row(align=True)
    row.prop_enum(prefs, prop, 'CUSTOM')
    row.prop(prefs, role + '_background_color', text='')


def draw(layout, context):
    addon = context.preferences.addons.get(__package__)
    if not addon:
        return
    prefs = addon.preferences
    original = _original(prefs, context.preferences.themes[0])
    header, body = layout.panel("NO3D_AD_library_background", default_closed=False)
    header.label(text="Library Background")
    if body:
        _draw_choices(body, prefs, 'library', original)
        header, picker = body.panel("NO3D_AD_picker_background", default_closed=True)
        header.label(text="File Picker Background")
        if picker:
            _draw_choices(picker, prefs, 'picker', original)
            picker.label(text="Shared while a picker is open", icon='INFO')
