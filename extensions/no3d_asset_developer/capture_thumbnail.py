"""Asset ownership and destinations for camera and Node Editor thumbnails."""
import os
import shutil
import uuid
import bpy
from bpy.props import StringProperty, IntProperty, BoolProperty
from . import operators, utils, wip_sync


def camera_tools_available():
    try:
        bpy.ops.render.no3d_capture_file.get_rna_type()
        return True
    except (AttributeError, RuntimeError):
        return False


def resolve_asset(context, name='', id_type=''):
    if name:
        return next((a for a in utils.get_all_visible_assets(None, 'ALL')
                     if a.name == name and a.bl_rna.identifier == id_type), None)
    # An explicit browser selection must never fall through to a different object.
    handle = getattr(context, 'asset', None)
    if handle is not None:
        return getattr(handle, 'local_id', None)
    # Capture N-panel: use the selected local browser asset before a scene fallback.
    for area in context.screen.areas if context.screen else []:
        if area.type == 'FILE_BROWSER' and area.ui_type == 'ASSETS':
            region = next((r for r in area.regions if r.type == 'WINDOW'), None)
            if region:
                with context.temp_override(area=area, region=region):
                    handle = getattr(context, 'asset', None)
                    if handle is not None:
                        return getattr(handle, 'local_id', None)
    return operators._get_active_asset(context)


def thumbnail_filename(asset):
    name = asset.name
    if name in {'.', '..'} or any(c in name for c in ('/', '\\', '\0')):
        raise ValueError('Asset name contains a folder separator; rename it before exporting')
    return f'icon_{name}.png'


def thumbnail_paths(asset):
    """Choose destinations for a new capture without requiring a saved project."""
    filename = thumbnail_filename(asset)
    root = wip_sync.get_wip_folder()
    if bpy.data.filepath:
        project = os.path.dirname(bpy.data.filepath)
        capture_path = os.path.join(project, filename)
        root = root or os.path.join(project, 'assets')
    else:
        # Keep full-resolution captures beyond Blender's temporary session and
        # the first Save As. Unique folders isolate captures from other assets
        # and unsaved documents, even when their names are identical.
        storage = bpy.utils.user_resource('DATAFILES', path='no3d_asset_developer/thumbnails', create=True)
        if not storage:
            raise ValueError('Blender user data folder is unavailable for thumbnail storage')
        capture_path = os.path.join(storage, uuid.uuid4().hex, filename)
    asset_path = os.path.join(root, asset.name, filename) if root else capture_path
    return capture_path, asset_path


def apply_thumbnail(context, asset, capture_path, asset_path):
    """Keep the full-size PNG and link it to the new Blender preview for export."""
    os.makedirs(os.path.dirname(asset_path), exist_ok=True)
    if os.path.realpath(capture_path) != os.path.realpath(asset_path):
        shutil.copy2(capture_path, asset_path)
    with context.temp_override(id=asset):
        result = bpy.ops.ed.lib_id_load_custom_preview(filepath=capture_path)
    if 'FINISHED' not in result:
        raise RuntimeError('PNG saved but Blender could not apply the asset preview')
    asset['no3d_capture_thumbnail_path'] = (
        bpy.path.relpath(capture_path) if bpy.data.filepath else capture_path)
    asset['no3d_capture_thumbnail_signature'] = utils.thumbnail_preview_signature(asset)
    for screen in bpy.data.screens:
        for area in screen.areas:
            area.tag_redraw()
    return f'Thumbnail applied to {asset.name}'


def viewport_area(context):
    if context.area and context.area.type == 'VIEW_3D':
        return context.area
    return max((a for a in context.screen.areas if a.type == 'VIEW_3D'),
               key=lambda a: a.width * a.height, default=None)


class RENDER_OT_no3d_capture_thumbnail_active(bpy.types.Operator):
    bl_idname = 'render.no3d_capture_thumbnail_active'
    bl_label = 'Capture Render Thumbnail - Active Camera'
    bl_description = 'Render and apply a transparent asset preview with viewport visibility, including in unsaved projects'
    asset_name: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    asset_type: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})

    @classmethod
    def poll(cls, context):
        return context.scene is not None and context.scene.camera is not None and camera_tools_available()

    def execute(self, context):
        try:
            asset = resolve_asset(context, self.asset_name, self.asset_type)
            if asset is None or not asset.asset_data or asset.library:
                raise ValueError('Select a local, editable asset for its thumbnail')
            capture_path, asset_path = thumbnail_paths(asset)
            area = viewport_area(context)
            if area is None:
                raise ValueError('Open a 3D viewport for capture visibility')
            region = next(r for r in area.regions if r.type == 'WINDOW')
            with context.temp_override(area=area, region=region):
                result = bpy.ops.render.no3d_capture_file(
                    filepath=capture_path, long_edge=context.scene.no3d_thumbnail_resolution,
                    transparent=True, copy_to_clipboard=context.scene.no3d_thumbnail_clipboard)
            if 'FINISHED' not in result:
                return {'CANCELLED'}
            self.report({'INFO'}, apply_thumbnail(context, asset, capture_path, asset_path))
            return {'FINISHED'}
        except Exception as exc:
            self.report({'ERROR'}, str(exc))
            return {'CANCELLED'}


class VIEW3D_OT_no3d_capture_thumbnail_boundary(bpy.types.Operator):
    bl_idname = 'view3d.no3d_capture_thumbnail_boundary'
    bl_label = 'Capture Render Thumbnail - Draw Boundary'
    bl_description = 'Draw once in the viewport to render and apply an asset thumbnail; keep the new camera'

    @classmethod
    def poll(cls, context):
        return context.screen is not None and camera_tools_available()

    def invoke(self, context, event):
        try:
            asset = resolve_asset(context)
            if asset is None or not asset.asset_data or asset.library:
                raise ValueError('Select a local, editable asset for its thumbnail')
            thumbnail_filename(asset)
            if viewport_area(context) is None:
                raise ValueError('Open a 3D viewport to draw the boundary')
            self._asset_name = asset.name
            self._asset_type = asset.bl_rna.identifier
            context.window.cursor_modal_set('CROSSHAIR')
            context.window_manager.modal_handler_add(self)
            self.report({'INFO'}, 'Draw a square thumbnail. Shift+Command: free aspect; Shift: precision; Space: move; Esc: cancel.')
            return {'RUNNING_MODAL'}
        except Exception as exc:
            self.report({'ERROR'}, str(exc))
            return {'CANCELLED'}

    def cancel(self, context):
        context.window.cursor_modal_restore()

    def modal(self, context, event):
        if event.type in {'ESC', 'RIGHTMOUSE'}:
            self.cancel(context)
            return {'CANCELLED'}
        if event.type == 'LEFTMOUSE' and event.value == 'PRESS':
            for area in context.window.screen.areas:
                if area.type != 'VIEW_3D':
                    continue
                region = next((r for r in area.regions if r.type == 'WINDOW'), None)
                if region is None:
                    continue
                x, y = event.mouse_x - region.x, event.mouse_y - region.y
                if not (0 <= x < region.width and 0 <= y < region.height):
                    continue
                self.cancel(context)
                try:
                    with context.temp_override(area=area, region=region):
                        result = bpy.ops.view3d.draw_camera_frame(
                            'INVOKE_DEFAULT', start_drag=True, start_x=x, start_y=y,
                            long_edge_px=context.scene.no3d_thumbnail_resolution,
                            diagonal_guides=context.scene.no3d_thumbnail_diagonal_guides,
                            thirds_guides=context.scene.no3d_thumbnail_thirds_guides,
                            thumbnail_asset_name=self._asset_name, thumbnail_asset_type=self._asset_type)
                    return {'FINISHED'} if 'RUNNING_MODAL' in result else {'CANCELLED'}
                except Exception as exc:
                    self.report({'ERROR'}, str(exc))
                    return {'CANCELLED'}
        return {'RUNNING_MODAL'}


def draw_preview_menu(self, context):
    self.layout.separator()
    self.layout.operator_context = 'INVOKE_DEFAULT'
    self.layout.operator('render.no3d_capture_thumbnail_active', icon='RENDER_STILL')
    self.layout.operator('view3d.no3d_capture_thumbnail_boundary', icon='SELECT_SET')
    self.layout.operator('no3d.node_screenshot_thumbnail',
                         text='Capture Node Thumbnail - Draw Boundary', icon='NODETREE')


CLASSES = (RENDER_OT_no3d_capture_thumbnail_active, VIEW3D_OT_no3d_capture_thumbnail_boundary)


def register():
    bpy.types.Scene.no3d_thumbnail_resolution = IntProperty(name='Resolution', default=2048, min=16, max=16384, subtype='PIXEL')
    bpy.types.Scene.no3d_thumbnail_clipboard = BoolProperty(name='Clipboard', default=True)
    bpy.types.Scene.no3d_thumbnail_diagonal_guides = BoolProperty(name='Diagonal Crosshair', default=True, description='Connect opposite marquee corners through the center')
    bpy.types.Scene.no3d_thumbnail_thirds_guides = BoolProperty(name='Rule of Thirds', default=True, description='Show horizontal and vertical thirds in the marquee')
    for cls in CLASSES:
        bpy.utils.register_class(cls)
    bpy.types.ASSETBROWSER_MT_metadata_preview_menu.append(draw_preview_menu)
    # Rebuild buttons after operator RNA replacement during a live reload.
    for screen in getattr(bpy.data, "screens", ()):
        for area in screen.areas:
            area.tag_redraw()


def unregister():
    bpy.types.ASSETBROWSER_MT_metadata_preview_menu.remove(draw_preview_menu)
    for cls in reversed(CLASSES):
        bpy.utils.unregister_class(cls)
    del bpy.types.Scene.no3d_thumbnail_resolution
    del bpy.types.Scene.no3d_thumbnail_clipboard
    del bpy.types.Scene.no3d_thumbnail_diagonal_guides
    del bpy.types.Scene.no3d_thumbnail_thirds_guides
