"""Isolated native registration, context actions, and keymap lifecycle for both pies."""
import sys
from pathlib import Path
from types import SimpleNamespace

import bpy
import bmesh

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'extensions'))
import no3d_cad_wip as addon

addon.register()
pies, ids = addon.pies, addon.ids
viewport = next(a for a in bpy.context.screen.areas if a.type == 'VIEW_3D')
region = next(r for r in viewport.regions if r.type == 'WINDOW')
obj = bpy.context.object
mesh = obj.data


def operator(identifier):
    namespace, name = identifier.split('.')
    return getattr(getattr(bpy.ops, namespace), name)


def invoke_action(action, **properties):
    assert action.enabled and operator(action.operator).poll()
    return operator(action.operator)(**(action.properties | properties))


class Layout:
    def __init__(self, records=None):
        self.records = records if records is not None else []
        self.enabled = True

    def menu_pie(self):
        return self

    def row(self):
        return Layout(self.records)

    def operator(self, identifier, text, icon):
        props = SimpleNamespace()
        # Native RNA must exist for every visible item, including disabled ones.
        assert operator(identifier).get_rna_type()
        icons = bpy.types.UILayout.bl_rna.functions['operator'].parameters['icon'].enum_items
        assert icon in icons, icon
        self.records.append((identifier, text, self.enabled, props))
        return props


with bpy.context.temp_override(area=viewport, region=region):
    assert bpy.ops.view3d.no3d_feature_tools_pie.poll()
    assert bpy.ops.view3d.no3d_attribute_pie.poll()
    actions = pies.attribute_actions(bpy.context)
    assert len(actions) == 4
    assert all(action.operator.startswith('object.') for action in actions)
    layout = Layout()
    pies.NO3D_MODELING_MT_attributes.draw(SimpleNamespace(layout=layout), bpy.context)
    assert len(layout.records) == 4
    features = pies.feature_actions(bpy.context)
    assert len(features) == 4
    assert addon.shortcut_operators.operator_id(ids.EMBED_SELECTED_FTOOLS_OT) in {a.operator for a in features}
    layout = Layout()
    pies.NO3D_MODELING_MT_feature_tools.draw(SimpleNamespace(layout=layout), bpy.context)
    assert len(layout.records) == 4

    # Real operations selected from the pie create values in the inferred domain.
    bpy.ops.object.mode_set(mode='EDIT')
    assert not bpy.ops.view3d.no3d_feature_tools_pie.poll()
    for domain, modes, label in (
        ('POINT', (True, False, False), 'Point'),
        ('EDGE', (False, True, False), 'Edge'),
        ('FACE', (False, False, True), 'Face'),
    ):
        bpy.context.tool_settings.mesh_select_mode = modes
        bpy.ops.mesh.select_all(action='SELECT')
        assert bpy.ops.view3d.no3d_attribute_pie.poll()
        actions = pies.attribute_actions(bpy.context)
        assert len(actions) == 7
        assert actions[0].text == 'New ' + label + ' Mask'
        assert actions[4].text == 'New ' + label + ' Float'
        assert actions[6].text == 'New ' + label + ' Boolean'
        assert actions[6].properties == {'data_type': 'BOOLEAN'}
        assert invoke_action(actions[0]) == {'FINISHED'}
        assert mesh.attributes.active.domain == domain and mesh.attributes.active.data_type == 'BOOLEAN'
        actions = pies.attribute_actions(bpy.context)
        assert actions[1].enabled and actions[5].enabled
        assert invoke_action(actions[1]) == {'FINISHED'}
        assert invoke_action(actions[5]) == {'FINISHED'}
        assert invoke_action(actions[4]) == {'FINISHED'}
        assert mesh.attributes.active.domain == domain and mesh.attributes.active.data_type == 'FLOAT'
        actions = pies.attribute_actions(bpy.context)
        assert actions[1].text == 'Assign Value…' and actions[5].text == 'Select Matching…'
        assert invoke_action(actions[1], float_value=.375) == {'FINISHED'}
        assert invoke_action(actions[5], float_value=.375) == {'FINISHED'}
        # The new explicit Boolean action must override the preceding Float.
        bpy.ops.mesh.select_all(action='DESELECT')
        assert invoke_action(actions[6]) == {'FINISHED'}
        assert mesh.attributes.active.domain == domain and mesh.attributes.active.data_type == 'BOOLEAN'
        name = mesh.attributes.active.name
        seq = addon.attributes.sequence(bmesh.from_edit_mesh(mesh), domain)
        assert not any(e[seq.layers.bool[name]] for e in seq)
        bpy.ops.mesh.select_all(action='SELECT')
        assert invoke_action(actions[6]) == {'FINISHED'}
        name = mesh.attributes.active.name
        seq = addon.attributes.sequence(bmesh.from_edit_mesh(mesh), domain)
        assert all(e[seq.layers.bool[name]] for e in seq)
        assert invoke_action(actions[4]) == {'FINISHED'}
        layout = Layout()
        pies.NO3D_MODELING_MT_attributes.draw(SimpleNamespace(layout=layout), bpy.context)
        assert len(layout.records) == 7

    # Face active attribute does not authorize assignment while editing points.
    bpy.context.tool_settings.mesh_select_mode = (True, False, False)
    actions = pies.attribute_actions(bpy.context)
    assert not actions[1].enabled and not actions[5].enabled
    bpy.context.tool_settings.mesh_select_mode = (True, True, False)
    actions = pies.attribute_actions(bpy.context)
    assert not actions[0].enabled and not actions[4].enabled and not actions[6].enabled
    assert not actions[1].enabled and not actions[5].enabled
    bpy.ops.object.mode_set(mode='OBJECT')
    actions = pies.attribute_actions(bpy.context)
    assert actions[1].enabled
    assert invoke_action(actions[1], scope='ALL', float_value=.5) == {'FINISHED'}
    assert all(v.value == .5 for v in mesh.attributes.active.data)

    bpy.ops.object.mode_set(mode='SCULPT')
    assert not bpy.ops.view3d.no3d_attribute_pie.poll()
    assert not bpy.ops.view3d.no3d_feature_tools_pie.poll()
    bpy.ops.object.mode_set(mode='OBJECT')
    bpy.context.view_layer.objects.active = bpy.data.objects['Camera']
    assert not bpy.ops.view3d.no3d_attribute_pie.poll()
    bpy.context.view_layer.objects.active = obj

with bpy.context.temp_override(area=next(a for a in bpy.context.screen.areas if a.type == 'PROPERTIES')):
    assert not bpy.ops.view3d.no3d_feature_tools_pie.poll()
    assert not bpy.ops.view3d.no3d_attribute_pie.poll()


def owned_keymaps():
    return [(km, item) for km in bpy.context.window_manager.keyconfigs.addon.keymaps
            for item in km.keymap_items
            if item.idname in {ids.FEATURE_TOOLS_PIE_OT, ids.ATTRIBUTE_PIE_OT}]


owned = owned_keymaps()
feature_bindings = [(km, item) for km, item in owned if item.idname == ids.FEATURE_TOOLS_PIE_OT]
assert len(feature_bindings) == 1
km, binding = feature_bindings[0]
assert km.name == '3D View' and binding.type == 'F' and binding.shift == 1 and binding.oskey == 1
assert not binding.ctrl and not binding.alt and not binding.hyper
attribute_bindings = [(km, item) for km, item in owned if item.idname == ids.ATTRIBUTE_PIE_OT]
assert len(attribute_bindings) == 1 and len(owned) == 2
km, binding = attribute_bindings[0]
assert km.name == '3D View' and binding.type == 'A' and binding.shift == 1 and binding.oskey == 1
assert not binding.ctrl and not binding.alt and not binding.hyper
assert not any(item.idname == ids.EMBED_SELECTED_FTOOLS_OT for _, item in addon._addon_keymaps)
assert any(item.idname == ids.FEATURE_TOOL_SEARCH_OT and item.type == 'F' and item.shift == 1 and not item.oskey
           for _, item in addon._addon_keymaps)

# User customization survives native diff/update + unregister/register without a
# preference save, while default add-on entries remain unique. Never touch the
# user's actual profile: this whole process uses factory startup in background.
wm = bpy.context.window_manager
wm.keyconfigs.update()
user_map = wm.keyconfigs.user.keymaps.get('3D View')
custom_keys = {ids.FEATURE_TOOLS_PIE_OT: 'F18', ids.ATTRIBUTE_PIE_OT: 'F19'}
for identifier, key in custom_keys.items():
    user_binding = next(item for item in user_map.keymap_items if item.idname == identifier)
    user_binding.type = key
    user_binding.oskey = False
wm.keyconfigs.update()
addon.unregister()
assert not owned_keymaps()
addon.register()
wm.keyconfigs.update()
for identifier, key in custom_keys.items():
    user_binding = next(item for item in wm.keyconfigs.user.keymaps['3D View'].keymap_items
                        if item.idname == identifier)
    assert user_binding.type == key and not user_binding.oskey and user_binding.shift == 1
    assert len([item for _, item in owned_keymaps() if item.idname == identifier]) == 1

# Removing an owned entry externally must not break unregistration/reload.
km, binding = next((km, item) for km, item in addon._addon_keymaps if item.idname == ids.FEATURE_TOOLS_PIE_OT)
km.keymap_items.remove(binding)
addon.unregister(); addon.register()
assert len(owned_keymaps()) == 2
addon.unregister()
assert not owned_keymaps()
print('MODELING_PIES_OK: separate menus, live operator actions, mode/domain gating, icons, defaults, native user customization across reload, unregister cleanup')
