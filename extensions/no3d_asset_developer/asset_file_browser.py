"""Reveal the active asset's containing folder in Blender's native browser."""
import os
import bpy

OPERATOR_ID = "wm.no3d_open_asset_file_browser"
FILE_OPERATOR_ID = "wm.no3d_reveal_asset_blend_file"
_FILTERS = ("folder", "blender", "image", "movie", "script", "font",
            "sound", "text", "volume")
_pending = set()
_draw_hook = None


def asset_blend_path(context):
    asset = getattr(context, "asset", None)
    if asset is None:
        raise ValueError("Select an asset in the Asset Browser")
    if getattr(asset, "is_online", False):
        raise ValueError("This online asset has no local source folder")
    local = getattr(asset, "local_id", None)
    if local:
        library = getattr(local, "library", None)
        path = bpy.path.abspath(library.filepath) if library else bpy.data.filepath
    else:
        path = getattr(asset, "full_library_path", "")
    if not path:
        raise ValueError("Save the asset's blend file first")
    path = os.path.normpath(bpy.path.abspath(path))
    if not os.path.isfile(path):
        raise ValueError("The asset's source blend file is unavailable")
    return path


def asset_folder(context):
    return os.path.dirname(asset_blend_path(context))


def apply_settings(params):
    params.display_type = 'LIST_VERTICAL'
    params.recursion_level = 'NONE'
    params.sort_method = 'FILE_SORT_ALPHA'
    params.use_sort_invert = False
    params.show_details_size = True
    params.show_details_datetime = True
    params.use_filter = True
    params.filter_search = ""
    params.filter_glob = ""
    params.show_hidden = False
    for kind in _FILTERS:
        setattr(params, "use_filter_" + kind, True)
    params.use_filter_backup = False


def reveal_folder(context, folder):
    return reveal_path(context, folder)


def reveal_path(context, folder):
    """Navigation is immediate; activation is deferred until Blender loads the list."""
    folder = os.path.normpath(folder)
    parent, name = os.path.split(folder)
    if not name or not os.path.exists(folder):
        raise ValueError("The source folder cannot be selected in its parent")
    window = context.window
    area = next((a for a in window.screen.areas
                 if a.type == 'FILE_BROWSER' and a.spaces.active.browse_mode == 'FILES'
                 and a.spaces.active.active_operator is None), None)
    if area is None:
        before = {w.as_pointer() for w in context.window_manager.windows}
        result = bpy.ops.screen.area_dupli('INVOKE_DEFAULT')
        created = [w for w in context.window_manager.windows if w.as_pointer() not in before]
        if 'FINISHED' not in result or not created:
            raise ValueError("Could not open a Blender File Browser window")
        window = created[0]
        area = next(iter(window.screen.areas))
        area.type = 'FILE_BROWSER'
        area.spaces.active.browse_mode = 'FILES'
    space = area.spaces.active
    attempts = 0
    navigated = False

    def finish():
        nonlocal attempts, navigated
        attempts += 1
        try:
            if area.type != 'FILE_BROWSER' or area.spaces.active != space or space.browse_mode != 'FILES':
                return done()
            with bpy.context.temp_override(window=window, area=area):
                params = space.params
                if params is None:
                    return retry()
                if not navigated:
                    apply_settings(params)
                    params.filename = ""
                    bpy.ops.file.select_bookmark(dir=parent + os.sep)
                    navigated = True
                    return retry()
                # Do not fight a user who navigates away while the list loads.
                if os.path.normpath(os.fsdecode(params.directory)) != parent:
                    return done()
                space.deselect_all()
                space.activate_file_by_relative_path(relative_path=name)
                selected = [f.relative_path.rstrip("/\\") for f in bpy.context.selected_files]
                if name in selected:
                    region = next((r for r in area.regions if r.type == 'WINDOW'), None)
                    if region:
                        with bpy.context.temp_override(region=region):
                            # Approach from below: native View Selected then aligns
                            # the row to the top, clamped at the end of the list.
                            bpy.ops.view2d.pan(deltay=-100000000)
                            bpy.ops.file.view_selected()
                    area.tag_redraw()
                    return done()
                return retry()
        except (ReferenceError, RuntimeError, TypeError):
            return done()

    def done():
        _pending.discard(finish)
        return None

    def retry():
        if attempts >= 100:
            print("[No3d] File Browser opened, but folder activation timed out:", folder)
            return done()
        return 0.1

    _pending.add(finish)
    bpy.app.timers.register(finish, first_interval=0.05)


class NO3D_AD_OT_open_asset_file_browser(bpy.types.Operator):
    bl_idname = OPERATOR_ID
    bl_label = "Reveal Asset Folder in Blender File Browser"
    bl_description = "Show the asset's source folder selected in its parent directory in Blender"

    @classmethod
    def poll(cls, context):
        space = context.space_data
        if not space or space.type != 'FILE_BROWSER' or space.browse_mode != 'ASSETS':
            return False
        try:
            asset_folder(context)
        except ValueError as exc:
            cls.poll_message_set(str(exc))
            return False
        return True

    def execute(self, context):
        try:
            reveal_folder(context, asset_folder(context))
        except (ValueError, RuntimeError) as exc:
            self.report({'ERROR'}, str(exc))
            return {'CANCELLED'}
        return {'FINISHED'}


class NO3D_AD_OT_reveal_asset_blend_file(bpy.types.Operator):
    bl_idname = FILE_OPERATOR_ID
    bl_label = "Reveal Blend File in Blender File Browser"
    bl_description = "Select the asset's source blend file and scroll it to the top in Blender File Browser"

    @classmethod
    def poll(cls, context):
        return NO3D_AD_OT_open_asset_file_browser.poll(context)

    def execute(self, context):
        try:
            reveal_path(context, asset_blend_path(context))
        except (ValueError, RuntimeError) as exc:
            self.report({'ERROR'}, str(exc))
            return {'CANCELLED'}
        return {'FINISHED'}


class _LayoutProxy:
    """Intercept just the native source row without copying Blender's panel."""
    def __init__(self, layout):
        object.__setattr__(self, "_layout", layout)

    def __setattr__(self, key, value):
        setattr(self._layout, key, value)

    def __getattr__(self, key):
        value = getattr(self._layout, key)
        if key in {"row", "column", "column_flow", "grid_flow", "box", "split"}:
            return lambda *a, **kw: _LayoutProxy(value(*a, **kw))
        return value

    def operator(self, operator, *args, **kwargs):
        result = self._layout.operator(operator, *args, **kwargs)
        if operator == "asset.open_containing_blend_file":
            self._layout.operator(OPERATOR_ID, text="", icon='FILE_FOLDER')
            self._layout.operator(FILE_OPERATOR_ID, text="", icon='FILE')
        return result


class _PanelProxy:
    def __init__(self, panel):
        self.layout = _LayoutProxy(panel.layout)
        self._panel = panel

    def __getattr__(self, name):
        return getattr(self._panel, name)


def register():
    global _draw_hook
    bpy.utils.register_class(NO3D_AD_OT_open_asset_file_browser)
    bpy.utils.register_class(NO3D_AD_OT_reveal_asset_blend_file)
    panel = getattr(bpy.types, "ASSETBROWSER_PT_metadata", None)
    if panel:
        callbacks = getattr(panel.draw, "_draw_funcs", None)
        original = callbacks[0] if callbacks else panel.draw

        def draw(self, context):
            original(_PanelProxy(self), context)

        if callbacks is not None:
            callbacks[0] = draw
        else:
            panel.draw = draw
        _draw_hook = (panel, original, draw)


def unregister():
    global _draw_hook
    for callback in tuple(_pending):
        if bpy.app.timers.is_registered(callback):
            bpy.app.timers.unregister(callback)
    _pending.clear()
    if _draw_hook:
        panel, original, wrapper = _draw_hook
        callbacks = getattr(panel.draw, "_draw_funcs", None)
        if callbacks is not None:
            for index, callback in enumerate(callbacks):
                if callback is wrapper:
                    callbacks[index] = original
        elif panel.draw is wrapper:
            panel.draw = original
        _draw_hook = None
    bpy.utils.unregister_class(NO3D_AD_OT_reveal_asset_blend_file)
    bpy.utils.unregister_class(NO3D_AD_OT_open_asset_file_browser)
