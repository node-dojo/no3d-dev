"""Mode-independent inspection and explicit Object Mode attribute editing."""
import sys,bpy,bmesh
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'extensions'))
import no3d_cad_wip as m
m.register();a=m.attributes
obj=bpy.context.object;mesh=obj.data
for d,modes in [('POINT',(True,False,False)),('EDGE',(False,True,False)),('FACE',(False,False,True))]:
    bpy.ops.object.mode_set(mode='EDIT');bpy.context.tool_settings.mesh_select_mode=modes
    bpy.ops.mesh.select_all(action='DESELECT')
    seq=a.sequence(bmesh.from_edit_mesh(mesh),d);seq.ensure_lookup_table();seq[0].select_set(True)
    bpy.ops.mesh.nu3ds_attribute_new(data_type='FLOAT')
    name=mesh.attributes.active.name
    bpy.ops.object.mode_set(mode='OBJECT')
    assert not bpy.ops.mesh.nu3ds_attribute_new.poll()
    assert not bpy.ops.mesh.nu3ds_attribute_select.poll()
    assert bpy.ops.mesh.nu3ds_attribute_assign.poll()
    assert bpy.ops.mesh.nu3ds_attribute_palette.poll()
    assert name in [x[0] for x in a.choices(None,bpy.context)]
    before_selection=[e.select for e in a.mesh_elements(mesh,d)]
    getattr(bpy.ops.object,a.OBJECT_ACTIONS['mesh.nu3ds_attribute_assign'].split('.',1)[1])(float_value=-.75,scope='SELECTED')
    assert [v.value for v in mesh.attributes[name].data]==[-.75]+[0.]*(len(a.mesh_elements(mesh,d))-1)
    assert a.selection_summary(bpy.context,name,d,'FLOAT')=='-0.75'
    assert bpy.context.mode=='OBJECT' and before_selection==[e.select for e in a.mesh_elements(mesh,d)]
    summaries,counts=a.table_snapshot(bpy.context)
    assert summaries[name]=='-0.75' and counts[d]==1
    a.mesh_elements(mesh,d)[1].hide=True
    bpy.context.window_manager.no3d_attribute_inputs.scope='ALL'
    summaries,counts=a.table_snapshot(bpy.context)
    assert summaries[name]=='Mixed' and counts[d]==len(a.mesh_elements(mesh,d))
    bpy.ops.mesh.nu3ds_attribute_assign(float_value=2.25,scope='ALL')
    assert all(v.value==2.25 for v in mesh.attributes[name].data)
    assert bpy.context.mode=='OBJECT'
    bpy.context.window_manager.no3d_attribute_inputs.scope='SELECTED'
    a.mesh_elements(mesh,d)[1].hide=False
    bpy.ops.mesh.nu3ds_attribute_rename(name='amount_'+d)
    assert 'amount_'+d in mesh.attributes
    bpy.ops.mesh.no3d_modeling_publish_attribute()
    bpy.ops.mesh.no3d_modeling_delete_attribute()
    assert 'amount_'+d not in mesh.attributes

# Whole-attribute Boolean conversion in Object Mode keeps native output/wires.
bpy.ops.object.mode_set(mode='EDIT');bpy.context.tool_settings.mesh_select_mode=(True,False,False)
bpy.ops.mesh.select_all(action='DESELECT')
seq=bmesh.from_edit_mesh(mesh).verts;seq.ensure_lookup_table();seq[0].select_set(True)
bpy.ops.mesh.nu3ds_attribute_new(data_type='BOOLEAN')
name=mesh.attributes.active.name
bpy.ops.object.mode_set(mode='OBJECT')
g=mesh.nu3ds_attribute_group
socket=next(s for s in g.interface.items_tree if s.item_type=='SOCKET' and s.name==name);sid=socket.identifier
tree=bpy.data.node_groups.new('Consumer','GeometryNodeTree');reader=tree.nodes.new('GeometryNodeGroup');reader.node_tree=g
math=tree.nodes.new('ShaderNodeMath');tree.links.new(reader.outputs[sid],math.inputs[0])
bpy.ops.ed.undo_push(message='Before conversion')
bpy.ops.mesh.no3d_modeling_attribute_to_float()
bpy.ops.ed.undo_push(message='After conversion')
assert mesh.attributes[name].data_type=='FLOAT'
assert [v.value for v in mesh.attributes[name].data]==[1.]+[0.]*7
assert socket.identifier==sid and len(tree.links)==1 and tree.links[0].is_valid
for op,t in [('undo','BOOLEAN'),('redo','FLOAT')]:
    getattr(bpy.ops.ed,op)();mesh=bpy.context.object.data
    assert mesh.attributes[name].data_type==t and bpy.context.mode=='OBJECT'
    reader=next(n for n in mesh.nu3ds_attribute_group.nodes if n.get('_nu3ds_attribute')==name)
    assert reader.data_type==t
obj=bpy.context.object
# Browsing works in Sculpt without exposing unsupported geometry writes.
bpy.ops.object.mode_set(mode='SCULPT')
assert a.has_mesh(bpy.context) and not a.writable(bpy.context)
assert bpy.ops.mesh.nu3ds_attribute_find.poll() and bpy.ops.mesh.nu3ds_attribute_palette.poll()
assert not bpy.ops.mesh.nu3ds_attribute_assign.poll()
a.table_snapshot(bpy.context)
assert name in [x[0] for x in a.choices(None,bpy.context)]
bpy.ops.object.mode_set(mode='OBJECT')
# Mode-neutral inspection never creates a selection or applies to the whole mesh implicitly.
for v in mesh.vertices:v.select=False
before=[v.value for v in mesh.attributes[name].data]
try:bpy.ops.mesh.nu3ds_attribute_assign(float_value=99,scope='SELECTED')
except RuntimeError:pass
assert [v.value for v in mesh.attributes[name].data]==before
m.unregister();m.register()
for original,alias in a.OBJECT_ACTIONS.items():
    namespace,name=alias.split('.')
    assert getattr(getattr(bpy.ops,namespace),name).get_rna_type()
assert bpy.ops.mesh.nu3ds_attribute_assign.get_rna_type().properties['scope']
m.unregister()
print('ATTRIBUTE_OBJECT_MODE_OK')
