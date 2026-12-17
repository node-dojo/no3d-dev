"""Blender 5.3 user startup module for the top bar's scene creation button."""
import bpy
from bl_ui.space_topbar import TOPBAR_HT_upper_bar

WORLD = "DOJO WORLD"


def dojo_world():
    # Append only the World and its dependencies. Reuse the packed 8K HDR
    # on subsequent creations, with independent top-level World controls.
    source = bpy.data.worlds.get(WORLD)
    if source:
        return source.copy()
    path = bpy.utils.user_resource('CONFIG', path='startup.blend')
    with bpy.data.libraries.load(path, link=False) as (available, requested):
        if WORLD in available.worlds:
            requested.worlds = [WORLD]
    return requested.worlds[0] if requested.worlds else None


def configure(scene, screen):
    units = scene.unit_settings
    units.system = 'METRIC'
    units.scale_length = 0.001
    units.length_unit = 'MILLIMETERS'
    scene.render.engine = 'BLENDER_EEVEE'
    eevee = scene.eevee
    eevee.use_raytracing = True
    eevee.shadow_pool_size = '1024'
    eevee.fast_gi_thickness_near = 0.25
    rays = eevee.ray_tracing_options
    rays.use_backface_hit = False
    rays.backface_radiance_scale = 0.0
    rays.screen_trace_thickness = 0.2
    scene.view_settings.view_transform = 'Standard'
    scene.view_settings.look = 'Medium High Contrast'

    # View state belongs to the screen. Leave other workspaces untouched.
    for area in screen.areas:
        if area.type != 'VIEW_3D':
            continue
        view = area.spaces.active
        view.clip_end = 111000
        view.clip_start = 1
        view.overlay.grid_scale = 0.001
        view.lens = 222
        region = view.region_3d
        if region:
            if region.view_perspective == 'CAMERA':
                region.view_perspective = 'PERSP'
            region.view_location = (0, 0, 0)
            region.view_distance = 836.24
        area.tag_redraw()


class SCENE_OT_new_no3d(bpy.types.Operator):
    bl_idname = 'scene.new_no3d'
    bl_label = 'New No3d Scene'
    bl_description = 'Create an empty millimeter scene with Dojo lighting and EEVEE'
    bl_options = {'UNDO'}

    def execute(self, context):
        if 'FINISHED' not in bpy.ops.scene.new(type='NEW'):
            return {'CANCELLED'}
        scene = context.window.scene
        scene.name = 'No3d Scene'
        configure(scene, context.screen)
        try:
            world = dojo_world()
            if world:
                scene.world = world
            else:
                self.report({'WARNING'}, f'{WORLD} missing from startup.blend')
        except (OSError, RuntimeError, ValueError) as error:
            self.report({'WARNING'}, f'Created scene without Dojo lighting. {error}')
        return {'FINISHED'}


class TOPBAR_MT_no3d_scene(bpy.types.Menu):
    bl_label = 'New Scene'

    def draw(self, context):
        layout = self.layout
        layout.operator_context = 'EXEC_DEFAULT'
        for item in bpy.ops.scene.new.get_rna_type().properties['type'].enum_items:
            layout.operator('scene.new', text=item.name).type = item.identifier
            if item.identifier == 'NEW':
                layout.operator('scene.new_no3d')


class SCENE_OT_no3d_menu(bpy.types.Operator):
    bl_idname = 'scene.no3d_menu'
    bl_label = 'New Scene'
    bl_description = 'Create a scene or copy the current scene'
    bl_options = {'INTERNAL'}

    def execute(self, context):
        return bpy.ops.wm.call_menu(name=TOPBAR_MT_no3d_scene.__name__)


# The stock popup is generated from an operator enum, with no Menu.append.
# Forward the installed header drawing code, changing just template_ID's new button.
class _Layout:
    def __init__(self, layout):
        self.layout = layout

    def __getattr__(self, key):
        return getattr(self.layout, key)

    def template_ID(self, owner, prop, **kwargs):
        if prop == 'scene' and kwargs.get('new') == 'scene.new':
            kwargs['new'] = 'scene.no3d_menu'
        self.layout.template_ID(owner, prop, **kwargs)


class _Header:
    def __init__(self, header):
        self.header = header
        self.layout = _Layout(header.layout)

    def __getattr__(self, key):
        return getattr(self.header, key)


_classes = (SCENE_OT_new_no3d, TOPBAR_MT_no3d_scene, SCENE_OT_no3d_menu)
_original = None


def _draw_right(self, context):
    _original(_Header(self), context)


def register():
    global _original
    if _original is not None:
        return
    for cls in _classes:
        bpy.utils.register_class(cls)
    _original = TOPBAR_HT_upper_bar.draw_right
    TOPBAR_HT_upper_bar.draw_right = _draw_right


def unregister():
    global _original
    if TOPBAR_HT_upper_bar.draw_right is _draw_right:
        TOPBAR_HT_upper_bar.draw_right = _original
    _original = None
    for cls in reversed(_classes):
        bpy.utils.unregister_class(cls)
