"""Inspect and author native reference objects and their concrete graph uses.

Discovery is read-only. Local copies isolate the modifier-to-node path; metadata
only remembers the source datablock, never substitutes for native connections.
"""
import json
from dataclasses import dataclass

import bpy
from bpy.props import StringProperty, EnumProperty
from bpy.types import Operator, Menu

from . import contexts, generic_ftool, feature_tools, ids, shortcut_operators

SOURCE = 'no3d_workbench_source_group'


@dataclass
class Use:
    owner: object
    modifier: object
    path: tuple
    node: object
    reference: object
    socket_id: str

    def locator(self):
        return json.dumps([self.owner.name, self.modifier.name, list(self.path), self.socket_id])


def resolve(locator):
    name, modname, path, socket_id = json.loads(locator)
    owner = bpy.data.objects.get(name)
    modifier = owner.modifiers.get(modname) if owner else None
    if modifier is None or modifier.type != 'NODES' or not modifier.node_group:
        raise ValueError('The target modifier is no longer available')
    tree = modifier.node_group
    nodes = []
    for name in path:
        node = tree.nodes.get(name)
        if node is None or node.type != 'GROUP' or not node.node_tree:
            raise ValueError('The target node path changed; choose the use again')
        nodes.append(node)
        tree = node.node_tree
    if not nodes:
        raise ValueError('Choose a Parent embed node')
    return owner, modifier, nodes, socket_id


def _object_value(socket, modifier, parents, seen=None):
    """Resolve direct object sockets and Group Input/reroute forwarding only.

    Arbitrary computed object fields are left unresolved, never guessed.
    """
    seen = set() if seen is None else seen
    token = socket.as_pointer()
    if token in seen:
        return None
    seen.add(token)
    if not socket.is_linked:
        value = getattr(socket, 'default_value', None)
        return value if isinstance(value, bpy.types.Object) else None
    link = socket.links[0]
    node = link.from_node
    if node.type == 'REROUTE':
        return _object_value(node.inputs[0], modifier, parents, seen)
    if node.type == 'GROUP_INPUT':
        identifier = link.from_socket.identifier
        if parents:
            source = next((s for s in parents[-1].inputs if s.identifier == identifier), None)
            return _object_value(source, modifier, parents[:-1], seen) if source else None
        try:
            interface = getattr(modifier, 'properties', None)
            value = getattr(interface.inputs, identifier).value if interface else modifier[identifier]
        except (KeyError, TypeError, AttributeError):
            value = None
        return value if isinstance(value, bpy.types.Object) else None
    return None


def discover(scene):
    """Preserve separate paths through shared trees and actual object bindings."""
    found = []
    for owner in scene.objects:
        for modifier in owner.modifiers:
            if modifier.type != 'NODES' or not modifier.node_group:
                continue
            def walk(tree, path=(), parents=(), ancestors=()):
                if tree.as_pointer() in ancestors:
                    return
                for node in tree.nodes:
                    if node.type != 'GROUP' or not node.node_tree:
                        continue
                    object_sockets = [s for s in node.inputs if s.type == 'OBJECT']
                    for socket in object_sockets:
                        reference = _object_value(socket, modifier, parents)
                        marked = (node.get(generic_ftool.TOOL_KEY) or
                                  node.label.startswith(('F-', 'F -')) or
                                  node.node_tree.name.startswith('Split with Plane') or
                                  (reference and reference.get(generic_ftool.TOOL_KEY)))
                        if marked:
                            found.append(Use(owner, modifier, path + (node.name,), node,
                                             reference, socket.identifier))
                    walk(node.node_tree, path + (node.name,), parents + (node,),
                         ancestors + (tree.as_pointer(),))
            walk(modifier.node_group)
    return found


def related(context):
    target = contexts.object_from_context(context)
    if target is None:
        return []
    return [u for u in discover(context.scene) if u.owner == target or u.reference == target]


def _editable_use(locator):
    owner, modifier, nodes, socket_id = resolve(locator)
    if not owner.is_editable:
        raise ValueError('The owning object is linked and cannot be changed here')
    return owner, modifier, nodes, socket_id


def isolate_path(locator):
    """Make only shared containers unique, from modifier down to leaf node."""
    owner, modifier, nodes, socket_id = _editable_use(locator)
    path = [n.name for n in nodes]
    if modifier.node_group.users > 1 or not modifier.node_group.is_editable:
        modifier.node_group = modifier.node_group.copy()
    tree = modifier.node_group
    for name in path[:-1]:
        node = tree.nodes[name]
        if node.node_tree.users > 1 or not node.node_tree.is_editable:
            node.node_tree = node.node_tree.copy()
        tree = node.node_tree
    return tree.nodes[path[-1]]


def localize_use(locator):
    # Validate before making the first copy.
    _editable_use(locator)
    node = isolate_path(locator)
    previous = node.node_tree
    if SOURCE not in node:
        node[SOURCE] = previous
    node.node_tree = previous.copy()
    return node


def reconnect_use(locator):
    _owner, _modifier, nodes, _socket_id = _editable_use(locator)
    source = nodes[-1].get(SOURCE)
    if not isinstance(source, bpy.types.GeometryNodeTree):
        raise ValueError('No source group recorded for this use')
    node = isolate_path(locator)
    node.node_tree = source
    del node[SOURCE]
    return node


def reference_modifier(name, modname):
    obj = bpy.data.objects.get(name)
    modifier = obj.modifiers.get(modname) if obj else None
    if not obj or not obj.is_editable or not modifier or modifier.type != 'NODES' or not modifier.node_group:
        raise ValueError('Choose an editable Child Geometry Nodes modifier')
    return obj, modifier


def source_key(modifier):
    return SOURCE + '_' + str(modifier.persistent_uid)


def recorded_source(target, reference=None):
    return reference.get(source_key(target)) if reference else target.get(SOURCE)


class NO3D_CAD_OT_workbench_group(Operator):
    """Copy a component locally or reconnect to its recorded source group"""
    bl_idname = 'view3d.no3d_feature_group_scope'
    bl_label = 'Feature Group Scope'
    bl_options = {'REGISTER', 'UNDO'}
    target: StringProperty(options={'HIDDEN'})
    reference: StringProperty(options={'HIDDEN'})
    modifier: StringProperty(options={'HIDDEN'})
    action: EnumProperty(items=[('LOCAL', 'Make Local Copy', ''), ('RECONNECT', 'Reconnect Source', '')])

    @classmethod
    def poll(cls, context):
        return context.mode == 'OBJECT'

    def invoke(self, context, event):
        try:
            if self.reference:
                reference_modifier(self.reference, self.modifier)
            else:
                _editable_use(self.target)
        except (ValueError, KeyError, TypeError) as exc:
            self.report({'WARNING'}, str(exc)); return {'CANCELLED'}
        return context.window_manager.invoke_props_dialog(self, width=440)

    def draw(self, context):
        if self.reference:
            self.layout.label(text='Changes this Child modifier.')
            self.layout.label(text='All Parents using this Child will see its result.')
        else:
            self.layout.label(text='Changes this embed in the Parent’s modifier.')
            self.layout.label(text='Shared containing groups are copied as needed.')
        self.layout.label(text='Nested helper groups remain shared.', icon='INFO')

    def execute(self, context):
        try:
            if self.reference:
                obj, modifier = reference_modifier(self.reference, self.modifier)
                if self.action == 'LOCAL':
                    old = modifier.node_group
                    if source_key(modifier) not in obj: obj[source_key(modifier)] = old
                    modifier.node_group = old.copy()
                else:
                    source = obj.get(source_key(modifier))
                    if not isinstance(source, bpy.types.GeometryNodeTree):
                        raise ValueError('No source group recorded for this modifier')
                    modifier.node_group = source
                    del obj[source_key(modifier)]
            elif self.action == 'LOCAL':
                localize_use(self.target)
            else:
                reconnect_use(self.target)
        except (ValueError, KeyError, TypeError, RuntimeError) as exc:
            self.report({'ERROR'}, str(exc)); return {'CANCELLED'}
        for area in context.screen.areas if context.screen else (): area.tag_redraw()
        return {'FINISHED'}


class NO3D_CAD_OT_workbench_navigate(Operator):
    """Explicitly select a related object or reveal its native node graph"""
    bl_idname = 'view3d.no3d_feature_navigate'
    bl_label = 'Navigate Feature Tool'
    bl_options = {'REGISTER'}
    target: StringProperty(options={'HIDDEN'})
    reference: StringProperty(options={'HIDDEN'})
    modifier: StringProperty(options={'HIDDEN'})
    action: EnumProperty(items=[('REFERENCE','Select Child',''),('OWNER','Select Parent',''),
                               ('NODE','Reveal Node',''),('GROUP','Edit Group','')])

    def execute(self, context):
        try:
            nodes = []
            if self.reference:
                owner = bpy.data.objects.get(self.reference)
                modifier = owner.modifiers.get(self.modifier) if owner and self.modifier else None
                if owner is None: raise ValueError('Child is no longer available')
            else:
                owner, modifier, nodes, socket_id = resolve(self.target)
            if self.action in {'REFERENCE','OWNER'}:
                obj = owner
                if self.action == 'REFERENCE' and nodes:
                    socket = next(s for s in nodes[-1].inputs if s.identifier == socket_id)
                    obj = _object_value(socket, modifier, tuple(nodes[:-1]))
                if context.mode != 'OBJECT': raise ValueError('Object selection requires Object Mode')
                if obj is None or obj.name not in context.view_layer.objects or not obj.visible_get() or obj.hide_select:
                    raise ValueError('Target is hidden, excluded, or not selectable in this view layer')
                for old in context.selected_objects: old.select_set(False)
                obj.select_set(True); context.view_layer.objects.active = obj
            else:
                area = context.area if context.area and context.area.type == 'NODE_EDITOR' else next(
                    (a for a in context.screen.areas if a.type == 'NODE_EDITOR' and a.spaces.active.tree_type == 'GeometryNodeTree'), None)
                if area is None: raise ValueError('Open a Geometry Nodes editor to reveal this component')
                if modifier is None or not modifier.node_group: raise ValueError('No Geometry Nodes modifier to open')
                space = area.spaces.active
                space.tree_type = 'GeometryNodeTree'; space.pin = True
                space.path.clear(); space.path.start(modifier.node_group)
                if nodes:
                    for node in nodes[:-1]: space.path.append(node.node_tree, node=node)
                    node = nodes[-1]
                    if self.action == 'GROUP': space.path.append(node.node_tree, node=node)
                    else:
                        for other in node.id_data.nodes: other.select = False
                        node.select = True; node.id_data.nodes.active = node
                region = next((r for r in area.regions if r.type == 'WINDOW'), None)
                if region:
                    with context.temp_override(area=area, region=region):
                        if nodes and self.action == 'NODE': bpy.ops.node.view_selected()
                        else: bpy.ops.node.view_all()
                area.tag_redraw()
        except (ValueError, KeyError, TypeError, RuntimeError, StopIteration) as exc:
            self.report({'WARNING'}, str(exc)); return {'CANCELLED'}
        return {'FINISHED'}


class NO3D_CAD_MT_workbench_add(Menu):
    bl_label = 'Add Feature Tool'
    def draw(self, context):
        for spec in feature_tools.registered_feature_tools():
            self.layout.operator(shortcut_operators.operator_id(spec.operator), text=spec.label, icon=spec.icon)


def _navigation(layout, action, text, use=None, reference=None, modifier=None):
    op = layout.operator('view3d.no3d_feature_navigate', text=text)
    op.action = action
    if use: op.target = use.locator()
    if reference: op.reference = reference.name
    if modifier: op.modifier = modifier.name


def _scope(layout, use=None, reference=None, modifier=None):
    target = modifier if modifier else use.node
    row = layout.row(align=True)
    row.operator_context = 'INVOKE_DEFAULT'
    for action, text in [('LOCAL','Make Local Copy'), ('RECONNECT','Reconnect Source')]:
        sub = row.row(align=True)
        sub.enabled = action == 'LOCAL' or isinstance(recorded_source(target, reference), bpy.types.GeometryNodeTree)
        op = sub.operator('view3d.no3d_feature_group_scope', text=text)
        op.action = action
        if use: op.target = use.locator()
        if reference: op.reference = reference.name; op.modifier = modifier.name
    source = recorded_source(target, reference)
    if isinstance(source, bpy.types.GeometryNodeTree): layout.label(text='Local variation of '+source.name, icon='DUPLICATE')


def _inputs(layout, node):
    for socket in node.inputs:
        if not socket.enabled or socket.hide or socket.type in {'GEOMETRY','CUSTOM'}:
            continue
        if socket.is_linked:
            layout.label(text=socket.name+' · linked', icon='LINKED')
        elif hasattr(socket, 'default_value'):
            layout.prop(socket, 'default_value', text=socket.name)


def draw(layout, context):
    row = layout.row(align=True)
    row.operator(shortcut_operators.operator_id(ids.ADD_GENERIC_FTOOL_OT), text='New F-Tool', icon='ADD')
    row.menu('NO3D_CAD_MT_workbench_add', text='Add…')
    layout.operator(shortcut_operators.operator_id(ids.EMBED_SELECTED_FTOOLS_OT), text='Embed Selected as F-Tools')
    layout.prop(context.window_manager, 'no3d_feature_filter', text='', icon='VIEWZOOM')
    uses = related(context)
    query = context.window_manager.no3d_feature_filter.casefold().strip()
    groups = {}
    for use in uses:
        key = str(use.reference.as_pointer()) if use.reference else use.locator()
        groups.setdefault(key, []).append(use)
    count = 0
    for key, entries in groups.items():
        reference = entries[0].reference
        label = reference.name if reference else 'Unresolved Child'
        if query and query not in (' '.join([label]+[u.node.node_tree.name+' '+u.owner.name+' '+u.node.label for u in entries])).casefold():
            continue
        count += 1
        header, body = layout.panel('no3d_ftool_'+key, default_closed=True)
        header.label(text=label, icon='OBJECT_DATA')
        header.label(text=f'{len(entries)} use'+('s' if len(entries)!=1 else ''))
        if body is None: continue
        if reference:
            body.prop(reference, 'name', text='Child')
            _navigation(body, 'REFERENCE', 'Select Child', reference=reference)
            for modifier in reference.modifiers:
                if modifier.type != 'NODES' or not modifier.node_group: continue
                h, detail = body.panel('no3d_ref_'+key+'_'+modifier.name, default_closed=True)
                h.label(text='Child · '+modifier.name, icon='NODETREE')
                if detail:
                    detail.template_ID(modifier, 'node_group')
                    detail.label(text=f'{modifier.node_group.users} datablock users · edits affect shared users')
                    _navigation(detail, 'GROUP', 'Edit Child Group', reference=reference, modifier=modifier)
                    _scope(detail, reference=reference, modifier=modifier)
                    for item in modifier.node_group.interface.items_tree:
                        if getattr(item,'in_out',None) != 'INPUT' or getattr(item,'socket_type',None) == 'NodeSocketGeometry': continue
                        try:
                            interface = getattr(modifier, 'properties', None)
                            if interface:
                                value = getattr(interface.inputs, item.identifier, None)
                                if value and hasattr(value, 'value'):
                                    if getattr(value, 'type', 'VALUE') == 'ATTRIBUTE':
                                        detail.prop(value, 'attribute_name', text=item.name)
                                    else: detail.prop(value, 'value', text=item.name)
                            elif item.identifier in modifier:
                                detail.prop(modifier, '["'+item.identifier+'"]', text=item.name)
                        except (TypeError, AttributeError): pass
            h, setup = body.panel('no3d_setup_'+key, default_closed=True)
            h.label(text='Child Object Settings')
            if setup:
                setup.label(text='Native object settings · all uses see changes', icon='INFO')
                setup.prop(reference,'parent'); setup.prop(reference,'display_type')
                setup.prop(reference,'show_in_front'); setup.prop(reference,'hide_render')
                for constraint in reference.constraints:
                    setup.label(text=constraint.name+' · '+constraint.type)
                    setup.prop(constraint,'influence')
        for use in entries:
            token = use.locator()
            h, detail = body.panel('no3d_use_'+token, default_closed=True)
            h.label(text='Parent · '+use.owner.name+' · '+(use.node.label or use.node.node_tree.name), icon='NODETREE')
            if detail is None: continue
            detail.label(text=use.modifier.name+' / '+' / '.join(use.path))
            row = detail.row(align=True)
            _navigation(row,'OWNER','Select Parent',use=use)
            _navigation(row,'NODE','Reveal Node',use=use)
            _navigation(detail,'GROUP','Edit Parent Embed Group',use=use)
            # Values belong to the containing graph. Shared containers must be
            # isolated before a claimed per-use input edit.
            _owner, mod, nodes, _ = resolve(token)
            shared = mod.node_group.users > 1 or any(n.node_tree.users > 1 for n in nodes[:-1])
            if shared: detail.label(text='Containing graph is shared; inputs affect its users',icon='INFO')
            _inputs(detail, use.node)
            h2, advanced = detail.panel('no3d_advanced_'+token, default_closed=True)
            h2.label(text='Group & Sharing')
            if advanced:
                advanced.template_ID(use.node, 'node_tree')
                advanced.label(text=f'{use.node.node_tree.users} datablock users · shared algorithm')
                _scope(advanced,use=use)
                advanced.label(text='Copies keep nested helper groups shared',icon='INFO')
    if not count:
        layout.label(text='No matching uses on this object' if uses else 'Select a Parent or Child F-Tool object', icon='INFO')


def register_properties():
    bpy.types.WindowManager.no3d_feature_filter = StringProperty(name='Find Feature Tool', options={'SKIP_SAVE'})


def unregister_properties():
    if hasattr(bpy.types.WindowManager,'no3d_feature_filter'):
        del bpy.types.WindowManager.no3d_feature_filter


CLASSES = (NO3D_CAD_OT_workbench_group, NO3D_CAD_OT_workbench_navigate, NO3D_CAD_MT_workbench_add)
