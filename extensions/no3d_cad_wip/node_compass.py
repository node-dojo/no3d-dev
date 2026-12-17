"""Native attribute actions in the invoking Geometry Nodes editor."""
from contextvars import ContextVar

import bpy
from bpy.props import BoolProperty, EnumProperty, IntProperty, IntVectorProperty, StringProperty

from . import attributes, compass, contexts


def rows(mesh):
    return [(name, kind, domain) for domain in attributes.PREFIX
            for name, kind in attributes.candidates(mesh, domain)]


TYPE_NAMES = {'FLOAT_VECTOR': 'Vector', 'FLOAT_COLOR': 'Color',
              'QUATERNION': 'Rotation', 'FLOAT4X4': 'Matrix'}
DOMAIN_NAMES = {'CORNER': 'Face Corner'}
_draft = ContextVar('evaluated_attribute', default='')


def evaluated_rows(c):
    """Copy metadata only. Identical descriptors already have a mesh row."""
    obj = c.active_object
    if not getattr(obj, 'modifiers', ()):
        return []
    original = {(a.name, a.data_type, a.domain) for a in obj.data.attributes}
    data = obj.evaluated_get(c.evaluated_depsgraph_get()).data
    return [(a.name, attributes.NAMED_ATTRIBUTE_TYPES[a.data_type], a.domain) for a in data.attributes
            if a.data_type in attributes.NAMED_ATTRIBUTE_TYPES and not a.name.startswith('.')
            and not a.is_internal and not a.is_required
            and (a.name, a.data_type, a.domain) not in original]


def separable(entry):
    return entry[1] in attributes.TYPES and entry[2] in attributes.PREFIX


def scope_for(entries, target):
    return [e for e in entries if e[2] == target[2] and separable(e)]


def metadata(kind, domain):
    return f'{DOMAIN_NAMES.get(domain, domain.title())} · {TYPE_NAMES.get(kind, kind.title())}'


def node(tree, code, x, y, width=160):
    item = tree.nodes.new(code)
    item.location = x, y
    item.width = width
    return item


def reader(tree, name, kind, x, y):
    item = node(tree, 'GeometryNodeInputNamedAttribute', x, y, max(180, 50 + len(name)*7))
    item.data_type = kind
    item.inputs['Name'].default_value = name
    return item


def mask(tree, field, kind, x, y):
    if kind == 'BOOLEAN':
        return field
    compare = node(tree, 'FunctionNodeCompare', x, y)
    compare.data_type = 'FLOAT'
    compare.operation = 'NOT_EQUAL'
    compare.inputs[1].default_value = 0
    compare.inputs['Epsilon'].default_value = 0
    tree.links.new(field, compare.inputs[0])
    return compare.outputs[0]


def separator(tree, domain, selection, x, y):
    split = node(tree, 'GeometryNodeSeparateGeometry', x, y, 180)
    split.domain = domain
    tree.links.new(selection, split.inputs['Selection'])
    return split


def combine(tree, fields, boolean, x):
    """Pair adjacent branches so large lists grow logarithmically in width."""
    while len(fields) > 1:
        layer = []
        for i in range(0, len(fields)-1, 2):
            (a, top), (b, bottom) = fields[i:i+2]
            y = (top + bottom)/2
            op = node(tree, 'FunctionNodeBooleanMath' if boolean else 'ShaderNodeMath', x, y)
            op.operation = 'OR' if boolean else 'ADD'
            tree.links.new(a, op.inputs[0])
            tree.links.new(b, op.inputs[1])
            layer.append((op.outputs[0], y))
        if len(fields) % 2:
            layer.append(fields[-1])
        fields = layer
        x += 220
    return fields[0][0], x


def build_group(tree, target, entries, multi):
    name, kind, domain = target
    socket = tree.interface.new_socket
    socket(name='Mesh', in_out='INPUT', socket_type='NodeSocketGeometry')
    for output in ('Selection', 'Inverted'):
        socket(name=output, in_out='OUTPUT', socket_type='NodeSocketGeometry')
    tree.color_tag = 'GEOMETRY'
    tree.default_group_node_width = max(240, 80 + 7*max(len(n) for n,_,_ in entries))
    if multi:
        for key, _, _ in entries:
            toggle = socket(name=key, in_out='INPUT', socket_type='NodeSocketBool')
            toggle.default_value = key == name
            toggle.force_non_field = True
    else:
        socket(name='Name', in_out='INPUT', socket_type='NodeSocketString').default_value = name

    def portal(index, x, y):
        inputs = node(tree, 'NodeGroupInput', x, y, tree.default_group_node_width)
        for i, output in enumerate(inputs.outputs):
            output.hide = i != index
        return inputs.outputs[index]

    masks, values = [], []
    width = int(tree.default_group_node_width)
    for i, (key, data_type, _) in enumerate(entries):
        y = -i*340
        source = reader(tree, key, data_type, 0, y)
        field = source.outputs['Attribute']
        if multi:
            switch = node(tree, 'GeometryNodeSwitch', width+80, y+75)
            switch.input_type = data_type
            switch.inputs['False'].default_value = False if data_type == 'BOOLEAN' else 0.0
            tree.links.new(portal(i+1, 0, y+100), switch.inputs['Switch'])
            tree.links.new(field, switch.inputs['True'])
            field = switch.outputs[0]
            if data_type == 'FLOAT':
                values.append((field, y))
        else:
            tree.links.new(portal(1, -width-70, y-100), source.inputs['Name'])
        masks.append((mask(tree, field, data_type, width+300 if multi else width+60, y), y))

    selection, x = combine(tree, masks, True, width+540 if multi else width+290)
    split = separator(tree, domain, selection, x, 0)
    tree.links.new(portal(0, x-width-70, 170), split.inputs['Geometry'])
    if values:
        socket(name='Float', in_out='OUTPUT', socket_type='NodeSocketFloat',
               description='Sum of enabled Float attributes')
        total, _ = combine(tree, [(field, y-len(entries)*340) for field,y in values],
                           False, width+540)
    output = node(tree, 'NodeGroupOutput', x+300, 0)
    for key in ('Selection', 'Inverted'):
        tree.links.new(split.outputs[key], output.inputs[key])
    if values:
        tree.links.new(total, output.inputs['Float'])


def destination(c):
    space = c.space_data
    return (attributes.has_mesh(c) and space and space.type == 'NODE_EDITOR'
            and space.tree_type == 'GeometryNodeTree' and space.edit_tree
            and space.edit_tree.is_editable)


class NODE_OT_no3d_attribute_insert(bpy.types.Operator):
    bl_idname = 'node.no3d_attribute_insert'
    bl_label = 'Insert Attribute Nodes'
    bl_options = {'UNDO'}
    evaluated: BoolProperty(options={'SKIP_SAVE'})
    attribute: StringProperty(options={'SKIP_SAVE'})
    action: EnumProperty(items=[
        ('READ', 'Named Attribute', 'Read this attribute with its native data type'),
        ('PAIR', 'Wired Pair', 'Connect Named Attribute to Separate Geometry. Nonzero floats select'),
        ('SINGLE', 'Separate by Name', 'Create a group with an editable attribute name and both mesh outputs'),
        ('MULTI', 'Multi-select Group', 'One checkbox per attribute on this domain. Union of enabled masks and nonzero floats, plus the sum of enabled floats'),
    ], options={'SKIP_SAVE'})

    @classmethod
    def poll(cls, c):
        return bool(destination(c))

    def execute(self, c):
        tree = c.space_data.edit_tree
        entries = evaluated_rows(c) if self.evaluated else rows(c.active_object.data)
        target = next((r for r in entries if r[0] == self.attribute), None)
        if not target:
            self.report({'WARNING'}, 'Attribute no longer available')
            return {'CANCELLED'}
        name, kind, domain = target
        x, y = contexts.node_cursor_location(c)
        before = {n.as_pointer(): n.select for n in tree.nodes}
        active = tree.nodes.active
        group = None
        try:
            if self.action in {'READ', 'PAIR'}:
                result = reader(tree, name, kind, x, y)
                if self.action == 'PAIR':
                    x += result.width + 75
                    selection = mask(tree, result.outputs['Attribute'], kind, x, y)
                    result = separator(tree, domain, selection, x + (230 if kind == 'FLOAT' else 0), y+80)
            else:
                multi = self.action == 'MULTI'
                title = 'Select Attributes' if multi else 'Separate by Name'
                group = bpy.data.node_groups.new(f'{title} · {domain.title()}', 'GeometryNodeTree')
                scope = scope_for(entries, target) if multi else [target]
                build_group(group, target, scope, multi)
                result = node(tree, 'GeometryNodeGroup', x, y, group.default_group_node_width)
                result.node_tree = group
            for item in tree.nodes:
                item.select = item.as_pointer() not in before
            tree.nodes.active = result
            attributes.tag_node_edit_for_mesh_undo(c)
        except (RuntimeError, ValueError, TypeError, KeyError, AttributeError) as exc:
            for item in list(tree.nodes):
                if item.as_pointer() not in before:
                    tree.nodes.remove(item)
                else:
                    item.select = before[item.as_pointer()]
            tree.nodes.active = active
            if group:
                bpy.data.node_groups.remove(group)
            self.report({'ERROR'}, str(exc))
            return {'CANCELLED'}
        return {'FINISHED'}


def insert(layout, name, action, label, icon, evaluated=False):
    op = layout.operator('node.no3d_attribute_insert', text=label, icon=icon)
    op.attribute, op.action, op.evaluated = name, action, evaluated


def choices(self, c):
    global _choices
    entries = evaluated_rows(c) if self.evaluated else rows(c.active_object.data)
    _choices = [(n, f'{n} · {metadata(k, d)}', '') for n,k,d in entries]
    return _choices


# A native pie closes on a row click. Pass its position through the buttons
# themselves, including the one that opens search. The draw context is only
# needed during Blender's synchronous call_menu_pie, never between events.
_drawing = ContextVar('attribute_nodes_pie', default=(None, -1))


def show_pie(window, pointer, anchor, first, menu='NO3D_MODELING_MT_node_compass'):
    token = _drawing.set((anchor, first))
    try:
        # Native pies take their center from the window's current event.
        if pointer != anchor:
            window.cursor_warp(*anchor)
        return bpy.ops.wm.call_menu_pie('INVOKE_DEFAULT', name=menu)
    finally:
        _drawing.reset(token)
        if pointer != anchor:
            window.cursor_warp(*pointer)


def first_visible(index, count, first):
    if 0 <= first <= index < first + 5 and first <= max(0, count - 5):
        return first
    return max(0, min(index - 2, count - 5))


class NODE_OT_no3d_attribute_choose(bpy.types.Operator):
    bl_idname = 'node.no3d_attribute_choose'
    bl_label = 'Choose Attribute'
    bl_description = 'Activate this mesh attribute and show its node actions'
    bl_property = 'attribute'
    evaluated: BoolProperty(options={'SKIP_SAVE'})
    attribute: EnumProperty(items=choices, options={'SKIP_SAVE'})
    anchor: IntVectorProperty(size=2, options={'HIDDEN', 'SKIP_SAVE'})
    first_row: IntProperty(default=-1, options={'HIDDEN', 'SKIP_SAVE'})

    def invoke(self, c, event):
        if self.properties.is_property_set('attribute'):
            return self.execute(c)
        c.window_manager.invoke_search_popup(self)
        return {'FINISHED'}

    def execute(self, c):
        mesh = c.active_object.data
        if not self.evaluated:
            mesh.attributes.active = mesh.attributes[self.attribute]
        # Re-enter via invoke to get the current pointer even after a search.
        props = {'anchor': tuple(self.anchor)} if self.properties.is_property_set('anchor') else {}
        if self.evaluated:
            props['evaluated_name'] = self.attribute
        return bpy.ops.node.no3d_attribute_pie('INVOKE_DEFAULT', first_row=self.first_row, **props)


class NO3D_MODELING_MT_node_compass(bpy.types.Menu):
    bl_label = 'Attribute Nodes'

    def draw(self, c):
        mesh = c.active_object.data
        base, extra = rows(mesh), evaluated_rows(c)
        evaluated = bool(_draft.get())
        entries = extra if evaluated else base
        active = mesh.attributes.active
        selected = _draft.get() or (active.name if active else '')
        target = next((r for r in entries if r[0] == selected), None)
        pie = self.layout.menu_pie()
        left = compass.section(pie, 11)
        right = compass.section(pie, 16)
        bottom = compass.section(pie, 10)
        top = compass.section(pie, 10)
        right.label(text=c.active_object.name, icon='MESH_DATA')
        anchor, first = _drawing.get()
        for source, items, title in ((False, base, 'Mesh Attributes'),
                                     (True, extra, 'Evaluated Attributes')):
            right.label(text=title, icon='GEOMETRY_NODES' if source else 'MESH_DATA')
            if not items:
                right.label(text='No additional attributes' if source else 'No Boolean or Float attributes')
                continue
            index = items.index(target) if target and evaluated == source else 0
            start = first_visible(index, len(items), first if source == evaluated else -1)

            def choose(layout, text, icon, selected=False):
                op = layout.operator('node.no3d_attribute_choose', text=text, icon=icon, depress=selected)
                if anchor is not None:
                    op.anchor = anchor
                op.first_row = start
                op.evaluated = source
                return op

            for entry in items[start:start+5]:
                key, kind, domain = entry
                row = right.row(align=True)
                icon = compass.DOMAIN_ICON.get(domain, 'MESH_DATA')
                label = f"{key} · {TYPE_NAMES.get(kind, kind.title())}" if source else key
                choose(row, label, icon, source == evaluated and entry == target).attribute = key
                insert(row, key, 'READ', '', 'ADD', source)
            if len(items) > 5:
                choose(right, 'All evaluated…' if source else 'All attributes…', 'VIEWZOOM')
        if target:
            name, kind, domain = target
            left.label(text=name, icon=compass.DOMAIN_ICON.get(domain, 'MESH_DATA'))
            left.label(text=metadata(kind, domain))
            insert(left, name, 'READ', 'Named Attribute', 'NODE', evaluated)
        else:
            left.label(text='Choose an attribute')
        if target and separable(target):
            top.label(text='Separate Geometry')
            insert(top, name, 'PAIR', 'Wired Pair', 'LINKED', evaluated)
            insert(top, name, 'SINGLE', 'Separate by Name', 'NODETREE', evaluated)
            count = len(scope_for(entries, target))
            insert(bottom, name, 'MULTI', f'Multi-select Group ({count})', 'NODETREE', evaluated)
        else:
            top.label(text='Attribute Nodes', icon='NODETREE')
        tools = bottom.operator('node.no3d_feature_pie', text='Feature Tools', icon='NODETREE')
        if anchor is not None:
            tools.anchor = anchor
        if hasattr(bpy.types, 'NODE_MT_no3d_add'):
            bottom.menu('NODE_MT_no3d_add', text='No3d Add', icon='ADD')
        else:
            bottom.menu('NODE_MT_add', text='Add Node', icon='ADD')


class NODE_OT_no3d_attribute_pie(bpy.types.Operator):
    bl_idname = 'node.no3d_attribute_pie'
    bl_label = 'Attribute Nodes Pie'
    evaluated_name: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    anchor: IntVectorProperty(size=2, options={'HIDDEN', 'SKIP_SAVE'})
    first_row: IntProperty(default=-1, options={'HIDDEN', 'SKIP_SAVE'})

    @classmethod
    def poll(cls, c):
        return bool(destination(c) and c.region.type == 'WINDOW')

    def invoke(self, c, event):
        pointer = (event.mouse_x, event.mouse_y)
        if self.properties.is_property_set('anchor'):
            anchor = tuple(self.anchor)
        else:
            anchor = pointer
            c.space_data.cursor_location_from_region(event.mouse_region_x, event.mouse_region_y)
        token = _draft.set(getattr(self, 'evaluated_name', ''))
        try:
            return show_pie(c.window, pointer, anchor, self.first_row)
        finally:
            _draft.reset(token)


CLASSES = (NODE_OT_no3d_attribute_insert, NODE_OT_no3d_attribute_choose,
           NO3D_MODELING_MT_node_compass, NODE_OT_no3d_attribute_pie)
