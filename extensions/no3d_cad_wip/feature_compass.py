"""Insert an object-bound tool in the editor's current (possibly nested) tree."""
from contextvars import ContextVar

import bpy
from bpy.props import EnumProperty, IntProperty, IntVectorProperty, StringProperty

from . import attributes, compass, contexts, library, node_compass

_source = ContextVar('feature_source', default='')
_object_items = []
PRESETS = (
    ('Relative', 'Relative', 'Embed geometry relative to the object owning this graph'),
    ('Original', 'Original', 'Embed geometry in the source object’s original space'),
)


def sources(c):
    owner = contexts.object_from_context(c)
    root = c.space_data.node_tree
    # A shared pinned tree may not have a unique editor ID.
    return [obj for obj in c.scene.objects if obj != owner and
            (owner is not None or not any(m.type == 'NODES' and m.node_group == root
                                          for m in obj.modifiers))]


def choices(self, c):
    global _object_items
    _object_items = [(str(o.session_uid), o.name, o.type, o.session_uid) for o in sources(c)]
    return _object_items


def destination(c):
    tree = contexts.edited_geometry_tree(c)
    return bool(tree and tree.is_editable)


class NODE_OT_no3d_feature_insert(bpy.types.Operator):
    bl_idname = 'node.no3d_feature_insert'
    bl_label = 'Insert F-Tool Embed'
    bl_options = {'UNDO'}
    source: StringProperty(options={'SKIP_SAVE'})
    preset: EnumProperty(items=PRESETS, options={'SKIP_SAVE'})

    @classmethod
    def poll(cls, c):
        return destination(c)

    def execute(self, c):
        obj = next((o for o in sources(c) if str(o.session_uid) == self.source), None)
        if obj is None:
            self.report({'WARNING'}, 'Choose a source object in this scene')
            return {'CANCELLED'}
        tree = c.space_data.edit_tree
        item = None
        try:
            group = library.get_ftool_embed_group()
            if group is None:
                raise RuntimeError('Could not load the bundled F-Tool Embed')
            item = node_compass.node(tree, 'GeometryNodeGroup', *contexts.node_cursor_location(c),
                                     width=max(210, group.default_group_node_width))
            item.node_tree = group
            item.inputs['Object'].default_value = obj
            item.inputs['Menu'].default_value = self.preset
            attributes.tag_node_edit_for_mesh_undo(c)
        except (RuntimeError, ValueError, TypeError, KeyError, AttributeError) as exc:
            if item is not None:
                tree.nodes.remove(item)
            self.report({'ERROR'}, str(exc))
            return {'CANCELLED'}
        for n in tree.nodes:
            n.select = n == item
        tree.nodes.active = item
        return {'FINISHED'}


class NODE_OT_no3d_feature_choose(bpy.types.Operator):
    bl_idname = 'node.no3d_feature_choose'
    bl_label = 'Choose Tool Object'
    bl_property = 'source'
    source: EnumProperty(items=choices, options={'SKIP_SAVE'})
    anchor: IntVectorProperty(size=2, options={'HIDDEN', 'SKIP_SAVE'})
    first_row: IntProperty(default=-1, options={'HIDDEN', 'SKIP_SAVE'})

    def invoke(self, c, event):
        if self.properties.is_property_set('source'):
            return self.execute(c)
        c.window_manager.invoke_search_popup(self)
        return {'FINISHED'}

    def execute(self, c):
        return bpy.ops.node.no3d_feature_pie('INVOKE_DEFAULT', source=self.source,
                                             anchor=tuple(self.anchor), first_row=self.first_row)


class NO3D_MODELING_MT_feature_compass(bpy.types.Menu):
    bl_label = 'Feature Tools'

    def draw(self, c):
        objects = sources(c)
        uid = _source.get()
        target = next((o for o in objects if str(o.session_uid) == uid), None) if uid else c.active_object
        if target not in objects:
            target = None
        pie = self.layout.menu_pie()
        left = compass.section(pie, 12)
        right = compass.section(pie, 15)
        bottom = compass.section(pie, 12)
        top = compass.section(pie, 12)
        left.label(text=target.name if target else 'Choose a tool object', icon='OBJECT_DATA')
        right.label(text='Scene Objects', icon='SCENE_DATA')
        anchor, first = node_compass._drawing.get()
        start = node_compass.first_visible(objects.index(target) if target else 0, len(objects), first)

        def choose(label, icon, selected=False):
            op = right.operator('node.no3d_feature_choose', text=label, icon=icon, depress=selected)
            if anchor is not None:
                op.anchor = anchor
            op.first_row = start
            return op

        for obj in objects[start:start+5]:
            choose(obj.name, 'OBJECT_DATA', obj == target).source = str(obj.session_uid)
        if len(objects) > 5:
            choose('All objects…', 'VIEWZOOM')
        if not objects:
            right.label(text='No other scene objects')
        top.label(text='F-Tool Embed', icon='NODETREE')
        if target:
            for key, label, _ in PRESETS:
                op = top.operator('node.no3d_feature_insert', text=label, icon='LINKED')
                op.source, op.preset = str(target.session_uid), key
        else:
            top.label(text='Select a source to see presets')
        bottom.operator('no3d_cad.feature_tool_search', text='Other Feature Tools…', icon='VIEWZOOM')


class NODE_OT_no3d_feature_pie(bpy.types.Operator):
    bl_idname = 'node.no3d_feature_pie'
    bl_label = 'Feature Tools'
    bl_description = 'Choose a scene object and insert a configured tool in this Geometry Nodes tree'
    source: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    anchor: IntVectorProperty(size=2, options={'HIDDEN', 'SKIP_SAVE'})
    first_row: IntProperty(default=-1, options={'HIDDEN', 'SKIP_SAVE'})

    @classmethod
    def poll(cls, c):
        return destination(c)

    def invoke(self, c, event):
        pointer = (event.mouse_x, event.mouse_y)
        anchor = pointer
        if self.properties.is_property_set('anchor'):
            anchor = tuple(self.anchor)
        elif c.region.type == 'WINDOW':
            c.space_data.cursor_location_from_region(event.mouse_region_x, event.mouse_region_y)
        token = _source.set(self.source)
        try:
            return node_compass.show_pie(c.window, pointer, anchor, self.first_row,
                                         'NO3D_MODELING_MT_feature_compass')
        finally:
            _source.reset(token)


def draw_add(self, c):
    if destination(c):
        self.layout.operator_context = 'INVOKE_REGION_WIN'
        self.layout.operator('node.no3d_feature_pie', text='Feature Tools', icon='NODETREE')


CLASSES = (NODE_OT_no3d_feature_insert, NODE_OT_no3d_feature_choose,
           NO3D_MODELING_MT_feature_compass, NODE_OT_no3d_feature_pie)
